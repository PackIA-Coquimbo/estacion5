"""Lector de la Estación 6: lee el Arduino de la cinta por USB y lo envía a E5.

El Arduino de E6 (repo PackIA-Coquimbo/estacion6, commit d5c8142) escribe por
el puerto serie, a 9600 baudios, dos tipos de línea:

    E6;<ESTADO>;<lectura del LDR>      ej.: E6;AVANZANDO;620
    HB;E6;1;seq;uptime_s;estado;motor;pwm;buzzer;ldr;ambiente;margen;haz;
        frutas;alarmas;t_estado_s;vcc_mv;ram_libre;salud   (cada 1 s, 19 campos)

Este programa corre en la Raspberry Pi de E5 (fuera de Docker) y hace dos envíos
independientes:

- Producción: la línea E6 se traduce al contrato v3 (docs/formato_datos/E6.json)
  y va a POST /api/v1/ingest/e6, de inmediato al cambiar el estado y cada 10 s.
  Si el Arduino deja de escribir, deja de enviar.
- Diagnóstico: cada latido HB va a POST /api/v1/diagnostico/e6
  (docs/formato_datos/E6-diagnostico.json). Si no llega un latido en 3 s, o no
  se encuentra el puerto, sigue enviando cada 1 s el estado del USB, para que el
  dashboard muestre E6 "Sin conexión" y la causa.

Solo lee: nunca escribe al Arduino ni mueve la cinta.

Solo usa la biblioteca estándar de Python (la línea no tiene internet para
instalar paquetes). El puerto serie se configura con termios, así que el modo
real funciona en Linux; --stdin sirve para probar en cualquier equipo.

Uso en la Pi:
    python3 tools/lector_e6.py --url http://127.0.0.1:8000
Prueba sin Arduino ni API (escribir líneas a mano, Ctrl+D para salir):
    python tools/lector_e6.py --stdin --dry-run
"""

from __future__ import annotations

import argparse
import errno
import glob
import json
import os
import select
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterator

BAUDIOS = 9600
HEARTBEAT = 10.0  # segundos entre envíos si el estado no cambia
SIN_DATOS = 3.0  # segundos sin líneas del Arduino: desconectado (regla de E6)
INTERVALO_DIAGNOSTICO = 1.0  # segundos entre envíos de diagnóstico sin latido nuevo
REINTENTO_ENVIO = 2.0  # segundos entre reintentos si la API no respondió
REINTENTO_PUERTO = 3.0  # segundos entre intentos de abrir el puerto
REFRESCO_LOTE = 60.0  # segundos entre consultas del lote activo a la API
LOTE_SIN_DATOS = "LINEA-E6"  # solo si la base de E5 aún no tiene ningún lote
TIMEOUT_HTTP = 3.0

# Estado del Arduino -> (estado_cinta, falla_mecanica_detectada) del contrato v3.
# PARADA es la pausa normal de 5 s para que las estaciones analicen la fruta:
# se informa "normal" para que el dashboard no muestre "Cinta detenida" en cada
# fruta y para que la regla de "sin señal" siga vigilando a las estaciones.
MAPA_ESTADOS: dict[str, tuple[str, bool]] = {
    "ESPERANDO_LUZ": ("detenida", False),
    "AVANZANDO": ("normal", False),
    "PARADA": ("normal", False),
    "REANUDANDO": ("normal", False),
    "ALARMA": ("falla_mecanica", True),
}


# Latido HB v1 del Arduino: nombre y tipo de cada campo, en orden
CAMPOS_HB: tuple[tuple[str, type], ...] = (
    ("seq", int), ("uptime_s", int), ("estado", str), ("motor", bool), ("pwm", int),
    ("buzzer", bool), ("ldr", int), ("ambiente", int), ("margen", int), ("haz", bool),
    ("frutas", int), ("alarmas", int), ("t_estado_s", int), ("vcc_mv", int),
    ("ram_libre", int), ("salud", str),
)
SALUDES = ("OK", "ALERTA", "FALLA")


