import asyncio
import hashlib
import json
import logging
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, event, func, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.communication_logs import (
    COMMUNICATION_LOG_LIMIT,
    CommunicationLogMiddleware,
    recent_communication_logs,
)
from app.config import (
    ALFA_SUAVIZADO,
    ALMACENAMIENTO_ALERTA_PORCENTAJE,
    CORS_ORIGINS,
    ESTACIONES,
    INTERVALO_REVISION_SENAL,
    MIN_FRUTAS_CLASIFICADOR,
    MIN_FRUTAS_LOTE_PRONOSTICO,
    MIN_LOTES_PRONOSTICO,
    SEGUNDOS_FRUTA_DETENIDA,
    SEGUNDOS_SIN_SENAL,
    VENTANA_CONFIANZA,
)
from app.db import DATABASE_PATH, SessionLocal, crear_tablas, get_db
from app.diagnostico import MONITOR_E6, alertas_de
from app.models import (
    Alerta,
    EventoCinta,
    ErrorEstacion,
    EventoDiagnostico,
    Fruta,
    ImagenE1,
    Lectura,
    Lote,
    MuestraDiagnosticoE6,
    PrediccionLote,
)
from app.prediccion import (
    FrutaTerminada,
    LoteTerminado,
    analizar,
    hay_resultado,
    predecir_categoria,
    publicar,
    rasgos_de,
)
from app.reglas import AlertaEvaluada, evaluar, evaluar_sin_senal
from app.schemas import (
    E1Payload,
    E2Payload,
    E3Payload,
    E4Payload,
    DiagnosticoE6,
    ErrorE1,
    E6Payload,
    ReinicioRequest,
)


logger = logging.getLogger(__name__)
PayloadIngesta = E1Payload | E2Payload | E3Payload | E4Payload | E6Payload
IMAGE_E1_DIR = DATABASE_PATH.parent / "imagenes_e1"
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024
MAX_E1_IMAGES = 500
IMAGE_FORMATS = {
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/webp": (
        ".webp",
        lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    ),
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    crear_tablas()
    monitor = asyncio.create_task(_monitor_senales())
    try:
        yield
    finally:
        monitor.cancel()
        try:
            await monitor
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="API de Supervisión y Trazabilidad - Estación 5",
    description="Ingesta y consulta de datos por mandarina para las estaciones PackIA.",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["*"],
)
app.add_middleware(CommunicationLogMiddleware)


def _insertar(tabla, valores: dict[str, Any], session: Session):
    dialect = session.get_bind().dialect.name
    tabla = getattr(tabla, "__table__", tabla)
    if dialect == "sqlite":
        return sqlite_insert(tabla).values(**valores)
    if dialect == "postgresql":
        return postgresql_insert(tabla).values(**valores)
    raise RuntimeError(f"Motor de base de datos no soportado: {dialect}")


def _respuesta_duplicada(lectura: Lectura) -> dict:
    return {
        "status": "success",
        "estacion": lectura.estacion,
        "id_lote": lectura.id_lote,
        "id_fruta": lectura.id_fruta,
        "lectura_id": lectura.id,
        "duplicado": True,
    }


def _obtener_o_crear_lote(session: Session, id_lote: str) -> Lote:
    lote = session.get(Lote, id_lote)
    if lote is None:
        lote = Lote(id_lote=id_lote)
        session.add(lote)
        session.flush()
    return lote


def _lote_activo(session: Session) -> Lote | None:
    return session.scalar(
        select(Lote)
        .where(Lote.estado == "activo")
        .order_by(Lote.creado_en.desc())
        .limit(1)
    )


def _lote_en_cierre(session: Session, id_lote: str | None = None) -> str | None:
    """Lote finalizado que aún espera a sus últimas mandarinas (el más reciente
    si no se indica cuál)."""
    consulta = select(PrediccionLote.id_lote).where(
        PrediccionLote.estado == "esperando_frutas"
    )
    if id_lote is not None:
        consulta = consulta.where(PrediccionLote.id_lote == id_lote)
    return session.scalar(
        consulta.order_by(PrediccionLote.solicitado_en.desc(), PrediccionLote.id.desc())
        .limit(1)
    )


def _asignar_lote_activo(
    payload: PayloadIngesta, session: Session
) -> PayloadIngesta:
    id_fruta = getattr(payload, "id_fruta", None)
    if id_fruta is not None:
        fruta = session.get(Fruta, id_fruta)
        if fruta is not None and _lote_en_cierre(session, fruta.id_lote) is not None:
            # La mandarina ya estaba en la línea al finalizar su lote: termina
            # su recorrido en él, aunque ya exista otro lote activo
            return payload.model_copy(update={"id_lote": fruta.id_lote})
    lote = _lote_activo(session)
    if lote is None and id_fruta is None:
        # E6 sin lote activo: la cinta sigue llevando las últimas mandarinas
        id_lote_cierre = _lote_en_cierre(session)
        if id_lote_cierre is not None:
            return payload.model_copy(update={"id_lote": id_lote_cierre})
    if lote is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No hay un lote activo; inicia uno desde el panel de producción",
        )
    return payload.model_copy(update={"id_lote": lote.id_lote})


def _obtener_o_crear_fruta(
    session: Session, id_fruta: str, id_lote: str, timestamp: datetime
) -> Fruta:
    fruta = session.get(Fruta, id_fruta)
    if fruta is not None and fruta.id_lote != id_lote:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El id_fruta ya está asociado a otro lote",
        )
    if fruta is None:
        fruta = Fruta(id_fruta=id_fruta, id_lote=id_lote, ingreso=timestamp)
        session.add(fruta)
        session.flush()
    elif timestamp < fruta.ingreso:
        fruta.ingreso = timestamp
    return fruta


def _actualizar_fruta(fruta: Fruta, payload: PayloadIngesta) -> None:
    if isinstance(payload, E1Payload):
        fruta.e1_validez_imagen = payload.datos.validez_imagen
        fruta.e1_estado_captura = payload.datos.estado_captura
        fruta.e1_posicion_correcta = payload.datos.posicion_correcta
    elif isinstance(payload, E2Payload):
        fruta.e2_calidad_visual = payload.datos.calidad_visual
        fruta.e2_confianza_visual = payload.datos.confianza_visual
        fruta.e2_defectos = payload.datos.defectos_detectados
        fruta.e2_descartada = payload.datos.descartada
    elif isinstance(payload, E3Payload):
        fruta.e3_diametro_mm = payload.datos.diametro_mm
        fruta.e3_tamano = payload.datos.tamano
    elif isinstance(payload, E4Payload):
        fruta.e4_categoria_final = payload.datos.categoria_final
        fruta.e4_probabilidad = payload.datos.probabilidad
        fruta.e4_revision_manual = payload.datos.requiere_revision_manual


def _confianzas_recientes(session: Session, payload_hash: str) -> list[float]:
    lecturas = session.scalars(
        select(Lectura)
        .where(
            Lectura.estacion == "E2",
            Lectura.payload_hash != payload_hash,
        )
        .order_by(Lectura.ts_recepcion.desc(), Lectura.id.desc())
        .limit(VENTANA_CONFIANZA - 1)
    ).all()
    return [
        lectura.payload["datos"]["confianza_visual"]
        for lectura in lecturas
        if "confianza_visual" in lectura.payload.get("datos", {})
    ]


