from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, _dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, _dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Lote(Base):
    __tablename__ = "lote"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('activo', 'finalizado', 'pausado')",
            name="ck_lote_estado",
        ),
    )

    id_lote: Mapped[str] = mapped_column(String(50), primary_key=True)
    creado_en: Mapped[datetime] = mapped_column(
        "fecha_creacion",
        UTCDateTime(),
        default=ahora_utc,
        server_default=func.current_timestamp(),
    )
    estado: Mapped[str] = mapped_column(String(20), default="activo", nullable=False)


class Fruta(Base):
    __tablename__ = "fruta"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('en_proceso', 'ok', 'anomalia', 'rechazo')",
            name="ck_fruta_estado",
        ),
        Index("ix_fruta_lote_ingreso", "id_lote", "ingreso"),
        Index("ix_fruta_salida_categoria", "salida", "e4_categoria_final"),
    )

    id_fruta: Mapped[str] = mapped_column(String(100), primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("lote.id_lote", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    e1_validez_imagen: Mapped[bool | None] = mapped_column(Boolean)
    e1_estado_captura: Mapped[str | None] = mapped_column(String(30))
    e1_posicion_correcta: Mapped[bool | None] = mapped_column(Boolean)
    e2_calidad_visual: Mapped[str | None] = mapped_column(String(40))
    e2_confianza_visual: Mapped[float | None] = mapped_column(Float)
    e2_defectos: Mapped[list[str] | None] = mapped_column(JSON)
    # E2 la sacó de la cinta (servo): cierra la mandarina como rechazo
    e2_descartada: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    e3_diametro_mm: Mapped[float | None] = mapped_column(Float)
    e3_tamano: Mapped[str | None] = mapped_column(String(20))
    e4_categoria_final: Mapped[str | None] = mapped_column(String(40))
    e4_probabilidad: Mapped[float | None] = mapped_column(Float)
    e4_revision_manual: Mapped[bool | None] = mapped_column(Boolean)
    estado: Mapped[str] = mapped_column(
        String(30), default="en_proceso", nullable=False
    )
    ingreso: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, server_default=func.current_timestamp()
    )
    salida: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ImagenE1(Base):
    __tablename__ = "imagen_e1"
    __table_args__ = (
        UniqueConstraint("id_fruta", "sha256", name="uq_imagen_e1_fruta_sha256"),
        Index("ix_imagen_e1_recibida", "recibida_en"),
    )

    id_imagen: Mapped[str] = mapped_column(String(32), primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50), ForeignKey("lote.id_lote", ondelete="CASCADE"), nullable=False
    )
    id_fruta: Mapped[str] = mapped_column(
        String(100), ForeignKey("fruta.id_fruta", ondelete="CASCADE"), nullable=False
    )
    nombre_archivo: Mapped[str] = mapped_column(String(40), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(30), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    recibida_en: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=ahora_utc,
        server_default=func.current_timestamp(),
        nullable=False,
    )


class Lectura(Base):
    __tablename__ = "lectura"
    __table_args__ = (
        UniqueConstraint("payload_hash", name="uq_lectura_payload_hash"),
        Index("ix_lectura_estacion_ts", "estacion", "ts_recepcion"),
        Index("ix_lectura_lote_fruta", "id_lote", "id_fruta"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50), ForeignKey("lote.id_lote", ondelete="CASCADE"), nullable=False
    )
    id_fruta: Mapped[str | None] = mapped_column(String(100), index=True)
    estacion: Mapped[str] = mapped_column(String(2), nullable=False)
    ts_estacion: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ts_recepcion: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=ahora_utc,
        server_default=func.current_timestamp(),
        nullable=False,
    )
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class Alerta(Base):
    __tablename__ = "alerta"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_alerta_dedupe_key"),
        Index("ix_alerta_activa", "resuelta", "creado_en"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50), ForeignKey("lote.id_lote", ondelete="CASCADE"), nullable=False
    )
    id_fruta: Mapped[str | None] = mapped_column(String(100))
    estacion: Mapped[str] = mapped_column(String(2), nullable=False)
    severidad: Mapped[str] = mapped_column(String(20), nullable=False)
    mensaje: Mapped[str] = mapped_column(String(300), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, server_default=func.current_timestamp()
    )
    resuelta: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)