@dataclass(frozen=True)
class LecturaE6:
    estado: str
    ldr: int


def interpretar_linea(linea: str) -> LecturaE6 | None:
    """Convierte 'E6;ESTADO;lectura' en LecturaE6; cualquier otra línea da None."""
    partes = linea.strip().split(";")
    if len(partes) != 3 or partes[0] != "E6" or partes[1] not in MAPA_ESTADOS:
        return None
    try:
        ldr = int(partes[2])
    except ValueError:
        return None
    if not 0 <= ldr <= 1023:
        return None
    return LecturaE6(partes[1], ldr)


def interpretar_heartbeat(linea: str) -> dict | None:
    """Convierte una línea 'HB;E6;1;...' de 19 campos en el latido del contrato.

    Cualquier otra línea, o una cortada (por ejemplo al conectar), da None.
    """
    partes = linea.strip().split(";")
    if len(partes) != 3 + len(CAMPOS_HB) or partes[:3] != ["HB", "E6", "1"]:
        return None
    latido: dict = {"version": 1}
    try:
        for (nombre, tipo), valor in zip(CAMPOS_HB, partes[3:]):
            if tipo is str:
                latido[nombre] = valor
            elif tipo is bool:
                if valor not in ("0", "1"):
                    return None
                latido[nombre] = valor == "1"
            else:
                latido[nombre] = int(valor)
    except ValueError:
        return None
    if latido["estado"] not in MAPA_ESTADOS or latido["salud"] not in SALUDES:
        return None
    if latido["seq"] < 1 or not 0 <= latido["ldr"] <= 1023 or not 0 <= latido["pwm"] <= 255:
        return None
    return latido


class Salud:
    """Sigue los latidos del Arduino y decide cuándo enviar diagnóstico a E5.

    No hace E/S: recibe el reloj como número. Se crea una vez por ejecución,
    así los contadores sobreviven a una desconexión del USB.
    """

    def __init__(self) -> None:
        self.latido: dict | None = None
        self.momento_latido: float | None = None
        self.latidos_perdidos = 0
        self.reinicios = 0
        self.enlace_puerto: str | None = None  # puerto_no_encontrado | puerto_ocupado
        self.pendiente = False  # hay un latido nuevo sin enviar
        self.ultimo_envio: float | None = None
        self.ultimo_fallo: float | None = None
        self.inicio: float | None = None  # primera consulta, para la espera inicial

    def registrar(self, latido: dict, ahora: float) -> str | None:
        """Guarda un latido; devuelve un aviso para el registro si algo cambió."""
        aviso = None
        previo = self.latido
        if previo is not None:
            if latido["seq"] < previo["seq"] or latido["uptime_s"] < previo["uptime_s"]:
                self.reinicios += 1
                aviso = "El Arduino se reinició (seq volvió a empezar)"
            elif latido["seq"] - previo["seq"] > 1:
                self.latidos_perdidos += latido["seq"] - previo["seq"] - 1
        if previo is None or previo["salud"] != latido["salud"]:
            aviso = aviso or f"Salud del Arduino: {latido['salud']}"
        self.latido = latido
        self.momento_latido = ahora
        self.enlace_puerto = None
        self.pendiente = True
        return aviso

    def puerto(self, enlace: str | None) -> None:
        """Estado del puerto: puerto_no_encontrado, puerto_ocupado o None si se abrió."""
        self.enlace_puerto = enlace

    def enlace(self, ahora: float) -> str:
        if self.enlace_puerto is not None:
            return self.enlace_puerto
        if self.momento_latido is None or ahora - self.momento_latido > SIN_DATOS:
            return "sin_heartbeat"
        return "ok"

    def debe_enviar(self, ahora: float) -> bool:
        if self.inicio is None:
            self.inicio = ahora
        if self.ultimo_fallo is not None and ahora - self.ultimo_fallo < REINTENTO_ENVIO:
            return False
        if (
            self.latido is None
            and self.enlace_puerto is None
            and ahora - self.inicio <= SIN_DATOS
        ):
            return False  # recién partimos: el Arduino calibra 2 s antes del primer latido
        if self.enlace(ahora) == "ok":
            return self.pendiente
        return self.ultimo_envio is None or ahora - self.ultimo_envio >= INTERVALO_DIAGNOSTICO

    def mensaje(self, ahora: float) -> dict:
        enlace = self.enlace(ahora)
        return {
            "estacion": "E6",
            "enlace": enlace,
            "latidos_perdidos": self.latidos_perdidos,
            "reinicios": self.reinicios,
            "hb": self.latido if enlace == "ok" else None,
        }

    def resultado_envio(self, ok: bool, ahora: float) -> None:
        if ok:
            self.ultimo_envio = ahora
            self.ultimo_fallo = None
            self.pendiente = False
        else:
            self.ultimo_fallo = ahora


def ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def construir_mensaje(
    id_lote: str,
    estado: str,
    timestamp: str,
    lectura_ldr: int | None = None,
) -> dict:
    estado_cinta, falla = MAPA_ESTADOS[estado]
    datos = {
        "estado_cinta": estado_cinta,
        "falla_mecanica_detectada": falla,
        # La cinta no identifica la mandarina (un solo sensor de luz)
        "id_fruta_en_cinta": None,
    }
    if lectura_ldr is not None:
        datos["lectura_ldr"] = lectura_ldr
    return {
        "id_lote": id_lote,
        "estacion": "E6",
        "timestamp": timestamp,
        "datos": datos,
    }


class Informador:
    """Decide cuándo enviar a E5. No hace E/S: recibe el reloj como número."""

    def __init__(self) -> None:
        self.estado: str | None = None  # último estado leído del Arduino
        self.lectura_ldr: int | None = None
        self.ultima_linea: float | None = None
        self.enviado: tuple[str, bool] | None = None  # último estado confirmado por E5
        self.ultimo_envio_ok: float | None = None
        self.ultimo_fallo: float | None = None

    def registrar(self, lectura: LecturaE6, ahora: float) -> None:
        self.estado = lectura.estado
        self.lectura_ldr = lectura.ldr
        self.ultima_linea = ahora

    def arduino_activo(self, ahora: float) -> bool:
        return self.ultima_linea is not None and ahora - self.ultima_linea <= SIN_DATOS

    def debe_enviar(self, ahora: float) -> bool:
        if self.estado is None or not self.arduino_activo(ahora):
            return False
        if self.ultimo_fallo is not None and ahora - self.ultimo_fallo < REINTENTO_ENVIO:
            return False  # la API no respondió hace poco: no insistir sin pausa
        if self.enviado != MAPA_ESTADOS[self.estado]:
            return True  # cambió lo que ve el dashboard
        return ahora - self.ultimo_envio_ok >= HEARTBEAT

    def resultado_envio(self, ok: bool, ahora: float, estado: str) -> None:
        if ok:
            self.enviado = MAPA_ESTADOS[estado]
            self.ultimo_envio_ok = ahora
            self.ultimo_fallo = None
        else:
            self.ultimo_fallo = ahora