def _registrar_alertas(
    session: Session,
    id_lote: str,
    alertas: list[AlertaEvaluada],
) -> None:
    for alerta in alertas:
        dedupe_source = (
            f"{alerta.codigo}|{id_lote}|{alerta.id_fruta or ''}"
        )
        dedupe_key = hashlib.sha256(dedupe_source.encode("utf-8")).hexdigest()
        activa = session.scalar(
            select(Alerta.id).where(
                Alerta.dedupe_key == dedupe_key,
                Alerta.resuelta.is_(False),
            )
        )
        if activa is None:
            session.add(
                Alerta(
                    id_lote=id_lote,
                    id_fruta=alerta.id_fruta,
                    estacion=alerta.estacion,
                    severidad=alerta.severidad,
                    mensaje=alerta.mensaje,
                    dedupe_key=dedupe_key,
                )
            )


def _registrar_alertas_sin_senal(session: Session) -> None:
    evento_cinta = session.scalar(
        select(EventoCinta)
        .join(Lectura, EventoCinta.lectura_id == Lectura.id)
        .order_by(Lectura.ts_recepcion.desc(), EventoCinta.id.desc())
        .limit(1)
    )
    if evento_cinta is None:
        return

    lectura_cinta = session.get(Lectura, evento_cinta.lectura_id)
    if lectura_cinta is None:
        raise RuntimeError("El evento de cinta no tiene una lectura asociada")

    ultimas_lecturas = {}
    for estacion in ESTACIONES:
        lectura = session.scalar(
            select(Lectura)
            .where(Lectura.estacion == estacion)
            .order_by(Lectura.ts_recepcion.desc(), Lectura.id.desc())
            .limit(1)
        )
        if lectura is not None:
            ultimas_lecturas[estacion] = lectura

    alertas = evaluar_sin_senal(
        {
            estacion: lectura.ts_recepcion
            for estacion, lectura in ultimas_lecturas.items()
        },
        cinta_en_marcha=(
            evento_cinta.estado_cinta == "normal" and not evento_cinta.falla_mecanica
        ),
        inicio_marcha=lectura_cinta.ts_recepcion,
        ahora=datetime.now(timezone.utc),
        segundos_sin_senal=SEGUNDOS_SIN_SENAL,
    )
    for alerta in alertas:
        lectura = ultimas_lecturas.get(alerta.estacion)
        id_lote = lectura.id_lote if lectura is not None else evento_cinta.id_lote
        _registrar_alertas(session, id_lote, [alerta])


def _registrar_alertas_diagnostico(session: Session, eventos) -> None:
    """Las alertas del diagnóstico de E6 van al lote activo; sin lote, solo
    queda el evento en el panel de diagnóstico."""
    alertas = alertas_de(eventos)
    if not alertas:
        return
    lote = _lote_activo(session)
    if lote is not None:
        _registrar_alertas(session, lote.id_lote, alertas)


def _evaluar_y_registrar_alertas(
    session: Session, payload: PayloadIngesta, payload_hash: str
) -> None:
    confianza_reciente = (
        _confianzas_recientes(session, payload_hash)
        if isinstance(payload, E2Payload)
        else ()
    )
    _registrar_alertas(
        session,
        payload.id_lote,
        evaluar(payload, confianza_reciente=confianza_reciente),
    )
    _registrar_alertas_sin_senal(session)


def _primera_lectura(session: Session, id_fruta: str, estacion: str) -> Lectura | None:
    return session.scalar(
        select(Lectura)
        .where(Lectura.id_fruta == id_fruta, Lectura.estacion == estacion)
        .order_by(Lectura.ts_estacion, Lectura.id)
        .limit(1)
    )


def _cerrar_fruta_si_clasificada(session: Session, id_fruta: str | None) -> None:
    """Cierra la mandarina cuando sale de la línea.

    E4 manda: con su categoría, la mandarina sale en E4. Sin E4, si E2 la
    descartó con el servo, sale en E2 como rechazo.
    """
    if id_fruta is None:
        return
    fruta = session.get(Fruta, id_fruta)
    if fruta is None:
        return
    if fruta.e4_categoria_final is None:
        if fruta.e2_descartada:
            lectura_e2 = _primera_lectura(session, id_fruta, "E2")
            if lectura_e2 is None:
                raise RuntimeError("La fruta descartada no tiene lectura E2 asociada")
            fruta.salida = lectura_e2.ts_estacion
            fruta.estado = "rechazo"
        return

    lectura_e4 = _primera_lectura(session, id_fruta, "E4")
    if lectura_e4 is None:
        raise RuntimeError("La fruta clasificada no tiene lectura E4 asociada")

    fruta.salida = lectura_e4.ts_estacion
    if fruta.e4_categoria_final == "rechazo":
        fruta.estado = "rechazo"
    elif session.scalar(
        select(Alerta.id).where(Alerta.id_fruta == id_fruta).limit(1)
    ) is not None:
        fruta.estado = "anomalia"
    else:
        fruta.estado = "ok"


def _revisar_senales() -> None:
    with SessionLocal() as session:
        try:
            _registrar_alertas_sin_senal(session)
            _registrar_alertas_diagnostico(
                session,
                MONITOR_E6.revisar_lector(session, datetime.now(timezone.utc)),
            )
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise


async def _monitor_senales() -> None:
    while True:
        try:
            await asyncio.to_thread(_revisar_senales)
        except SQLAlchemyError:
            logger.exception("No se pudo revisar el estado de señal de las estaciones")
        try:
            await asyncio.to_thread(_avanzar_predicciones)
        except SQLAlchemyError:
            logger.exception("No se pudo revisar el análisis de los lotes finalizados")
        await asyncio.sleep(INTERVALO_REVISION_SENAL)


# ---------- IA predictiva por lote (app/prediccion.py) ----------

ESTADOS_ANALISIS_PENDIENTE = ("esperando_frutas", "analizando")
# El monitor y la ruta que finaliza un lote pueden llegar a la vez: analiza uno
_candado_predicciones = threading.Lock()


def _finalizar_lote(session: Session, lote: Lote, ahora: datetime) -> PrediccionLote:
    """Marca el lote como finalizado y pide su análisis (sin commit)."""
    lote.estado = "finalizado"
    prediccion = session.scalar(
        select(PrediccionLote).where(PrediccionLote.id_lote == lote.id_lote)
    )
    if prediccion is None:
        prediccion = PrediccionLote(
            id_lote=lote.id_lote,
            estado="esperando_frutas",
            solicitado_en=ahora,
            actualizado_en=ahora,
        )
        session.add(prediccion)
    return prediccion


def _frutas_por_esperar(session: Session, id_lote: str, ahora: datetime) -> int:
    """Mandarinas en proceso que recibieron lecturas hace poco: aún pueden llegar a E4."""
    ultimas = session.execute(
        select(Fruta.id_fruta, func.max(Lectura.ts_recepcion))
        .join(Lectura, Lectura.id_fruta == Fruta.id_fruta)
        .where(Fruta.id_lote == id_lote, Fruta.estado == "en_proceso")
        .group_by(Fruta.id_fruta)
    ).all()
    limite = ahora - timedelta(seconds=SEGUNDOS_FRUTA_DETENIDA)
    return sum(1 for _, ultima in ultimas if ultima is not None and ultima > limite)


