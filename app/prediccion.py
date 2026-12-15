"""IA predictiva de E5: se ejecuta cuando termina un lote.

Cuando un lote se finaliza y todas sus mandarinas salieron de la línea (E4 ya
informó su categoría), E5 analiza los lotes terminados y produce:

1. Pronóstico del próximo lote: suavizado exponencial simple sobre los
   indicadores de cada lote (rechazo, mezcla de tamaños y categorías, ritmo,
   defectos). Los lotes recientes pesan más. El rango sale del error que tuvo
   el mismo método al pronosticar los lotes anteriores (validación
   cronológica).
2. Clasificador por mandarina: Naive Bayes categórico que estima la categoría
   final (E4) con lo que informan E2 y E3. Se entrena con las mandarinas
   terminadas y se aplica a las de lotes posteriores, antes de que llegue E4.

Python puro, sin dependencias: la Raspberry Pi de la línea no tiene internet
para instalar paquetes. Nada de este módulo toca la base: recibe datos y
devuelve diccionarios serializables a JSON. Plan en
docs/plan/plan-ia-predictiva.md.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from math import exp, log

CATEGORIAS = ("exportacion", "mercado_nacional", "proceso", "rechazo", "revision_manual")
TAMANOS = ("pequeno", "mediano", "grande")
RASGOS = ("calidad_visual", "confianza", "defectos", "tamano")
CONFIANZA_BAJA = 0.70  # igual que CONFIANZA_MINIMA de las reglas de alertas
CONFIANZA_ALTA = 0.85
SUAVIZADO_LAPLACE = 1.0
DEFECTOS_PROBABLES = 3


@dataclass(frozen=True)
class FrutaTerminada:
    """Mandarina que salió de la línea con categoría de E4."""

    id_lote: str
    calidad_visual: str | None
    confianza_visual: float | None
    defectos: tuple[str, ...] | None  # None si E2 no informó
    tamano: str | None
    categoria_final: str
    ingreso: datetime
    salida: datetime


@dataclass(frozen=True)
class LoteTerminado:
    id_lote: str
    frutas: tuple[FrutaTerminada, ...]
    incompletas: int = 0  # mandarinas que no llegaron a E4


# ---------- resumen de un lote ----------


def _porcentaje(parte: int, total: int) -> float:
    return round(parte * 100 / total, 2) if total else 0.0


def resumir_lote(lote: LoteTerminado) -> dict | None:
    """Indicadores de un lote terminado; None si no tiene mandarinas clasificadas."""
    frutas = lote.frutas
    total = len(frutas)
    if not total:
        return None

    categorias = Counter(f.categoria_final for f in frutas)
    con_tamano = [f.tamano for f in frutas if f.tamano is not None]
    tamanos = Counter(con_tamano)
    defectos: Counter[str] = Counter()
    for fruta in frutas:
        defectos.update(set(fruta.defectos or ()))

    inicio = min(f.ingreso for f in frutas)
    fin = max(f.salida for f in frutas)
    minutos = (fin - inicio).total_seconds() / 60
    en_linea = [max(0.0, (f.salida - f.ingreso).total_seconds()) for f in frutas]

    return {
        "id_lote": lote.id_lote,
        "frutas": total,
        "incompletas": lote.incompletas,
        "porcentaje_rechazo": _porcentaje(categorias["rechazo"], total),
        "categorias": {c: _porcentaje(categorias[c], total) for c in CATEGORIAS},
        "tamanos": (
            {t: _porcentaje(tamanos[t], len(con_tamano)) for t in TAMANOS}
            if con_tamano
            else None
        ),
        "frutas_por_minuto": round(total / minutos, 3) if minutos > 0 else None,
        "segundos_en_linea": round(sum(en_linea) / total, 1),
        "defectos": {d: _porcentaje(n, total) for d, n in sorted(defectos.items())},
    }


# ---------- pronóstico del próximo lote ----------


def suavizar(valores: list[float], alfa: float) -> tuple[float, list[float]]:
    """Suavizado exponencial simple.

    Devuelve el pronóstico para el siguiente valor y los errores (real −
    pronóstico) que tuvo el método al pronosticar cada valor con los anteriores.
    """
    nivel = valores[0]
    errores = []
    for valor in valores[1:]:
        errores.append(valor - nivel)
        nivel = alfa * valor + (1 - alfa) * nivel
    return nivel, errores


def _indicador(
    valores: list[float | None],
    alfa: float,
    *,
    maximo: float | None = None,
    decimales: int = 1,
) -> dict | None:
    serie = [v for v in valores if v is not None]
    if not serie:
        return None
    valor, errores = suavizar(serie, alfa)
    error_medio = sum(abs(e) for e in errores) / len(errores) if errores else None
    margen = error_medio or 0.0

    def acotar(x: float) -> float:
        x = max(0.0, x)
        return round(min(maximo, x) if maximo is not None else x, decimales)

    return {
        "valor": acotar(valor),
        "min": acotar(valor - margen),
        "max": acotar(valor + margen),
        "error_medio": round(error_medio, decimales) if error_medio is not None else None,
    }


def _mezcla(series: dict[str, list[float | None]], alfa: float) -> dict[str, float] | None:
    """Pronostica cada parte de una mezcla y la reescala para que sume 100."""
    pronosticos = {}
    for nombre, valores in series.items():
        serie = [v for v in valores if v is not None]
        if serie:
            pronosticos[nombre] = max(0.0, suavizar(serie, alfa)[0])
    total = sum(pronosticos.values())
    if not total:
        return None
    return {nombre: round(v * 100 / total, 1) for nombre, v in pronosticos.items()}


def pronosticar_proximo_lote(
    resumenes: list[dict],
    *,
    alfa: float,
    min_lotes: int,
    min_frutas_lote: int,
) -> dict:
    """Pronóstico del próximo lote con los resúmenes ordenados del más antiguo al más reciente."""
    usados = [r for r in resumenes if r["frutas"] >= min_frutas_lote]
    if len(usados) < min_lotes:
        return {
            "disponible": False,
            "motivo": (
                f"Se necesitan al menos {min_lotes} lotes terminados con "
                f"{min_frutas_lote} o más mandarinas clasificadas; hay {len(usados)}."
            ),
            "lotes_usados": len(usados),
        }

    ritmo = _indicador([r["frutas_por_minuto"] for r in usados], alfa, decimales=2)
    minutos_por_100 = None
    if ritmo is not None and ritmo["valor"] > 0:
        # Más ritmo, menos tiempo: el rango se invierte
        minutos_por_100 = {
            "valor": round(100 / ritmo["valor"], 1),
            "min": round(100 / ritmo["max"], 1) if ritmo["max"] > 0 else None,
            "max": round(100 / ritmo["min"], 1) if ritmo["min"] > 0 else None,
        }

    nombres_defectos = sorted({d for r in usados for d in r["defectos"]})
    defectos = _mezcla_sin_escalar(
        {d: [r["defectos"].get(d, 0.0) for r in usados] for d in nombres_defectos}, alfa
    )
    return {
        "disponible": True,
        "algoritmo": "suavizado_exponencial_simple",
        "alfa": alfa,
        "lotes_usados": len(usados),
        "frutas_usadas": sum(r["frutas"] for r in usados),
        "lotes": [r["id_lote"] for r in usados],
        "porcentaje_rechazo": _indicador(
            [r["porcentaje_rechazo"] for r in usados], alfa, maximo=100
        ),
        "frutas_por_minuto": ritmo,
        "minutos_por_100_frutas": minutos_por_100,
        "segundos_en_linea": _indicador([r["segundos_en_linea"] for r in usados], alfa),
        "mezcla_tamanos": _mezcla(
            {t: [r["tamanos"][t] if r["tamanos"] else None for r in usados] for t in TAMANOS},
            alfa,
        ),
        "mezcla_categorias": _mezcla(
            {c: [r["categorias"][c] for r in usados] for c in CATEGORIAS}, alfa
        ),
        "defectos_probables": [
            {"defecto": d, "porcentaje": p}
            for d, p in sorted(defectos.items(), key=lambda item: (-item[1], item[0]))
            if p > 0
        ][:DEFECTOS_PROBABLES],
    }


def _mezcla_sin_escalar(series: dict[str, list[float]], alfa: float) -> dict[str, float]:
    # Los defectos no suman 100: una mandarina puede tener varios
    return {d: round(max(0.0, suavizar(v, alfa)[0]), 1) for d, v in series.items()}


# ---------- clasificador por mandarina ----------


def rasgos_de(
    calidad_visual: str | None,
    confianza_visual: float | None,
    defectos: list[str] | tuple[str, ...] | None,
    tamano: str | None,
) -> dict[str, str | None]:
    """Rasgos del clasificador a partir de lo que informan E2 y E3."""
    if confianza_visual is None:
        confianza = None
    elif confianza_visual < CONFIANZA_BAJA:
        confianza = "baja"
    elif confianza_visual < CONFIANZA_ALTA:
        confianza = "media"
    else:
        confianza = "alta"
    return {
        "calidad_visual": calidad_visual,
        "confianza": confianza,
        # Sin E2 no se sabe si tiene defectos
        "defectos": None if calidad_visual is None else ("con" if defectos else "sin"),
        "tamano": tamano,
    }


def _rasgos_fruta(fruta: FrutaTerminada) -> dict[str, str | None]:
    return rasgos_de(fruta.calidad_visual, fruta.confianza_visual, fruta.defectos, fruta.tamano)


def entrenar_clasificador(frutas: list[FrutaTerminada]) -> dict:
    """Naive Bayes categórico: cuenta cada valor de rasgo por categoría de E4."""
    clases = Counter(f.categoria_final for f in frutas)
    conteos: dict[str, dict[str, Counter]] = {r: {} for r in RASGOS}
    valores: dict[str, set[str]] = {r: set() for r in RASGOS}
    for fruta in frutas:
        for rasgo, valor in _rasgos_fruta(fruta).items():
            if valor is None:
                continue
            conteos[rasgo].setdefault(fruta.categoria_final, Counter())[valor] += 1
            valores[rasgo].add(valor)
    return {
        "algoritmo": "naive_bayes_categorico",
        "suavizado": SUAVIZADO_LAPLACE,
        "frutas": len(frutas),
        "clases": dict(sorted(clases.items())),
        "valores": {r: sorted(v) for r, v in valores.items()},
        "conteos": {
            r: {c: dict(sorted(cnt.items())) for c, cnt in sorted(por_clase.items())}
            for r, por_clase in conteos.items()
        },
    }


def predecir_categoria(modelo: dict, rasgos: dict[str, str | None]) -> dict | None:
    """Categoría más probable y su probabilidad; None si no hay rasgos que usar."""
    observados = {r: v for r, v in rasgos.items() if v is not None and r in modelo["valores"]}
    clases = modelo["clases"]
    if not observados or not clases:
        return None
    a = modelo["suavizado"]
    total = sum(clases.values())
    puntajes = {}
    for clase, n_clase in clases.items():
        puntaje = log((n_clase + a) / (total + a * len(clases)))
        for rasgo, valor in observados.items():
            conteo = modelo["conteos"].get(rasgo, {}).get(clase, {}).get(valor, 0)
            # +1 valor posible: deja lugar a un valor que no apareció al entrenar
            posibles = len(modelo["valores"][rasgo]) + 1
            puntaje += log((conteo + a) / (n_clase + a * posibles))
        puntajes[clase] = puntaje
    maximo = max(puntajes.values())
    pesos = {c: exp(p - maximo) for c, p in puntajes.items()}
    suma = sum(pesos.values())
    # Empates: gana la categoría que va antes en CATEGORIAS
    orden = {c: i for i, c in enumerate(CATEGORIAS)}
    mejor = max(pesos, key=lambda c: (pesos[c], -orden.get(c, len(orden))))
    return {"categoria": mejor, "probabilidad": round(pesos[mejor] / suma, 3)}


def evaluar_clasificador(modelo: dict, frutas: list[FrutaTerminada]) -> dict:
    """Exactitud del modelo y de la clase mayoritaria sobre mandarinas que no vio."""
    mayoritaria = max(modelo["clases"], key=modelo["clases"].get) if modelo["clases"] else None
    evaluadas = aciertos = aciertos_mayoritaria = 0
    for fruta in frutas:
        prediccion = predecir_categoria(modelo, _rasgos_fruta(fruta))
        if prediccion is None:
            continue
        evaluadas += 1
        aciertos += prediccion["categoria"] == fruta.categoria_final
        aciertos_mayoritaria += mayoritaria == fruta.categoria_final
    return {
        "evaluadas": evaluadas,
        "aciertos": aciertos,
        "exactitud": round(aciertos / evaluadas, 3) if evaluadas else None,
        "clase_mayoritaria": mayoritaria,
        "exactitud_clase_mayoritaria": (
            round(aciertos_mayoritaria / evaluadas, 3) if evaluadas else None
        ),
    }


def construir_clasificador(
    lotes: list[LoteTerminado], id_lote_validacion: str, *, min_frutas: int
) -> dict:
    """Entrena con todos los lotes y valida con el lote recién analizado,
    usando un modelo entrenado solo con los lotes anteriores a él."""
    todas = [f for lote in lotes for f in lote.frutas]
    if len(todas) < min_frutas:
        return {
            "disponible": False,
            "motivo": (
                f"Se necesitan al menos {min_frutas} mandarinas terminadas para "
                f"entrenar el clasificador; hay {len(todas)}."
            ),
            "frutas_entrenamiento": len(todas),
        }

    anteriores: list[FrutaTerminada] = []
    validacion_frutas: list[FrutaTerminada] = []
    for lote in lotes:
        if lote.id_lote == id_lote_validacion:
            validacion_frutas = list(lote.frutas)
            break
        anteriores.extend(lote.frutas)

    validacion = None
    if anteriores and validacion_frutas:
        validacion = {
            "id_lote": id_lote_validacion,
            "frutas_entrenamiento": len(anteriores),
            **evaluar_clasificador(entrenar_clasificador(anteriores), validacion_frutas),
        }

    return {
        "disponible": True,
        "algoritmo": "naive_bayes_categorico",
        "rasgos": list(RASGOS),
        "frutas_entrenamiento": len(todas),
        "lotes_entrenamiento": [lote.id_lote for lote in lotes if lote.frutas],
        "validacion": validacion,
        "modelo": entrenar_clasificador(todas),
    }


# ---------- análisis completo ----------


def analizar(
    lotes: list[LoteTerminado],
    id_lote: str,
    *,
    generado_en: datetime,
    alfa: float,
    min_lotes: int,
    min_frutas_lote: int,
    min_frutas_clasificador: int,
) -> dict:
    """Análisis al terminar `id_lote`, con los lotes terminados en orden cronológico."""
    if generado_en.tzinfo is None:
        raise ValueError("generado_en debe incluir zona horaria")
    resumenes = [r for r in (resumir_lote(lote) for lote in lotes) if r is not None]
    lote_actual = next((lote for lote in lotes if lote.id_lote == id_lote), None)
    resumen_actual = resumir_lote(lote_actual) if lote_actual is not None else None
    if resumen_actual is None and lote_actual is not None:
        resumen_actual = {"id_lote": id_lote, "frutas": 0, "incompletas": lote_actual.incompletas}
    return {
        "version": 2,
        "id_lote": id_lote,
        "generado_en": generado_en.isoformat(),
        "lote_analizado": resumen_actual,
        "pronostico_proximo_lote": pronosticar_proximo_lote(
            resumenes, alfa=alfa, min_lotes=min_lotes, min_frutas_lote=min_frutas_lote
        ),
        "clasificador": construir_clasificador(
            lotes, id_lote, min_frutas=min_frutas_clasificador
        ),
    }


def hay_resultado(resultado: dict) -> bool:
    """True si el análisis entregó al menos el pronóstico o el clasificador."""
    return bool(
        resultado["pronostico_proximo_lote"].get("disponible")
        or resultado["clasificador"].get("disponible")
    )


def publicar(resultado: dict | None) -> dict | None:
    """Resultado para la API, sin los conteos internos del clasificador."""
    if resultado is None:
        return None
    clasificador = {k: v for k, v in resultado["clasificador"].items() if k != "modelo"}
    return {**resultado, "clasificador": clasificador}