class ClienteE5:
    """Envía a la API con urllib (sin dependencias) y conoce el lote activo."""

    def __init__(self, url: str, lote_fijo: str | None, dry_run: bool) -> None:
        self.url = url.rstrip("/")
        self.lote_fijo = lote_fijo
        self.dry_run = dry_run
        self._lote: str | None = None
        self._lote_consultado: float | None = None

    def id_lote(self, ahora: float) -> str:
        if self.lote_fijo:
            return self.lote_fijo
        if self.dry_run:
            return LOTE_SIN_DATOS
        if self._lote_consultado is None or ahora - self._lote_consultado >= REFRESCO_LOTE:
            self._lote_consultado = ahora
            try:
                with urllib.request.urlopen(
                    f"{self.url}/api/v1/estaciones/estado", timeout=TIMEOUT_HTTP
                ) as respuesta:
                    self._lote = json.load(respuesta).get("id_lote") or self._lote
            except (OSError, ValueError) as error:
                registrar(f"No se pudo consultar el lote activo: {error}")
        return self._lote or LOTE_SIN_DATOS

    def enviar(self, mensaje: dict) -> bool:
        return self._post("/api/v1/ingest/e6", mensaje)

    def enviar_diagnostico(self, mensaje: dict) -> bool:
        return self._post("/api/v1/diagnostico/e6", mensaje)

    def _post(self, ruta: str, mensaje: dict) -> bool:
        cuerpo = json.dumps(mensaje, ensure_ascii=False)
        if self.dry_run:
            print(cuerpo, flush=True)
            return True
        peticion = urllib.request.Request(
            f"{self.url}{ruta}",
            data=cuerpo.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=TIMEOUT_HTTP) as respuesta:
                return 200 <= respuesta.status < 300
        except urllib.error.HTTPError as error:
            detalle = error.read().decode("utf-8", errors="replace")[:300]
            registrar(f"E5 rechazó el mensaje a {ruta} ({error.code}): {detalle}")
        except OSError as error:
            registrar(f"No se pudo enviar a E5: {error}")
        return False