def _lotes_terminados(session: Session, id_lote: str) -> list[LoteTerminado]:
    """Lotes finalizados en orden cronológico, sin los que aún esperan mandarinas."""
    esperando = set(
        session.scalars(
            select(PrediccionLote.id_lote).where(
                PrediccionLote.estado == "esperando_frutas",
                PrediccionLote.id_lote != id_lote,
            )
        )
    )
    lotes = [
        lote
        for lote in session.scalars(
            select(Lote)
            .where(Lote.estado == "finalizado")
            .order_by(Lote.creado_en, Lote.id_lote)
        )
        if lote.id_lote not in esperando
    ]
    terminados = []
    for lote in lotes:
        frutas = session.scalars(
            select(Fruta).where(Fruta.id_lote == lote.id_lote).order_by(Fruta.ingreso)
        ).all()
        terminadas = tuple(
            FrutaTerminada(
                id_lote=lote.id_lote,
                calidad_visual=fruta.e2_calidad_visual,
                confianza_visual=fruta.e2_confianza_visual,
                defectos=(
                    tuple(fruta.e2_defectos or ())
                    if fruta.e2_calidad_visual is not None
                    else None
                ),
                tamano=fruta.e3_tamano,
                # Sin E4, la descartada por E2 cuenta como rechazo
                categoria_final=fruta.e4_categoria_final or "rechazo",
                ingreso=fruta.ingreso,
                salida=fruta.salida,
            )
            for fruta in frutas
            if fruta.salida is not None
            and (fruta.e4_categoria_final is not None or fruta.e2_descartada)
        )
        incompletas = sum(1 for fruta in frutas if fruta.estado == "en_proceso")
        terminados.append(LoteTerminado(lote.id_lote, terminadas, incompletas))
    return terminados


def _analizar_lote(session: Session, prediccion: PrediccionLote, ahora: datetime) -> None:
    resultado = analizar(
        _lotes_terminados(session, prediccion.id_lote),
        prediccion.id_lote,
        generado_en=ahora,
        alfa=ALFA_SUAVIZADO,
        min_lotes=MIN_LOTES_PRONOSTICO,
        min_frutas_lote=MIN_FRUTAS_LOTE_PRONOSTICO,
        min_frutas_clasificador=MIN_FRUTAS_CLASIFICADOR,
    )
    prediccion.resultado = resultado
    prediccion.generado_en = ahora
    prediccion.actualizado_en = ahora
    prediccion.frutas_pendientes = 0
    if hay_resultado(resultado):
        prediccion.estado = "lista"
        prediccion.mensaje = None
    else:
        prediccion.estado = "datos_insuficientes"
        prediccion.mensaje = resultado["pronostico_proximo_lote"].get("motivo")


def _avanzar_predicciones(ahora: datetime | None = None) -> list[str]:
    """Analiza los lotes finalizados que ya no esperan mandarinas.

    Lo llaman el monitor (cada 5 s) y la ruta que finaliza un lote. Solo hace
    commit cuando algo cambia, para no generar avisos en vivo de más.
    Devuelve los lotes analizados.
    """
    if not _candado_predicciones.acquire(blocking=False):
        return []
    try:
        ahora = ahora or datetime.now(timezone.utc)
        analizados = []
        with SessionLocal() as session:
            pendientes = session.scalars(
                select(PrediccionLote)
                .where(PrediccionLote.estado.in_(ESTADOS_ANALISIS_PENDIENTE))
                .order_by(PrediccionLote.solicitado_en, PrediccionLote.id)
            ).all()
            for prediccion in pendientes:
                if prediccion.estado == "esperando_frutas":
                    faltan = _frutas_por_esperar(session, prediccion.id_lote, ahora)
                    if faltan:
                        if prediccion.frutas_pendientes != faltan:
                            prediccion.frutas_pendientes = faltan
                            prediccion.mensaje = (
                                f"Esperando {faltan} mandarina(s) en proceso"
                            )
                            prediccion.actualizado_en = ahora
                            session.commit()
                        continue
                    prediccion.estado = "analizando"
                    prediccion.frutas_pendientes = 0
                    prediccion.mensaje = None
                    prediccion.actualizado_en = ahora
                    session.commit()
                id_lote = prediccion.id_lote
                try:
                    _analizar_lote(session, prediccion, ahora)
                    session.commit()
                    analizados.append(id_lote)
                except Exception:
                    session.rollback()
                    logger.exception("No se pudo analizar el lote %s", id_lote)
                    fallida = session.get(PrediccionLote, prediccion.id)
                    if fallida is not None:
                        fallida.estado = "error"
                        fallida.mensaje = "El análisis falló; revisar el registro de la API"
                        fallida.actualizado_en = ahora
                        session.commit()
        return analizados
    finally:
        _candado_predicciones.release()


def _clasificador_vigente(session: Session) -> tuple[dict, str, set[str]] | None:
    """Modelo del análisis más reciente con clasificador: (modelo, lote, lotes usados)."""
    for prediccion in session.scalars(
        select(PrediccionLote)
        .where(PrediccionLote.estado == "lista")
        .order_by(PrediccionLote.generado_en.desc(), PrediccionLote.id.desc())
    ):
        clasificador = (prediccion.resultado or {}).get("clasificador") or {}
        if clasificador.get("disponible") and clasificador.get("modelo"):
            return (
                clasificador["modelo"],
                prediccion.id_lote,
                set(clasificador.get("lotes_entrenamiento", [])),
            )
    return None


def _prediccion_ia(fruta: Fruta, vigente) -> dict | None:
    """Categoría que predice la IA para una mandarina que el modelo no vio al entrenar."""
    if vigente is None:
        return None
    modelo, id_lote_modelo, lotes_entrenamiento = vigente
    if fruta.id_lote in lotes_entrenamiento:
        return None
    prediccion = predecir_categoria(
        modelo,
        rasgos_de(
            fruta.e2_calidad_visual,
            fruta.e2_confianza_visual,
            fruta.e2_defectos,
            fruta.e3_tamano,
        ),
    )
    if prediccion is None:
        return None
    return {
        **prediccion,
        "id_lote_modelo": id_lote_modelo,
        "acierto": (
            prediccion["categoria"] == fruta.e4_categoria_final
            if fruta.e4_categoria_final is not None
            else None
        ),
    }


def _prediccion_a_dict(prediccion: PrediccionLote) -> dict:
    return {
        "id_lote": prediccion.id_lote,
        "estado": prediccion.estado,
        "frutas_pendientes": prediccion.frutas_pendientes,
        "mensaje": prediccion.mensaje,
        "solicitado_en": prediccion.solicitado_en,
        "actualizado_en": prediccion.actualizado_en,
        "generado_en": prediccion.generado_en,
        "resultado": publicar(prediccion.resultado),
    }


