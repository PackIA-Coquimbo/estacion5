import json
from typing import Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class PayloadModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IngestaBase(PayloadModel):
    id_lote: str = Field(..., min_length=1, max_length=50)
    timestamp: AwareDatetime


class E1Data(PayloadModel):
    validez_imagen: bool
    estado_captura: Literal["aceptada", "repetir", "revision"]
    posicion_correcta: bool


class E1Payload(IngestaBase):
    id_fruta: str = Field(..., min_length=1, max_length=100)
    estacion: Literal["E1"]
    datos: E1Data


class E2Data(PayloadModel):
    calidad_visual: Literal[
        "alta", "media", "baja", "defectos_visibles", "revision"
    ]
    confianza_visual: float = Field(..., ge=0.0, le=1.0)
    defectos_detectados: list[str] = Field(default_factory=list)
    # E2 ordenó sacarla de la cinta con el servo: no llegará a E3 ni a E4
    descartada: bool = Field(default=False, strict=True)


class E2Payload(IngestaBase):
    id_fruta: str = Field(..., min_length=1, max_length=100)
    estacion: Literal["E2"]
    datos: E2Data


class E3Data(PayloadModel):
    diametro_mm: float = Field(..., gt=0)
    tamano: Literal["pequeno", "mediano", "grande"]


class E3Payload(IngestaBase):
    id_fruta: str = Field(..., min_length=1, max_length=100)
    estacion: Literal["E3"]
    datos: E3Data


class E4Data(PayloadModel):
    categoria_final: Literal[
        "exportacion", "mercado_nacional", "proceso", "rechazo", "revision_manual"
    ]
    probabilidad: float = Field(..., ge=0.0, le=1.0)
    requiere_revision_manual: bool


class E4Payload(IngestaBase):
    id_fruta: str = Field(..., min_length=1, max_length=100)
    estacion: Literal["E4"]
    datos: E4Data


class E6Data(PayloadModel):
    estado_cinta: Literal["normal", "detenida", "falla_mecanica"]
    falla_mecanica_detectada: bool
    id_fruta_en_cinta: str | None = Field(default=None, max_length=100)
    lectura_ldr: int | None = Field(default=None, ge=0, le=1023, strict=True)


class E6Payload(IngestaBase):
    estacion: Literal["E6"]
    datos: E6Data


class ReinicioRequest(PayloadModel):
    confirmacion: str = Field(..., min_length=1, max_length=50)


class HeartbeatE6(PayloadModel):
    """Latido HB v1 del Arduino de E6 (repo estacion6, commit d5c8142).

    El Arduino lo escribe por USB cada 1 s; tools/lector_e6.py lo convierte a
    este formato. Los rangos son los que puede producir el Arduino UNO.
    """

    version: Literal[1]
    seq: int = Field(..., ge=1, strict=True)
    uptime_s: int = Field(..., ge=0, strict=True)
    estado: Literal["ESPERANDO_LUZ", "AVANZANDO", "PARADA", "REANUDANDO", "ALARMA"]
    motor: bool
    pwm: int = Field(..., ge=0, le=255, strict=True)
    buzzer: bool
    ldr: int = Field(..., ge=0, le=1023, strict=True)
    ambiente: int = Field(..., ge=0, le=1023, strict=True)
    margen: int = Field(..., ge=0, le=1023, strict=True)
    haz: bool
    frutas: int = Field(..., ge=0, strict=True)
    alarmas: int = Field(..., ge=0, strict=True)
    t_estado_s: int = Field(..., ge=0, strict=True)
    vcc_mv: int = Field(..., ge=0, le=10000, strict=True)
    ram_libre: int = Field(..., ge=0, le=4096, strict=True)
    salud: Literal["OK", "ALERTA", "FALLA"]


class DiagnosticoE6(PayloadModel):
    """Lo que el lector de E6 envía a E5 cada segundo (canal de diagnóstico).

    `enlace` es el estado del USB visto por el lector: "ok" trae el último
    latido en `hb`; los demás valores llegan con `hb` en null.
    """

    estacion: Literal["E6"]
    enlace: Literal["ok", "sin_heartbeat", "puerto_no_encontrado", "puerto_ocupado"]
    latidos_perdidos: int = Field(default=0, ge=0, strict=True)
    reinicios: int = Field(default=0, ge=0, strict=True)
    hb: HeartbeatE6 | None = None

    @model_validator(mode="after")
    def _hb_segun_enlace(self) -> "DiagnosticoE6":
        if self.enlace == "ok" and self.hb is None:
            raise ValueError("Con enlace 'ok' se debe enviar el latido en 'hb'")
        if self.enlace != "ok" and self.hb is not None:
            raise ValueError("Sin enlace no se envía 'hb'")
        return self


MAX_DETALLE_ERROR_BYTES = 4096


class ErrorE1(PayloadModel):
    """Error de E1 que no llega como lectura de una mandarina
    (docs/formato_datos/E1-error.json).

    Lo envía E1 a POST /api/v1/ingest/e1/error: una cámara que no abre, una
    captura incompleta o con error, o una entrega que falló. `id_lote` e
    `id_fruta` son opcionales porque un error de cámara no es de una mandarina.
    """

    id_lote: str | None = Field(default=None, min_length=1, max_length=50)
    id_fruta: str | None = Field(default=None, min_length=1, max_length=100)
    estacion: Literal["E1"]
    timestamp: AwareDatetime
    tipo: Literal[
        "camara_no_disponible",
        "captura_incompleta",
        "captura_error",
        "entrega_fallida",
        "otro",
    ]
    severidad: Literal["info", "alerta", "falla"] = "alerta"
    mensaje: str = Field(..., min_length=1, max_length=300)
    detalle: dict[str, Any] | None = None

    @field_validator("detalle")
    @classmethod
    def _detalle_acotado(cls, valor: dict[str, Any] | None) -> dict[str, Any] | None:
        if valor is not None:
            tamano = len(json.dumps(valor, ensure_ascii=False).encode("utf-8"))
            if tamano > MAX_DETALLE_ERROR_BYTES:
                raise ValueError(
                    f"detalle no puede superar {MAX_DETALLE_ERROR_BYTES} bytes en JSON"
                )
        return valor
