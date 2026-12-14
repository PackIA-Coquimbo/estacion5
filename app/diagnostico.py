"""Diagnóstico del Arduino de E6: latido (HB v1), eventos e historial.

El lector de la Pi (tools/lector_e6.py) envía a POST /api/v1/diagnostico/e6
un mensaje por segundo con el último latido del Arduino o con el estado del
USB si el Arduino calla. Este módulo:

- guarda en memoria el último mensaje y los últimos 10 minutos a 1 s (para el
  gráfico del dashboard);
- guarda en SQLite una muestra cada 10 s, o al cambiar enlace, estado o salud,
  y la conserva 24 h;
- detecta eventos (reinicio del Arduino, desconexión, reconexión, cambio de
  salud, lector sin datos) y los guarda en `evento_diagnostico`.

Es un canal aparte de la producción: no crea lecturas, no depende de lotes y
el reinicio de producción no lo borra. Las reglas de desconexión siguen el
README de estacion6 (commit d5c8142): sin latido por 3 s, el Arduino está
desconectado; si `seq` o `uptime_s` bajan, se reinició.

El estado vive en memoria del proceso: la API corre con un solo worker de
uvicorn (Dockerfile). Si la API se reinicia, el panel se llena de nuevo con
el siguiente latido (1 s).
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import EventoDiagnostico, MuestraDiagnosticoE6
from app.reglas import AlertaEvaluada
from app.schemas import DiagnosticoE6, HeartbeatE6

SEGUNDOS_SIN_LATIDO = 3  # regla de E6: sin HB por 3 s = desconectada
SEGUNDOS_LECTOR_SIN_DATOS = 5  # el lector envía cada 1 s, haya o no Arduino
INTERVALO_MUESTRA = timedelta(seconds=10)
RETENCION_MUESTRAS = timedelta(hours=24)
RETENCION_EVENTOS = timedelta(days=7)
INTERVALO_LIMPIEZA = timedelta(minutes=1)
MINUTOS_EN_MEMORIA = 10
EVENTOS_RECIENTES = 10

MENSAJES_ENLACE = {
    "sin_heartbeat": "El Arduino de E6 dejó de enviar latidos (USB suelto o Arduino detenido)",
    "puerto_no_encontrado": "La Pi no encuentra el Arduino de E6 por USB",
    "puerto_ocupado": "El puerto USB de E6 está ocupado por otro programa",
}


@dataclass(frozen=True)
class EventoDetectado:
    tipo: str
    nivel: str  # info | alerta | falla, como las alertas del dashboard
    mensaje: str
    codigo_alerta: str | None = None  # si además se registra como alerta


class MonitorDiagnosticoE6:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reiniciar()

    def reiniciar(self) -> None:
        """Vuelve al estado inicial (al arrancar y en los tests)."""
        with self._lock:
            self.ultimo: DiagnosticoE6 | None = None
            self.ultimo_hb: HeartbeatE6 | None = None
            self.recibido_en: datetime | None = None
            self.ultimo_latido_en: datetime | None = None
            self.lector_sin_datos = False
            self._ultima_muestra_en: datetime | None = None
            self._clave_muestra: tuple | None = None
            self._ultima_limpieza: datetime | None = None
            self._serie: deque[tuple[datetime, HeartbeatE6]] = deque(
                maxlen=MINUTOS_EN_MEMORIA * 60 + 30
            )

    # ---------- entrada ----------

    def registrar(
        self, session: Session, diagnostico: DiagnosticoE6, ahora: datetime
    ) -> list[EventoDetectado]:
        """Guarda un mensaje del lector y devuelve los eventos que provocó.

        No hace commit: lo hace la ruta, junto con las alertas.
        """
        with self._lock:
            eventos = self._detectar_eventos(diagnostico)
            self.ultimo = diagnostico
            self.recibido_en = ahora
            self.lector_sin_datos = False
            if diagnostico.hb is not None:
                self.ultimo_hb = diagnostico.hb
                self.ultimo_latido_en = ahora
                self._serie.append((ahora, diagnostico.hb))
            self._guardar_muestra(session, diagnostico, ahora)
            self._limpiar(session, ahora)
        _guardar_eventos(session, eventos, ahora)
        return eventos

    def revisar_lector(self, session: Session, ahora: datetime) -> list[EventoDetectado]:
        """Marca una sola vez que el lector dejó de enviar (lo llama el monitor)."""
        with self._lock:
            if (
                self.recibido_en is None
                or self.lector_sin_datos
                or (ahora - self.recibido_en).total_seconds() <= SEGUNDOS_LECTOR_SIN_DATOS
            ):
                return []
            self.lector_sin_datos = True
        eventos = [
            EventoDetectado(
                "lector_sin_datos",
                "alerta",
                "El lector de E6 en la Pi dejó de enviar datos (servicio detenido o API reiniciada)",
                "e6_lector_sin_datos",
            )
        ]
        _guardar_eventos(session, eventos, ahora)
        return eventos

    def _detectar_eventos(self, nuevo: DiagnosticoE6) -> list[EventoDetectado]:
        eventos: list[EventoDetectado] = []
        anterior = self.ultimo
        if self.lector_sin_datos:
            eventos.append(
                EventoDetectado("lector_reconectado", "info", "El lector de E6 volvió a enviar datos")
            )
        if anterior is not None and anterior.enlace != nuevo.enlace:
            if nuevo.enlace == "ok":
                eventos.append(
                    EventoDetectado("reconexion", "info", "El Arduino de E6 volvió a enviar latidos")
                )
            elif anterior.enlace == "ok":
                eventos.append(
                    EventoDetectado(
                        "desconexion",
                        "alerta",
                        MENSAJES_ENLACE[nuevo.enlace],
                        "e6_arduino_sin_conexion",
                    )
                )
        elif anterior is None and nuevo.enlace != "ok":
            eventos.append(
                EventoDetectado(
                    "desconexion", "alerta", MENSAJES_ENLACE[nuevo.enlace], "e6_arduino_sin_conexion"
                )
            )

        hb, previo = nuevo.hb, self.ultimo_hb
        if hb is None:
            return eventos
        if previo is not None and (hb.seq < previo.seq or hb.uptime_s < previo.uptime_s):
            eventos.append(
                EventoDetectado(
                    "reinicio",
                    "alerta",
                    "El Arduino de E6 se reinició: sus contadores volvieron a 0. "
                    "Si la cinta no arranca, repetir el encendido con el haz tapado",
                    "e6_arduino_reiniciado",
                )
            )
        salud_previa = previo.salud if previo is not None else "OK"
        if hb.salud != salud_previa:
            if hb.salud == "ALERTA":
                eventos.append(
                    EventoDetectado(
                        "salud",
                        "alerta",
                        f"Salud de E6 en ALERTA: tensión {hb.vcc_mv} mV "
                        f"(normal 4500-5500), RAM libre {hb.ram_libre} B",
                        "e6_salud_alerta",
                    )
                )
            elif hb.salud == "FALLA":
                # La alerta de producción e6_falla_cinta ya avisa: aquí solo el evento
                eventos.append(
                    EventoDetectado(
                        "salud", "falla", "Salud de E6 en FALLA: haz bloqueado, motor detenido y buzzer activo"
                    )
                )
            else:
                eventos.append(EventoDetectado("salud", "info", "Salud de E6 normal"))
        return eventos

    def _guardar_muestra(
        self, session: Session, diagnostico: DiagnosticoE6, ahora: datetime
    ) -> None:
        hb = diagnostico.hb
        clave = (diagnostico.enlace, hb.estado if hb else None, hb.salud if hb else None)
        if (
            self._ultima_muestra_en is not None
            and clave == self._clave_muestra
            and ahora - self._ultima_muestra_en < INTERVALO_MUESTRA
        ):
            return
        self._ultima_muestra_en = ahora
        self._clave_muestra = clave
        campos = hb.model_dump(exclude={"version"}) if hb is not None else {}
        session.add(
            MuestraDiagnosticoE6(recibido_en=ahora, enlace=diagnostico.enlace, **campos)
        )

    def _limpiar(self, session: Session, ahora: datetime) -> None:
        if (
            self._ultima_limpieza is not None
            and ahora - self._ultima_limpieza < INTERVALO_LIMPIEZA
        ):
            return
        self._ultima_limpieza = ahora
        session.execute(
            delete(MuestraDiagnosticoE6).where(
                MuestraDiagnosticoE6.recibido_en < ahora - RETENCION_MUESTRAS
            )
        )
        session.execute(
            delete(EventoDiagnostico).where(
                EventoDiagnostico.creado_en < ahora - RETENCION_EVENTOS
            )
        )

    # ---------- consultas ----------

    def conexion(self, ahora: datetime) -> str:
        if self.recibido_en is None:
            return "sin_datos"
        if (ahora - self.recibido_en).total_seconds() > SEGUNDOS_LECTOR_SIN_DATOS:
            return "lector_sin_datos"
        if self.ultimo is not None and self.ultimo.enlace != "ok":
            return self.ultimo.enlace
        if (
            self.ultimo_latido_en is None
            or (ahora - self.ultimo_latido_en).total_seconds() > SEGUNDOS_SIN_LATIDO
        ):
            return "sin_heartbeat"
        return "conectado"

    def estado(self, session: Session, ahora: datetime) -> dict:
        with self._lock:
            conexion = self.conexion(ahora)
            hb = self.ultimo_hb
            respuesta = {
                "estacion": "E6",
                "ahora": ahora,
                "conexion": conexion,
                "salud": hb.salud if conexion == "conectado" and hb else "SIN_CONEXION",
                "recibido_en": self.recibido_en,
                "ultimo_latido_en": self.ultimo_latido_en,
                "segundos_desde_latido": (
                    round((ahora - self.ultimo_latido_en).total_seconds(), 1)
                    if self.ultimo_latido_en is not None
                    else None
                ),
                "umbral_sin_latido_s": SEGUNDOS_SIN_LATIDO,
                "latidos_perdidos": self.ultimo.latidos_perdidos if self.ultimo else 0,
                "reinicios": self.ultimo.reinicios if self.ultimo else 0,
                # Último latido conocido, aunque esté viejo: el panel lo muestra atenuado
                "hb": hb.model_dump() if hb is not None else None,
            }
        eventos = session.scalars(
            select(EventoDiagnostico)
            .where(EventoDiagnostico.estacion == "E6")
            .order_by(EventoDiagnostico.creado_en.desc(), EventoDiagnostico.id.desc())
            .limit(EVENTOS_RECIENTES)
        ).all()
        respuesta["eventos"] = [
            {"tipo": e.tipo, "nivel": e.nivel, "mensaje": e.mensaje, "creado_en": e.creado_en}
            for e in eventos
        ]
        return respuesta

    def historial(self, session: Session, minutos: int, ahora: datetime) -> dict:
        desde = ahora - timedelta(minutes=minutos)
        with self._lock:
            hb = self.ultimo_hb
            if minutos <= MINUTOS_EN_MEMORIA:
                resolucion = 1
                puntos = [_punto(t, h.ldr, h.haz, h.vcc_mv, h.estado, h.salud) for t, h in self._serie if t >= desde]
            else:
                resolucion = None
        if resolucion is None:
            resolucion = int(INTERVALO_MUESTRA.total_seconds())
            muestras = session.scalars(
                select(MuestraDiagnosticoE6)
                .where(MuestraDiagnosticoE6.recibido_en >= desde)
                .order_by(MuestraDiagnosticoE6.recibido_en)
            ).all()
            puntos = [
                _punto(m.recibido_en, m.ldr, m.haz, m.vcc_mv, m.estado, m.salud)
                for m in muestras
            ]
        return {
            "estacion": "E6",
            "desde": desde,
            "hasta": ahora,
            "resolucion_s": resolucion,
            "ambiente": hb.ambiente if hb else None,
            "margen": hb.margen if hb else None,
            "puntos": puntos,
        }


def _punto(t, ldr, haz, vcc_mv, estado, salud) -> dict:
    return {"t": t, "ldr": ldr, "haz": haz, "vcc_mv": vcc_mv, "estado": estado, "salud": salud}


def _guardar_eventos(session: Session, eventos: list[EventoDetectado], ahora: datetime) -> None:
    for evento in eventos:
        session.add(
            EventoDiagnostico(
                estacion="E6",
                tipo=evento.tipo,
                nivel=evento.nivel,
                mensaje=evento.mensaje,
                creado_en=ahora,
            )
        )


def alertas_de(eventos: list[EventoDetectado]) -> list[AlertaEvaluada]:
    """Eventos que además van a la lista de alertas del dashboard."""
    return [
        AlertaEvaluada(e.codigo_alerta, "E6", e.nivel, e.mensaje)
        for e in eventos
        if e.codigo_alerta is not None
    ]


MONITOR_E6 = MonitorDiagnosticoE6()