def _guardar_lectura(session: Session, payload: PayloadIngesta) -> dict:
    datos = payload.model_dump(mode="json")
    json_canonico = json.dumps(
        datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    payload_hash = hashlib.sha256(json_canonico.encode("utf-8")).hexdigest()

    existente = session.scalar(
        select(Lectura).where(Lectura.payload_hash == payload_hash)
    )
    if existente is not None:
        return _respuesta_duplicada(existente)

    _obtener_o_crear_lote(session, payload.id_lote)
    id_fruta = getattr(payload, "id_fruta", None)
    fruta = (
        _obtener_o_crear_fruta(
            session, id_fruta, payload.id_lote, payload.timestamp
        )
        if id_fruta is not None
        else None
    )
    lectura_values = {
        "id_lote": payload.id_lote,
        "id_fruta": id_fruta,
        "estacion": payload.estacion,
        "ts_estacion": payload.timestamp,
        "payload": datos,
        "payload_hash": payload_hash,
    }
    insert = _insertar(Lectura, lectura_values, session)
    inserted = session.execute(
        insert.on_conflict_do_nothing(index_elements=["payload_hash"])
    )
    if inserted.rowcount == 0:
        session.rollback()
        existente = session.scalar(
            select(Lectura).where(Lectura.payload_hash == payload_hash)
        )
        if existente is None:
            raise RuntimeError("No se encontró la lectura duplicada tras el conflicto")
        return _respuesta_duplicada(existente)

    lectura = session.scalar(
        select(Lectura).where(Lectura.payload_hash == payload_hash)
    )
    if lectura is None:
        raise RuntimeError("No se pudo recuperar la lectura recién insertada")

    if fruta is not None:
        _actualizar_fruta(fruta, payload)
        if fruta.e2_descartada and isinstance(payload, (E3Payload, E4Payload)):
            # El servo de E2 debía sacarla, pero siguió en la línea
            _registrar_alertas(
                session,
                payload.id_lote,
                [
                    AlertaEvaluada(
                        "e2_descarte_no_efectivo",
                        "E2",
                        "alerta",
                        f"E2 descartó {id_fruta}, pero siguió en la línea "
                        f"(llegó la lectura de {payload.estacion})",
                        id_fruta,
                    )
                ],
            )

    if isinstance(payload, E6Payload):
        session.add(
            EventoCinta(
                id_lote=payload.id_lote,
                lectura_id=lectura.id,
                estado_cinta=payload.datos.estado_cinta,
                falla_mecanica=payload.datos.falla_mecanica_detectada,
                id_fruta_en_cinta=payload.datos.id_fruta_en_cinta,
                ts=payload.timestamp,
            )
        )

    try:
        session.flush()
        _evaluar_y_registrar_alertas(session, payload, payload_hash)
        session.flush()
        _cerrar_fruta_si_clasificada(session, id_fruta)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.exception("No se pudo guardar una lectura de %s", payload.estacion)
        raise

    return {
        "status": "success",
        "estacion": payload.estacion,
        "id_lote": payload.id_lote,
        "id_fruta": id_fruta,
        "lectura_id": lectura.id,
        "duplicado": False,
    }


@app.post("/api/v1/ingest/e1", status_code=status.HTTP_201_CREATED, tags=["Ingesta"])
def ingest_e1(payload: E1Payload, session: Session = Depends(get_db)):
    payload = _asignar_lote_activo(payload, session)
    return _guardar_lectura(session, payload)


TIPOS_ERROR_E1 = {
    "camara_no_disponible": "Cámara no disponible",
    "captura_incompleta": "Captura incompleta",
    "captura_error": "Error de captura",
    "entrega_fallida": "Entrega fallida",
    "otro": "Error",
}


def _error_a_dict(error: ErrorEstacion) -> dict:
    return {
        "id": error.id,
        "estacion": error.estacion,
        "id_lote": error.id_lote,
        "id_fruta": error.id_fruta,
        "tipo": error.tipo,
        "severidad": error.severidad,
        "mensaje": error.mensaje,
        "detalle": error.detalle,
        "timestamp": error.ts_estacion,
        "recibido_en": error.recibido_en,
    }


@app.post(
    "/api/v1/ingest/e1/error",
    status_code=status.HTTP_201_CREATED,
    tags=["Ingesta"],
)
def ingest_error_e1(error: ErrorE1, session: Session = Depends(get_db)):
    """Error de E1 que no llega como lectura de una mandarina: cámara que no
    abre, captura incompleta o con error, o entrega fallida.

    Se guarda siempre, aunque no haya lote activo. Si hay un lote (el de la
    mandarina, si ya existe, o el activo), además queda como alerta en el
    dashboard. Reenviar el mismo error no lo duplica."""
    datos = error.model_dump(mode="json")
    json_canonico = json.dumps(
        datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    payload_hash = hashlib.sha256(json_canonico.encode("utf-8")).hexdigest()
    existente = session.scalar(
        select(ErrorEstacion).where(ErrorEstacion.payload_hash == payload_hash)
    )
    if existente is not None:
        return {**_error_a_dict(existente), "duplicado": True}

    # El lote lo decide E5, como en la ingesta: el de la mandarina si ya existe
    fruta = session.get(Fruta, error.id_fruta) if error.id_fruta else None
    lote = _lote_activo(session)
    id_lote = fruta.id_lote if fruta is not None else (lote.id_lote if lote else None)

    registro = ErrorEstacion(
        estacion="E1",
        id_lote=id_lote,
        id_fruta=error.id_fruta,
        tipo=error.tipo,
        severidad=error.severidad,
        mensaje=error.mensaje,
        detalle=error.detalle,
        ts_estacion=error.timestamp,
        payload_hash=payload_hash,
    )
    try:
        session.add(registro)
        if id_lote is not None:
            _registrar_alertas(
                session,
                id_lote,
                [
                    AlertaEvaluada(
                        f"e1_{error.tipo}",
                        "E1",
                        error.severidad,
                        f"{TIPOS_ERROR_E1[error.tipo]}: {error.mensaje}"[:300],
                        error.id_fruta,
                    )
                ],
            )
        session.commit()
    except IntegrityError:
        # Dos envíos iguales a la vez: el otro ya lo guardó
        session.rollback()
        existente = session.scalar(
            select(ErrorEstacion).where(ErrorEstacion.payload_hash == payload_hash)
        )
        if existente is None:
            raise
        return {**_error_a_dict(existente), "duplicado": True}
    except SQLAlchemyError:
        session.rollback()
        logger.exception("No se pudo guardar un error de E1")
        raise
    return {**_error_a_dict(registro), "duplicado": False, "alerta": id_lote is not None}


@app.get("/api/v1/errores", tags=["Consultas"])
def listar_errores(
    estacion: str | None = Query(default=None, pattern="^E[1-6]$"),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_db),
):
    """Errores informados por las estaciones, del más reciente al más antiguo."""
    consulta = select(ErrorEstacion)
    if estacion is not None:
        consulta = consulta.where(ErrorEstacion.estacion == estacion)
    errores = session.scalars(
        consulta.order_by(ErrorEstacion.recibido_en.desc(), ErrorEstacion.id.desc())
        .limit(limit)
    ).all()
    return {"errores": [_error_a_dict(e) for e in errores]}


def _imagen_a_dict(imagen: ImagenE1) -> dict:
    return {
        "id_imagen": imagen.id_imagen,
        "id_lote": imagen.id_lote,
        "id_fruta": imagen.id_fruta,
        "mime_type": imagen.mime_type,
        "size_bytes": imagen.size_bytes,
        "recibida_en": imagen.recibida_en,
        "url": f"/api/v1/imagenes-e1/{imagen.id_imagen}",
    }


@app.post(
    "/api/v1/ingest/e1/imagen",
    status_code=status.HTTP_201_CREATED,
    tags=["Ingesta"],
)
async def ingest_imagen_e1(
    id_fruta: str = Form(min_length=1, max_length=100),
    imagen: UploadFile = File(...),
    session: Session = Depends(get_db),
):
    lote = _lote_activo(session)
    if lote is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No hay un lote activo; inicia uno desde el panel de producción",
        )
    fruta = session.get(Fruta, id_fruta)
    if fruta is None or fruta.id_lote != lote.id_lote:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registra primero la fruta E1 del lote activo antes de subir la imagen",
        )

    formato = IMAGE_FORMATS.get(imagen.content_type or "")
    if formato is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Formato no admitido; usa JPEG, PNG o WebP",
        )

    contenido = await imagen.read(MAX_IMAGE_SIZE_BYTES + 1)
    await imagen.close()
    if not contenido:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La imagen está vacía",
        )
    if len(contenido) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="La imagen supera el máximo de 10 MiB",
        )

    extension, validar_firma = formato
    if not validar_firma(contenido):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="El contenido no coincide con el formato declarado",
        )

    sha256 = hashlib.sha256(contenido).hexdigest()
    existente = session.scalar(
        select(ImagenE1).where(
            ImagenE1.id_fruta == id_fruta,
            ImagenE1.sha256 == sha256,
        )
    )
    if existente is not None:
        return {**_imagen_a_dict(existente), "duplicado": True}

    id_imagen = uuid.uuid4().hex
    nombre_archivo = f"{id_imagen}{extension}"
    IMAGE_E1_DIR.mkdir(parents=True, exist_ok=True)
    ruta_archivo = IMAGE_E1_DIR / nombre_archivo
    try:
        ruta_archivo.write_bytes(contenido)
    except OSError as error:
        logger.exception("No se pudo guardar una imagen recibida desde E1")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo guardar la imagen en el servidor",
        ) from error

    registro = ImagenE1(
        id_imagen=id_imagen,
        id_lote=lote.id_lote,
        id_fruta=id_fruta,
        nombre_archivo=nombre_archivo,
        mime_type=imagen.content_type,
        size_bytes=len(contenido),
        sha256=sha256,
    )
    try:
        session.add(registro)
        session.flush()
        antiguas = session.scalars(
            select(ImagenE1)
            .order_by(ImagenE1.recibida_en.desc(), ImagenE1.id_imagen.desc())
            .offset(MAX_E1_IMAGES)
        ).all()
        for antigua in antiguas:
            session.delete(antigua)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        ruta_archivo.unlink(missing_ok=True)
        existente = session.scalar(
            select(ImagenE1).where(
                ImagenE1.id_fruta == id_fruta,
                ImagenE1.sha256 == sha256,
            )
        )
        if existente is not None:
            return {**_imagen_a_dict(existente), "duplicado": True}
        logger.exception("Conflicto al registrar una imagen de E1")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo registrar la imagen por un conflicto de datos",
        ) from error
    except SQLAlchemyError as error:
        session.rollback()
        ruta_archivo.unlink(missing_ok=True)
        logger.exception("No se pudo registrar una imagen de E1")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo registrar la imagen en la base de datos",
        ) from error

    for antigua in antiguas:
        try:
            (IMAGE_E1_DIR / antigua.nombre_archivo).unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "No se pudo eliminar la imagen antigua %s",
                antigua.id_imagen,
            )

    return {**_imagen_a_dict(registro), "duplicado": False}