def registrar(texto: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {texto}", flush=True)


def buscar_puerto() -> str | None:
    """Primer Arduino conectado: /dev/ttyACM* (Uno original) o /dev/ttyUSB* (clones)."""
    for patron in ("/dev/ttyACM*", "/dev/ttyUSB*"):
        puertos = sorted(glob.glob(patron))
        if puertos:
            return puertos[0]
    return None


def abrir_puerto(ruta: str) -> int:
    """Abre el puerto a 9600 baudios en modo crudo (solo Linux)."""
    import termios

    fd = os.open(ruta, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        atributos = termios.tcgetattr(fd)
        atributos[0] = termios.IGNPAR  # iflag
        atributos[1] = 0  # oflag
        # HUPCL apagado: al cerrar no baja DTR, así reabrir el puerto (por
        # ejemplo al reiniciar este programa) no vuelve a reiniciar el Arduino.
        atributos[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # cflag
        atributos[3] = 0  # lflag
        atributos[4] = atributos[5] = termios.B9600  # velocidad entrada/salida
        termios.tcsetattr(fd, termios.TCSANOW, atributos)
        termios.tcflush(fd, termios.TCIFLUSH)
    except Exception:
        os.close(fd)
        raise
    return fd


def lineas_de_puerto(fd: int, espera: float = 0.5) -> Iterator[str | None]:
    """Entrega líneas completas; None cuando pasa `espera` sin datos."""
    pendiente = b""
    while True:
        listo, _, _ = select.select([fd], [], [], espera)
        if not listo:
            yield None
            continue
        datos = os.read(fd, 256)
        if not datos:
            raise OSError("El puerto serie se cerró (¿USB desconectado?)")
        pendiente += datos
        while b"\n" in pendiente:
            linea, pendiente = pendiente.split(b"\n", 1)
            yield linea.decode("ascii", errors="replace")
        if len(pendiente) > 1024:  # basura sin salto de línea (por ejemplo, otra velocidad)
            pendiente = b""


def lineas_de_stdin() -> Iterator[str | None]:
    for linea in sys.stdin:
        yield linea


def procesar(
    lineas: Iterator[str | None],
    informador: Informador,
    cliente: ClienteE5,
    reloj: Callable[[], float] = time.monotonic,
    salud: Salud | None = None,
) -> None:
    """Bucle principal: lee líneas, actualiza el estado y envía cuando corresponde.

    Sin `salud` solo hace el envío de producción (como antes del latido HB).
    """
    estado_anterior = None
    for linea in lineas:
        ahora = reloj()
        latido = interpretar_heartbeat(linea) if linea is not None else None
        if latido is not None:
            if salud is not None:
                aviso = salud.registrar(latido, ahora)
                if aviso:
                    registrar(aviso)
        elif linea is not None:
            lectura = interpretar_linea(linea)
            if lectura is not None:
                informador.registrar(lectura, ahora)
                if lectura.estado != estado_anterior:
                    registrar(f"Arduino: {lectura.estado} (LDR {lectura.ldr})")
                    estado_anterior = lectura.estado
            elif linea.strip():
                registrar(f"Línea ignorada del Arduino: {linea.strip()!r}")
        elif estado_anterior is not None and not informador.arduino_activo(ahora):
            registrar(f"Sin datos del Arduino por más de {SIN_DATOS:.0f} s")
            estado_anterior = None

        if informador.debe_enviar(ahora):
            estado = informador.estado
            if estado is None:
                continue
            mensaje = construir_mensaje(
                cliente.id_lote(ahora),
                estado,
                ahora_iso(),
                lectura_ldr=informador.lectura_ldr,
            )
            ok = cliente.enviar(mensaje)
            if ok and informador.enviado != MAPA_ESTADOS[estado]:
                registrar(f"E5: cinta {mensaje['datos']['estado_cinta']}")
            informador.resultado_envio(ok, ahora, estado)

        if salud is not None and salud.debe_enviar(ahora):
            mensaje_salud = salud.mensaje(ahora)
            ok = cliente.enviar_diagnostico(mensaje_salud)
            if ok and mensaje_salud["enlace"] != "ok" and salud.ultimo_envio is None:
                registrar(f"E5: Arduino {mensaje_salud['enlace']}")
            salud.resultado_envio(ok, ahora)


def informar_puerto(salud: Salud, cliente: ClienteE5, enlace: str) -> None:
    """Sin puerto: informa a E5 cada 1 s mientras espera para reintentar."""
    salud.puerto(enlace)
    fin = time.monotonic() + REINTENTO_PUERTO
    while time.monotonic() < fin:
        ahora = time.monotonic()
        if salud.debe_enviar(ahora):
            salud.resultado_envio(cliente.enviar_diagnostico(salud.mensaje(ahora)), ahora)
        time.sleep(INTERVALO_DIAGNOSTICO)


def leer_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Lee el Arduino de E6 por USB y envía el estado de la cinta a E5."
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API de E5")
    parser.add_argument(
        "--puerto", default=None, help="Puerto serie; por defecto el primer /dev/ttyACM* o /dev/ttyUSB*"
    )
    parser.add_argument(
        "--lote", default=None, help="id_lote fijo; por defecto el lote más reciente de E5"
    )
    parser.add_argument("--stdin", action="store_true", help="Leer las líneas desde la entrada estándar")
    parser.add_argument("--dry-run", action="store_true", help="Mostrar los JSON sin enviarlos")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = leer_args(argv)
    cliente = ClienteE5(args.url, args.lote, args.dry_run)
    salud = Salud()
    if args.stdin:
        procesar(lineas_de_stdin(), Informador(), cliente, salud=salud)
        return 0

    registrar(f"Lector de E6 iniciado; API {args.url}")
    while True:
        ruta = args.puerto or buscar_puerto()
        if ruta is None:
            registrar("No se encuentra el Arduino (/dev/ttyACM* o /dev/ttyUSB*); reintentando")
            informar_puerto(salud, cliente, "puerto_no_encontrado")
            continue
        try:
            fd = abrir_puerto(ruta)
        except OSError as error:
            registrar(f"No se pudo abrir {ruta}: {error}; reintentando")
            ocupado = error.errno == errno.EBUSY
            informar_puerto(salud, cliente, "puerto_ocupado" if ocupado else "puerto_no_encontrado")
            continue
        registrar(f"Puerto {ruta} abierto a {BAUDIOS} baudios")
        salud.puerto(None)  # puerto abierto: el enlace depende de los latidos
        try:
            procesar(lineas_de_puerto(fd), Informador(), cliente, salud=salud)
        except OSError as error:
            registrar(f"Se perdió el puerto {ruta}: {error}; reintentando")
        finally:
            os.close(fd)
        time.sleep(REINTENTO_PUERTO)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