class EventoCinta(Base):
    __tablename__ = "evento_cinta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50), ForeignKey("lote.id_lote", ondelete="CASCADE"), nullable=False
    )
    lectura_id: Mapped[int] = mapped_column(
        ForeignKey("lectura.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    estado_cinta: Mapped[str] = mapped_column(String(30), nullable=False)
    falla_mecanica: Mapped[bool] = mapped_column(Boolean, nullable=False)
    id_fruta_en_cinta: Mapped[str | None] = mapped_column(String(100))
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class PrediccionLote(Base):
    """Análisis de IA de un lote finalizado (app/prediccion.py).

    Se crea en `esperando_frutas` al finalizar el lote y pasa a `analizando`
    cuando ya no quedan mandarinas en proceso. El lote sigue en `finalizado`:
    esta fila es la que indica que su cierre está en curso."""

    __tablename__ = "prediccion_lote"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('esperando_frutas', 'analizando', 'lista', "
            "'datos_insuficientes', 'error')",
            name="ck_prediccion_lote_estado",
        ),
        Index("ix_prediccion_lote_estado", "estado"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_lote: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("lote.id_lote", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    estado: Mapped[str] = mapped_column(
        String(30), default="esperando_frutas", nullable=False
    )
    frutas_pendientes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    solicitado_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, nullable=False
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, nullable=False
    )
    generado_en: Mapped[datetime | None] = mapped_column(UTCDateTime())
    mensaje: Mapped[str | None] = mapped_column(String(300))
    resultado: Mapped[dict | None] = mapped_column(JSON)



class ErrorEstacion(Base):
    """Errores que una estación informa fuera de las lecturas por mandarina
    (por ahora E1: POST /api/v1/ingest/e1/error).

    Se guardan siempre, aunque no haya lote activo; con lote, además se crea
    una alerta. `id_lote` es el lote al que se asoció, o null."""

    __tablename__ = "error_estacion"
    __table_args__ = (
        UniqueConstraint("payload_hash", name="uq_error_estacion_payload_hash"),
        Index("ix_error_estacion_recibido", "estacion", "recibido_en"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    estacion: Mapped[str] = mapped_column(String(2), nullable=False)
    id_lote: Mapped[str | None] = mapped_column(String(50))
    id_fruta: Mapped[str | None] = mapped_column(String(100))
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    severidad: Mapped[str] = mapped_column(String(10), nullable=False)
    mensaje: Mapped[str] = mapped_column(String(300), nullable=False)
    detalle: Mapped[dict | None] = mapped_column(JSON)
    ts_estacion: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    recibido_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, nullable=False
    )
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class MuestraDiagnosticoE6(Base):
    """Historial reducido del latido de E6: una fila cada 10 s o al cambiar
    enlace, estado o salud. Se conserva 24 h y no se borra al reiniciar la
    producción (no depende de lotes)."""

    __tablename__ = "muestra_diagnostico_e6"
    __table_args__ = (Index("ix_muestra_diagnostico_e6_recibido", "recibido_en"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recibido_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, nullable=False
    )
    enlace: Mapped[str] = mapped_column(String(30), nullable=False)
    seq: Mapped[int | None] = mapped_column(Integer)
    uptime_s: Mapped[int | None] = mapped_column(Integer)
    estado: Mapped[str | None] = mapped_column(String(20))
    motor: Mapped[bool | None] = mapped_column(Boolean)
    pwm: Mapped[int | None] = mapped_column(Integer)
    buzzer: Mapped[bool | None] = mapped_column(Boolean)
    ldr: Mapped[int | None] = mapped_column(Integer)
    ambiente: Mapped[int | None] = mapped_column(Integer)
    margen: Mapped[int | None] = mapped_column(Integer)
    haz: Mapped[bool | None] = mapped_column(Boolean)
    frutas: Mapped[int | None] = mapped_column(Integer)
    alarmas: Mapped[int | None] = mapped_column(Integer)
    t_estado_s: Mapped[int | None] = mapped_column(Integer)
    vcc_mv: Mapped[int | None] = mapped_column(Integer)
    ram_libre: Mapped[int | None] = mapped_column(Integer)
    salud: Mapped[str | None] = mapped_column(String(10))


class EventoDiagnostico(Base):
    """Eventos de salud de un equipo de estación: reinicio, desconexión,
    reconexión, cambio de salud y lector sin datos."""

    __tablename__ = "evento_diagnostico"
    __table_args__ = (Index("ix_evento_diagnostico_creado", "creado_en"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    estacion: Mapped[str] = mapped_column(String(2), nullable=False)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    nivel: Mapped[str] = mapped_column(String(10), nullable=False)
    mensaje: Mapped[str] = mapped_column(String(300), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=ahora_utc, nullable=False
    )