@app.get("/api/v1/imagenes-e1", tags=["Consultas"])
def listar_imagenes_e1(
    limit: int = Query(default=50, ge=1, le=MAX_E1_IMAGES),
    session: Session = Depends(get_db),
):
    imagenes = session.scalars(
        select(ImagenE1)
        .order_by(ImagenE1.recibida_en.desc(), ImagenE1.id_imagen.desc())
        .limit(limit)
    ).all()
    total = session.scalar(select(func.count()).select_from(ImagenE1)) or 0
    return {"total": total, "imagenes": [_imagen_a_dict(i) for i in imagenes]}


@app.get("/api/v1/imagenes-e1/{id_imagen}", tags=["Consultas"])
def obtener_imagen_e1(
    id_imagen: str,
    session: Session = Depends(get_db),
):
    imagen = session.get(ImagenE1, id_imagen)
    if imagen is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe la imagen solicitada",
        )
    ruta_archivo = (IMAGE_E1_DIR / imagen.nombre_archivo).resolve()
    if ruta_archivo.parent != IMAGE_E1_DIR.resolve() or not ruta_archivo.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El archivo de imagen no está disponible",
        )
    return FileResponse(ruta_archivo, media_type=imagen.mime_type)


@app.get("/api/v1/sistema/comunicaciones", tags=["Sistema"])
def consultar_comunicaciones(
    limit: int = Query(default=COMMUNICATION_LOG_LIMIT, ge=1, le=COMMUNICATION_LOG_LIMIT),
):
    return {
        "total": len(recent_communication_logs(COMMUNICATION_LOG_LIMIT)),
        "limite": COMMUNICATION_LOG_LIMIT,
        "eventos": recent_communication_logs(limit),
    }


@app.post("/api/v1/ingest/e2", status_code=status.HTTP_201_CREATED, tags=["Ingesta"])
def ingest_e2(payload: E2Payload, session: Session = Depends(get_db)):
    payload = _asignar_lote_activo(session=session, payload=payload)
    return _guardar_lectura(session, payload)


@app.post("/api/v1/ingest/e3", status_code=status.HTTP_201_CREATED, tags=["Ingesta"])
def ingest_e3(payload: E3Payload, session: Session = Depends(get_db)):
    payload = _asignar_lote_activo(session=session, payload=payload)
    return _guardar_lectura(session, payload)


@app.post("/api/v1/ingest/e4", status_code=status.HTTP_201_CREATED, tags=["Ingesta"])
def ingest_e4(payload: E4Payload, session: Session = Depends(get_db)):
    payload = _asignar_lote_activo(session=session, payload=payload)
    return _guardar_lectura(session, payload)


@app.post("/api/v1/ingest/e6", status_code=status.HTTP_201_CREATED, tags=["Ingesta"])
def ingest_e6(payload: E6Payload, session: Session = Depends(get_db)):
    payload = _asignar_lote_activo(session=session, payload=payload)
    return _guardar_lectura(session, payload)


def _alerta_a_dict(alerta: Alerta) -> dict:
    return {
        "id": alerta.id,
        "id_lote": alerta.id_lote,
        "id_fruta": alerta.id_fruta,
        "severidad": alerta.severidad,
        "estacion": alerta.estacion,
        "mensaje": alerta.mensaje,
        "creada_en": alerta.creado_en,
        "resuelta": alerta.resuelta,
    }


def _fruta_a_dict(session: Session, fruta: Fruta, vigente=None) -> dict:
    alertas = session.scalars(
        select(Alerta).where(Alerta.id_fruta == fruta.id_fruta)
    ).all()
    return {
        "id_fruta": fruta.id_fruta,
        "estado": fruta.estado,
        "ingreso": fruta.ingreso,
        "salida": fruta.salida,
        "calidad_visual": fruta.e2_calidad_visual,
        "confianza_visual": fruta.e2_confianza_visual,
        "defectos_detectados": fruta.e2_defectos or [],
        "descartada_e2": fruta.e2_descartada,
        "diametro_mm": fruta.e3_diametro_mm,
        "tamano": fruta.e3_tamano,
        "categoria_final": fruta.e4_categoria_final,
        "probabilidad": fruta.e4_probabilidad,
        "alertas": len(alertas),
        "prediccion_ia": _prediccion_ia(fruta, vigente),
    }


@app.get("/api/v1/lotes", tags=["Consultas"])
def listar_lotes(session: Session = Depends(get_db)):
    lotes = session.scalars(select(Lote).order_by(Lote.creado_en.desc())).all()
    return [
        {
            "id_lote": lote.id_lote,
            "creado_en": lote.creado_en,
            "estado": lote.estado,
            "total_frutas": session.scalar(
                select(func.count(Fruta.id_fruta)).where(Fruta.id_lote == lote.id_lote)
            ),
            "prediccion": session.scalar(
                select(PrediccionLote.estado).where(
                    PrediccionLote.id_lote == lote.id_lote
                )
            ),
        }
        for lote in lotes
    ]


@app.post("/api/v1/lotes", status_code=status.HTTP_201_CREATED, tags=["Producción"])
def iniciar_nuevo_lote(
    background: BackgroundTasks, session: Session = Depends(get_db)
):
    """Finaliza el lote activo (y pide su análisis) e inicia otro."""
    ahora = datetime.now(timezone.utc)
    id_lote = (
        f"LOTE-{ahora.strftime('%Y%m%d-%H%M%SZ')}-"
        f"{uuid.uuid4().hex[:8].upper()}"
    )
    try:
        activos = session.scalars(select(Lote).where(Lote.estado == "activo")).all()
        for activo in activos:
            _finalizar_lote(session, activo, ahora)
        lote = Lote(id_lote=id_lote, creado_en=ahora, estado="activo")
        session.add(lote)
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        logger.exception("No se pudo iniciar un nuevo lote")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo iniciar el nuevo lote",
        ) from error
    if activos:
        background.add_task(_avanzar_predicciones)
    return {
        "id_lote": lote.id_lote,
        "creado_en": lote.creado_en,
        "estado": lote.estado,
        "total_frutas": 0,
        "prediccion": None,
    }


@app.post(
    "/api/v1/lotes/{id_lote}/finalizar",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Producción"],
)
def finalizar_lote(
    id_lote: str, background: BackgroundTasks, session: Session = Depends(get_db)
):
    """Finaliza el lote y pide el análisis de IA, que parte cuando todas sus
    mandarinas terminan el recorrido. Repetirlo no repite el análisis."""
    lote = session.get(Lote, id_lote)
    if lote is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    try:
        prediccion = _finalizar_lote(session, lote, datetime.now(timezone.utc))
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        logger.exception("No se pudo finalizar el lote %s", id_lote)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo finalizar el lote",
        ) from error
    if prediccion.estado in ESTADOS_ANALISIS_PENDIENTE:
        background.add_task(_avanzar_predicciones)
    return _prediccion_a_dict(prediccion)


@app.get("/api/v1/lotes/{id_lote}/prediccion", tags=["Predicción"])
def obtener_prediccion_lote(id_lote: str, session: Session = Depends(get_db)):
    """Estado y resultado del análisis de IA de un lote."""
    if session.get(Lote, id_lote) is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    prediccion = session.scalar(
        select(PrediccionLote).where(PrediccionLote.id_lote == id_lote)
    )
    if prediccion is None:
        raise HTTPException(
            status_code=404,
            detail="El lote no se ha finalizado; su análisis aún no se pide",
        )
    return _prediccion_a_dict(prediccion)


def _eliminar_archivos_imagenes() -> int:
    if not IMAGE_E1_DIR.exists():
        return 0

    eliminadas = 0
    errores = []
    try:
        for ruta in IMAGE_E1_DIR.iterdir():
            if not ruta.is_file():
                continue
            try:
                ruta.unlink()
                eliminadas += 1
            except OSError:
                logger.exception("No se pudo eliminar el archivo de imagen %s", ruta)
                errores.append(ruta.name)
    except OSError as error:
        logger.exception("No se pudo recorrer el directorio de imágenes de E1")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Se borraron los registros, pero no se pudieron revisar las fotos",
        ) from error

    if errores:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                f"Se borraron los registros, pero no se pudieron eliminar "
                f"{len(errores)} archivos de imagen"
            ),
        )
    return eliminadas


@app.post("/api/v1/sistema/reiniciar", tags=["Sistema"])
def reiniciar_datos_produccion(
    solicitud: ReinicioRequest,
    session: Session = Depends(get_db),
):
    if solicitud.confirmacion != "BORRAR":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La confirmación debe ser exactamente BORRAR",
        )
    conteos = {}
    try:
        for modelo in (
            PrediccionLote,
            ErrorEstacion,
            EventoCinta,
            Alerta,
            ImagenE1,
            Lectura,
            Fruta,
            Lote,
        ):
            resultado = session.execute(delete(modelo))
            conteos[modelo.__tablename__] = resultado.rowcount or 0
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        logger.exception("No se pudieron borrar los registros de producción")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudieron borrar los registros de producción",
        ) from error

    archivos_imagen_eliminados = _eliminar_archivos_imagenes()
    return {
        "status": "success",
        "registros_eliminados": conteos,
        "archivos_imagen_eliminados": archivos_imagen_eliminados,
    }


@app.get("/api/v1/lotes/{id_lote}/frutas", tags=["Consultas"])
def listar_frutas(
    id_lote: str,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
):
    if session.get(Lote, id_lote) is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    frutas = session.scalars(
        select(Fruta)
        .where(Fruta.id_lote == id_lote)
        .order_by(Fruta.ingreso.desc(), Fruta.id_fruta)
        .limit(limit)
    ).all()
    total = session.scalar(
        select(func.count(Fruta.id_fruta)).where(Fruta.id_lote == id_lote)
    )
    vigente = _clasificador_vigente(session)
    return {
        "id_lote": id_lote,
        "total_frutas": total,
        "frutas": [_fruta_a_dict(session, fruta, vigente) for fruta in frutas],
    }


@app.get("/api/v1/frutas/{id_fruta}", tags=["Consultas"])
def obtener_trazabilidad_fruta(id_fruta: str, session: Session = Depends(get_db)):
    fruta = session.get(Fruta, id_fruta)
    if fruta is None:
        raise HTTPException(status_code=404, detail="Fruta no encontrada")

    lecturas = {
        lectura.estacion: lectura
        for lectura in session.scalars(
            select(Lectura)
            .where(Lectura.id_fruta == id_fruta)
            .order_by(Lectura.ts_estacion, Lectura.id)
        ).all()
    }
    alertas = session.scalars(
        select(Alerta)
        .where(Alerta.id_fruta == id_fruta)
        .order_by(Alerta.creado_en.desc(), Alerta.id.desc())
    ).all()
    return {
        "id_lote": fruta.id_lote,
        "id_fruta": fruta.id_fruta,
        "estado": fruta.estado,
        "ingreso": fruta.ingreso,
        "salida": fruta.salida,
        "e1": (
            {
                "timestamp": lecturas["E1"].ts_estacion,
                "validez_imagen": fruta.e1_validez_imagen,
                "estado_captura": fruta.e1_estado_captura,
                "posicion_correcta": fruta.e1_posicion_correcta,
            }
            if "E1" in lecturas
            else None
        ),
        "e2": (
            {
                "timestamp": lecturas["E2"].ts_estacion,
                "calidad_visual": fruta.e2_calidad_visual,
                "confianza_visual": fruta.e2_confianza_visual,
                "defectos_detectados": fruta.e2_defectos or [],
                "descartada": fruta.e2_descartada,
            }
            if "E2" in lecturas
            else None
        ),
        "e3": (
            {
                "timestamp": lecturas["E3"].ts_estacion,
                "diametro_mm": fruta.e3_diametro_mm,
                "tamano": fruta.e3_tamano,
            }
            if "E3" in lecturas
            else None
        ),
        "e4": (
            {
                "timestamp": lecturas["E4"].ts_estacion,
                "categoria_final": fruta.e4_categoria_final,
                "probabilidad": fruta.e4_probabilidad,
                "requiere_revision_manual": fruta.e4_revision_manual,
            }
            if "E4" in lecturas
            else None
        ),
        "alertas": [_alerta_a_dict(alerta) for alerta in alertas],
        "prediccion_ia": _prediccion_ia(fruta, _clasificador_vigente(session)),
    }


@app.get("/api/v1/metricas", tags=["Consultas"])
def obtener_metricas(
    lote: str | None = None, session: Session = Depends(get_db)
):
    if lote is not None and session.get(Lote, lote) is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")

    ahora = datetime.now(timezone.utc)
    inicio_turno = (
        ahora.astimezone()
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
    )
    consulta_frutas = select(Fruta)
    consulta_alertas = select(func.count(Alerta.id)).where(
        Alerta.creado_en >= ahora - timedelta(hours=1)
    )
    if lote is not None:
        consulta_frutas = consulta_frutas.where(Fruta.id_lote == lote)
        consulta_alertas = consulta_alertas.where(Alerta.id_lote == lote)

    frutas = session.scalars(consulta_frutas).all()
    clasificadas = [
        fruta
        for fruta in frutas
        if fruta.e4_categoria_final is not None and fruta.salida is not None
    ]
    por_categoria = {
        "exportacion": 0,
        "mercado_nacional": 0,
        "proceso": 0,
        "rechazo": 0,
        "revision_manual": 0,
    }
    por_tamano = {"pequeno": 0, "mediano": 0, "grande": 0}
    for fruta in frutas:
        if fruta.e3_tamano is not None:
            por_tamano[fruta.e3_tamano] += 1
    for fruta in clasificadas:
        por_categoria[fruta.e4_categoria_final] += 1
    # Salieron de la línea en E2: el servo las sacó y nunca llegarán a E4
    descartadas_e2 = [
        fruta
        for fruta in frutas
        if fruta.e2_descartada
        and fruta.e4_categoria_final is None
        and fruta.salida is not None
    ]
    terminadas = clasificadas + descartadas_e2

    ultima_hora = ahora - timedelta(hours=1)
    frutas_por_hora = {}
    for fruta in terminadas:
        hora = fruta.salida.astimezone(timezone.utc).replace(
            minute=0, second=0, microsecond=0
        )
        clave = hora.isoformat().replace("+00:00", "Z")
        frutas_por_hora[clave] = frutas_por_hora.get(clave, 0) + 1

    alertas_ultima_hora = session.scalar(consulta_alertas) or 0
    turno = [fruta for fruta in terminadas if fruta.salida >= inicio_turno]
    recientes = [fruta for fruta in terminadas if fruta.salida >= ultima_hora]
    # Rechazo = las que E4 clasifica como rechazo más las que descarta E2
    rechazadas = por_categoria["rechazo"] + len(descartadas_e2)

    return {
        "id_lote": lote,
        "desde": inicio_turno,
        "hasta": ahora,
        "frutas_turno": len(turno),
        "frutas_ultima_hora": len(recientes),
        "frutas_terminadas": len(terminadas),
        "rechazadas": rechazadas,
        "rechazadas_e4": por_categoria["rechazo"],
        "descartadas_e2": len(descartadas_e2),
        "porcentaje_rechazo": (
            round(rechazadas * 100 / len(terminadas), 2)
            if terminadas
            else 0.0
        ),
        "alertas_ultima_hora": alertas_ultima_hora,
        "por_categoria": por_categoria,
        "por_tamano": por_tamano,
        "frutas_por_hora": [
            {"hora": hora, "cantidad": cantidad}
            for hora, cantidad in sorted(frutas_por_hora.items())
        ],
    }


@app.get("/api/v1/alertas", tags=["Alertas"])
def listar_alertas(
    activas: bool = True, session: Session = Depends(get_db)
):
    consulta = select(Alerta)
    if activas:
        consulta = consulta.where(Alerta.resuelta.is_(False))
    alertas = session.scalars(
        consulta.order_by(Alerta.creado_en.desc(), Alerta.id.desc())
    ).all()
    return {"alertas": [_alerta_a_dict(alerta) for alerta in alertas]}


@app.patch("/api/v1/alertas/{id_alerta}", tags=["Alertas"])
def resolver_alerta(id_alerta: int, session: Session = Depends(get_db)):
    alerta = session.get(Alerta, id_alerta)
    if alerta is None:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    if not alerta.resuelta:
        alerta.resuelta = True
        alerta.dedupe_key = f"{alerta.dedupe_key}:resuelta:{alerta.id}"
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            logger.exception("No se pudo resolver la alerta %s", id_alerta)
            raise
    return _alerta_a_dict(alerta)


@app.get("/api/v1/estaciones/estado", tags=["Estado"])
def obtener_estado_estaciones(session: Session = Depends(get_db)):
    ahora = datetime.now(timezone.utc)
    id_lote = session.scalar(
        select(Lote.id_lote).order_by(Lote.creado_en.desc()).limit(1)
    )
    estado = []
    for estacion in ESTACIONES:
        lectura = session.scalar(
            select(Lectura)
            .where(Lectura.estacion == estacion)
            .order_by(Lectura.ts_recepcion.desc(), Lectura.id.desc())
            .limit(1)
        )
        segundos = (
            round((ahora - lectura.ts_recepcion).total_seconds(), 1)
            if lectura is not None
            else None
        )
        ultima_alerta = None
        if lectura is not None:
            consulta_alerta = select(Alerta).where(Alerta.estacion == estacion)
            if lectura.id_fruta is not None:
                consulta_alerta = consulta_alerta.where(
                    Alerta.id_fruta == lectura.id_fruta
                )
            ultima_alerta = session.scalar(
                consulta_alerta.order_by(Alerta.creado_en.desc(), Alerta.id.desc())
                .limit(1)
            )

        entrada = {
            "estacion": estacion,
            "estado": (
                "ok"
                if segundos is not None and segundos <= SEGUNDOS_SIN_SENAL
                else "sin_senal"
            ),
            "ultima_lectura": (
                lectura.ts_recepcion if lectura is not None else None
            ),
            "id_fruta": lectura.id_fruta if lectura is not None else None,
            "severidad_ultima": (
                ultima_alerta.severidad if ultima_alerta is not None else None
            ),
        }
        if estacion == "E6":
            evento_cinta = session.scalar(
                select(EventoCinta)
                .join(Lectura, EventoCinta.lectura_id == Lectura.id)
                .order_by(Lectura.ts_recepcion.desc(), EventoCinta.id.desc())
                .limit(1)
            )
            entrada["estado_cinta"] = (
                evento_cinta.estado_cinta if evento_cinta is not None else None
            )
            entrada["falla_mecanica_detectada"] = (
                evento_cinta.falla_mecanica if evento_cinta is not None else None
            )
            entrada["lectura_ldr"] = (
                lectura.payload.get("datos", {}).get("lectura_ldr")
                if lectura is not None
                else None
            )
            if evento_cinta is not None and (
                evento_cinta.falla_mecanica
                or evento_cinta.estado_cinta == "falla_mecanica"
            ):
                entrada["estado"] = "falla"
            if evento_cinta is not None:
                entrada["id_fruta"] = evento_cinta.id_fruta_en_cinta
            conexion_arduino = MONITOR_E6.conexion(ahora)
            entrada["arduino"] = {
                "conexion": conexion_arduino,
                "salud": (
                    MONITOR_E6.ultimo_hb.salud
                    if conexion_arduino == "conectado" and MONITOR_E6.ultimo_hb
                    else None
                ),
            }
        estado.append(entrada)
    return {"id_lote": id_lote, "ahora": ahora, "estaciones": estado}


@app.post(
    "/api/v1/diagnostico/e6",
    status_code=status.HTTP_201_CREATED,
    tags=["Diagnóstico"],
)
def recibir_diagnostico_e6(
    diagnostico: DiagnosticoE6, session: Session = Depends(get_db)
):
    """Latido del Arduino de E6 (o estado del USB), enviado por el lector cada 1 s."""
    ahora = datetime.now(timezone.utc)
    try:
        eventos = MONITOR_E6.registrar(session, diagnostico, ahora)
        _registrar_alertas_diagnostico(session, eventos)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.exception("No se pudo guardar el diagnóstico de E6")
        raise
    return {
        "status": "success",
        "conexion": MONITOR_E6.conexion(ahora),
        "eventos": [evento.tipo for evento in eventos],
    }


@app.get("/api/v1/diagnostico/e6", tags=["Diagnóstico"])
def obtener_diagnostico_e6(session: Session = Depends(get_db)):
    """Último latido, conexión, contadores del lector y eventos recientes de E6."""
    return MONITOR_E6.estado(session, datetime.now(timezone.utc))


@app.get("/api/v1/diagnostico/e6/historial", tags=["Diagnóstico"])
def obtener_historial_diagnostico_e6(
    minutos: int = Query(default=10, ge=1, le=1440),
    session: Session = Depends(get_db),
):
    """Serie de LDR, haz y tensión: a 1 s hasta 10 min; a 10 s hasta 24 h."""
    return MONITOR_E6.historial(session, minutos, datetime.now(timezone.utc))


@app.get("/api/v1/sistema", tags=["Sistema"])
def obtener_estado_sistema():
    import psutil

    leer_sensores = getattr(psutil, "sensors_temperatures", None)
    try:
        sensores = leer_sensores() if leer_sensores is not None else {}
    except NotImplementedError:
        sensores = {}
    temperatura = next(
        (
            entrada.current
            for nombre in ("cpu_thermal", "coretemp")
            for entrada in sensores.get(nombre, [])
            if entrada.current is not None
        ),
        None,
    )
    memoria = psutil.virtual_memory()
    disco = psutil.disk_usage(str(DATABASE_PATH.parent))
    return {
        "temperatura_c": temperatura,
        "cpu_porcentaje": psutil.cpu_percent(interval=0.1),
        "ram_porcentaje": memoria.percent,
        "ram_usada_bytes": memoria.used,
        "ram_total_bytes": memoria.total,
        "almacenamiento_porcentaje": disco.percent,
        "almacenamiento_usado_bytes": disco.used,
        "almacenamiento_total_bytes": disco.total,
        "almacenamiento_alerta": (
            disco.percent >= ALMACENAMIENTO_ALERTA_PORCENTAJE
        ),
    }


# Avisos en vivo para el dashboard (SSE). Un commit que cambia datos que muestra
# el dashboard sube la versión y las conexiones abiertas lo notan; el dato se
# sigue leyendo con las consultas GET.
#
# No avisan:
# - los commits sin cambios (el monitor de señales hace uno cada 5 s);
# - los que solo tocan las tablas del diagnóstico de E6. El lector envía un
#   latido por segundo y el panel del Arduino ya consulta su propia ruta: si
#   avisaran, el dashboard completo se recargaría cada segundo sin producción.
#
# Si el diagnóstico crea una alerta (desconexión, reinicio), sí se avisa.
INTERVALO_EVENTOS = 0.2
SEGUNDOS_LATIDO_EVENTOS = 15
TABLAS_SIN_AVISO = frozenset(
    {MuestraDiagnosticoE6.__tablename__, EventoDiagnostico.__tablename__}
)
_CLAVE_CAMBIO = "e5_cambio_visible"
_version_datos = 0


def _tabla_visible(nombre: str | None) -> bool:
    # Una tabla que no se reconoce cuenta como cambio: mejor avisar de más
    return nombre not in TABLAS_SIN_AVISO


@event.listens_for(Session, "after_flush")
def _anotar_cambios_flush(session, _contexto):
    for objeto in (*session.new, *session.dirty, *session.deleted):
        if _tabla_visible(getattr(objeto, "__tablename__", None)):
            session.info[_CLAVE_CAMBIO] = True
            return


@event.listens_for(Session, "do_orm_execute")
def _anotar_cambios_sentencia(estado):
    # INSERT, UPDATE y DELETE escritos como sentencia (ingesta, limpiezas, reinicio)
    if not (estado.is_insert or estado.is_update or estado.is_delete):
        return
    tabla = getattr(estado.statement, "table", None)
    if _tabla_visible(getattr(tabla, "name", None)):
        estado.session.info[_CLAVE_CAMBIO] = True


@event.listens_for(Session, "after_commit")
def _marcar_cambio(session):
    global _version_datos
    if session.info.pop(_CLAVE_CAMBIO, False):
        _version_datos += 1


@event.listens_for(Session, "after_rollback")
def _descartar_cambio(session):
    session.info.pop(_CLAVE_CAMBIO, None)


async def _flujo_eventos():
    version = _version_datos
    yield f"retry: 2000\nevent: cambio\ndata: {version}\n\n"
    espera = 0.0
    while True:
        await asyncio.sleep(INTERVALO_EVENTOS)
        espera += INTERVALO_EVENTOS
        if version != _version_datos:
            version = _version_datos
            espera = 0.0
            yield f"event: cambio\ndata: {version}\n\n"
        elif espera >= SEGUNDOS_LATIDO_EVENTOS:
            espera = 0.0
            yield ": latido\n\n"


@app.get("/api/v1/eventos", tags=["Estado"])
async def escuchar_eventos():
    return StreamingResponse(
        _flujo_eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/api/v1/predicciones", tags=["Predicción"])
def obtener_predicciones(session: Session = Depends(get_db)):
    """Último análisis pedido, último resultado disponible y exactitud en vivo
    del clasificador sobre las mandarinas que no usó para entrenar."""
    ultima = session.scalar(
        select(PrediccionLote)
        .order_by(PrediccionLote.solicitado_en.desc(), PrediccionLote.id.desc())
        .limit(1)
    )
    if ultima is None:
        return {
            "estado": "sin_lotes_finalizados",
            "id_lote": None,
            "frutas_pendientes": 0,
            "mensaje": "Finaliza un lote para que la IA analice sus mandarinas",
            "id_lote_resultado": None,
            "resultado": None,
            "en_vivo": None,
        }
    con_resultado = session.scalar(
        select(PrediccionLote)
        .where(PrediccionLote.estado.in_(("lista", "datos_insuficientes")))
        .order_by(PrediccionLote.generado_en.desc(), PrediccionLote.id.desc())
        .limit(1)
    )

    en_vivo = None
    vigente = _clasificador_vigente(session)
    if vigente is not None:
        evaluadas = aciertos = 0
        for fruta in session.scalars(
            select(Fruta).where(
                Fruta.e4_categoria_final.is_not(None),
                Fruta.id_lote.not_in(vigente[2]),
            )
        ):
            prediccion = _prediccion_ia(fruta, vigente)
            if prediccion is not None:
                evaluadas += 1
                aciertos += bool(prediccion["acierto"])
        en_vivo = {
            "id_lote_modelo": vigente[1],
            "evaluadas": evaluadas,
            "aciertos": aciertos,
            "exactitud": round(aciertos / evaluadas, 3) if evaluadas else None,
        }

    return {
        "estado": ultima.estado,
        "id_lote": ultima.id_lote,
        "frutas_pendientes": ultima.frutas_pendientes,
        "mensaje": ultima.mensaje,
        "id_lote_resultado": con_resultado.id_lote if con_resultado else None,
        "resultado": publicar(con_resultado.resultado) if con_resultado else None,
        "en_vivo": en_vivo,
    }


app.mount(
    "/",
    StaticFiles(
        directory=Path(__file__).resolve().parent.parent / "frontend",
        html=True,
    ),
    name="frontend",
)
