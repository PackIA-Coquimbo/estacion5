"""IA predictiva por lote: app/prediccion.py y su ciclo en la API.

Plan en docs/plan/plan-ia-predictiva.md.
"""

from datetime import datetime, timedelta, timezone

import pytest

import app.main as main
from app.prediccion import (
    FrutaTerminada,
    LoteTerminado,
    analizar,
    construir_clasificador,
    entrenar_clasificador,
    predecir_categoria,
    pronosticar_proximo_lote,
    rasgos_de,
    resumir_lote,
    suavizar,
)

INICIO = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
CATEGORIA_POR_CALIDAD = {"alta": "exportacion", "defectos_visibles": "rechazo"}


def fruta(
    id_lote="L1",
    calidad="alta",
    categoria=None,
    tamano="mediano",
    defectos=(),
    confianza=0.9,
    minuto=0,
):
    ingreso = INICIO + timedelta(minutes=minuto)
    return FrutaTerminada(
        id_lote=id_lote,
        calidad_visual=calidad,
        confianza_visual=confianza,
        defectos=tuple(defectos),
        tamano=tamano,
        categoria_final=categoria or CATEGORIA_POR_CALIDAD[calidad],
        ingreso=ingreso,
        salida=ingreso + timedelta(seconds=30),
    )


def lote(id_lote, rechazadas, total=10, inicio=0):
    frutas = [
        fruta(
            id_lote,
            "defectos_visibles" if i < rechazadas else "alta",
            defectos=("mancha_grave",) if i < rechazadas else (),
            tamano="grande" if i % 2 else "mediano",
            minuto=inicio + i,
        )
        for i in range(total)
    ]
    return LoteTerminado(id_lote, tuple(frutas))


# ---------- módulo de IA ----------


def test_resumen_de_un_lote():
    resumen = resumir_lote(lote("L1", rechazadas=2, total=10))
    assert resumen["frutas"] == 10
    assert resumen["porcentaje_rechazo"] == 20.0
    assert resumen["tamanos"] == {"pequeno": 0.0, "mediano": 50.0, "grande": 50.0}
    assert resumen["defectos"] == {"mancha_grave": 20.0}
    # 10 mandarinas entre 10:00:00 y 10:09:30
    assert resumen["frutas_por_minuto"] == round(10 / 9.5, 3)
    assert resumen["segundos_en_linea"] == 30.0
    assert resumir_lote(LoteTerminado("vacio", ())) is None


def test_suavizado_exponencial_y_sus_errores():
    valor, errores = suavizar([10.0, 20.0, 20.0], alfa=0.5)
    assert valor == 17.5
    assert errores == [10.0, 5.0]


def test_pronostico_requiere_lotes_suficientes():
    resumenes = [resumir_lote(lote("L1", 1))]
    pronostico = pronosticar_proximo_lote(
        resumenes, alfa=0.5, min_lotes=2, min_frutas_lote=5
    )
    assert pronostico["disponible"] is False
    assert "al menos 2 lotes" in pronostico["motivo"]


def test_pronostico_del_proximo_lote_con_rango():
    resumenes = [resumir_lote(lote(f"L{i}", r, inicio=i * 20)) for i, r in enumerate([1, 3, 2])]
    pronostico = pronosticar_proximo_lote(
        resumenes, alfa=0.5, min_lotes=2, min_frutas_lote=5
    )
    assert pronostico["disponible"] is True
    assert pronostico["lotes_usados"] == 3
    # Rechazo 10, 30, 20 %: nivel 10 → 20 → 20; errores 20 y 0
    assert pronostico["porcentaje_rechazo"] == {
        "valor": 20.0, "min": 10.0, "max": 30.0, "error_medio": 10.0
    }
    assert sum(pronostico["mezcla_tamanos"].values()) == pytest.approx(100, abs=0.2)
    assert pronostico["defectos_probables"][0]["defecto"] == "mancha_grave"
    assert pronostico["minutos_por_100_frutas"]["valor"] > 0


def test_lotes_chicos_no_entran_al_pronostico():
    resumenes = [resumir_lote(lote("L1", 1, total=3)), resumir_lote(lote("L2", 1))]
    pronostico = pronosticar_proximo_lote(
        resumenes, alfa=0.5, min_lotes=2, min_frutas_lote=5
    )
    assert pronostico["disponible"] is False
    assert pronostico["lotes_usados"] == 1


def test_clasificador_aprende_la_relacion_e2_e4():
    frutas = [fruta(calidad="alta")] * 8 + [fruta(calidad="defectos_visibles")] * 4
    modelo = entrenar_clasificador(frutas)
    alta = predecir_categoria(modelo, rasgos_de("alta", 0.95, [], "mediano"))
    assert alta["categoria"] == "exportacion"
    assert alta["probabilidad"] > 0.9
    mala = predecir_categoria(modelo, rasgos_de("defectos_visibles", 0.9, ["golpe"], None))
    assert mala["categoria"] == "rechazo"
    # Sin E2 ni E3 no hay con qué predecir
    assert predecir_categoria(modelo, rasgos_de(None, None, None, None)) is None


def test_rasgos_por_banda_de_confianza():
    assert rasgos_de("media", 0.5, [], "grande")["confianza"] == "baja"
    assert rasgos_de("media", 0.7, [], "grande")["confianza"] == "media"
    assert rasgos_de("media", 0.85, ["golpe"], "grande")["defectos"] == "con"
    assert rasgos_de(None, None, None, "grande")["defectos"] is None


def test_clasificador_valida_con_el_ultimo_lote_sin_verlo():
    lotes = [lote("L1", 3, total=20), lote("L2", 5, total=20)]
    clasificador = construir_clasificador(lotes, "L2", min_frutas=30)
    assert clasificador["disponible"] is True
    assert clasificador["frutas_entrenamiento"] == 40
    validacion = clasificador["validacion"]
    assert validacion["id_lote"] == "L2"
    assert validacion["frutas_entrenamiento"] == 20  # solo L1
    assert validacion["exactitud"] == 1.0
    assert validacion["exactitud_clase_mayoritaria"] == 0.75  # todo "exportacion"

    pocas = construir_clasificador([lote("L1", 1)], "L1", min_frutas=30)
    assert pocas["disponible"] is False
    assert "30 mandarinas" in pocas["motivo"]


def test_analizar_exige_fecha_con_zona_horaria():
    with pytest.raises(ValueError, match="zona horaria"):
        analizar(
            [lote("L1", 1)], "L1", generado_en=datetime(2026, 12, 15),
            alfa=0.5, min_lotes=2, min_frutas_lote=5, min_frutas_clasificador=30,
        )


# ---------- ciclo en la API ----------

LOTE_INICIAL = "LOTE-2026-11-A"  # lo crea el fixture `client`


def enviar(client, estacion, id_fruta, segundos, datos):
    respuesta = client.post(
        f"/api/v1/ingest/{estacion.lower()}",
        json={
            "id_lote": "LO-QUE-SEA",
            "id_fruta": id_fruta,
            "estacion": estacion,
            "timestamp": (INICIO + timedelta(seconds=segundos)).isoformat(),
            "datos": datos,
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def enviar_fruta(client, id_fruta, n, calidad="alta", hasta="E4"):
    """Envía E1→E4 de una mandarina; `hasta` corta el recorrido antes."""
    base = n * 20
    enviar(client, "E1", id_fruta, base, {
        "validez_imagen": True, "estado_captura": "aceptada", "posicion_correcta": True,
    })
    if hasta == "E1":
        return
    enviar(client, "E2", id_fruta, base + 5, {
        "calidad_visual": calidad,
        "confianza_visual": 0.9,
        "defectos_detectados": ["mancha_grave"] if calidad == "defectos_visibles" else [],
    })
    if hasta == "E2":
        return
    enviar(client, "E3", id_fruta, base + 10, {"diametro_mm": 64, "tamano": "mediano"})
    if hasta == "E3":
        return
    enviar(client, "E4", id_fruta, base + 15, {
        "categoria_final": CATEGORIA_POR_CALIDAD[calidad],
        "probabilidad": 0.9,
        "requiere_revision_manual": False,
    })


def test_sin_lotes_finalizados(client):
    respuesta = client.get("/api/v1/predicciones")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "sin_lotes_finalizados"
    assert respuesta.json()["resultado"] is None


def test_finalizar_espera_a_las_mandarinas_en_proceso(client):
    enviar_fruta(client, "M-1", 0)
    enviar_fruta(client, "M-2", 1, hasta="E2")

    respuesta = client.post(f"/api/v1/lotes/{LOTE_INICIAL}/finalizar")
    assert respuesta.status_code == 202
    assert respuesta.json()["estado"] == "esperando_frutas"
    estado = client.get("/api/v1/predicciones").json()
    assert estado["estado"] == "esperando_frutas"
    assert estado["frutas_pendientes"] == 1
    assert client.get("/api/v1/lotes").json()[0]["prediccion"] == "esperando_frutas"

    # M-2 termina su recorrido en su lote, aunque ya no haya lote activo
    assert enviar(client, "E3", "M-2", 40, {"diametro_mm": 60, "tamano": "mediano"})[
        "id_lote"
    ] == LOTE_INICIAL
    enviar(client, "E4", "M-2", 45, {
        "categoria_final": "exportacion", "probabilidad": 0.9,
        "requiere_revision_manual": False,
    })

    assert main._avanzar_predicciones() == [LOTE_INICIAL]
    prediccion = client.get(f"/api/v1/lotes/{LOTE_INICIAL}/prediccion").json()
    # Un solo lote de 2 mandarinas: no alcanza para pronosticar ni clasificar
    assert prediccion["estado"] == "datos_insuficientes"
    assert prediccion["resultado"]["lote_analizado"]["frutas"] == 2
    assert "modelo" not in prediccion["resultado"]["clasificador"]


def test_mandarina_detenida_no_bloquea_el_analisis(client):
    enviar_fruta(client, "M-1", 0)
    enviar_fruta(client, "M-2", 1, hasta="E1")
    client.post(f"/api/v1/lotes/{LOTE_INICIAL}/finalizar")

    assert main._avanzar_predicciones() == []
    despues = datetime.now(timezone.utc) + timedelta(seconds=61)
    assert main._avanzar_predicciones(despues) == [LOTE_INICIAL]
    resultado = client.get("/api/v1/predicciones").json()["resultado"]
    assert resultado["lote_analizado"]["frutas"] == 1
    assert resultado["lote_analizado"]["incompletas"] == 1


def test_e6_sin_lote_activo_va_al_lote_en_cierre(client, contratos):
    enviar_fruta(client, "M-1", 0, hasta="E2")
    client.post(f"/api/v1/lotes/{LOTE_INICIAL}/finalizar")
    respuesta = client.post("/api/v1/ingest/e6", json=contratos["E6"])
    assert respuesta.status_code == 201
    assert respuesta.json()["id_lote"] == LOTE_INICIAL

    main._avanzar_predicciones(datetime.now(timezone.utc) + timedelta(minutes=5))
    otra = dict(contratos["E6"], timestamp="2026-11-25T10:20:00Z")
    assert client.post("/api/v1/ingest/e6", json=otra).status_code == 409


def test_finalizar_es_idempotente_y_valida_el_lote(client):
    assert client.post("/api/v1/lotes/NO-EXISTE/finalizar").status_code == 404
    assert client.get("/api/v1/lotes/NO-EXISTE/prediccion").status_code == 404
    assert client.get(f"/api/v1/lotes/{LOTE_INICIAL}/prediccion").status_code == 404

    primera = client.post(f"/api/v1/lotes/{LOTE_INICIAL}/finalizar").json()
    segunda = client.post(f"/api/v1/lotes/{LOTE_INICIAL}/finalizar").json()
    assert primera["solicitado_en"] == segunda["solicitado_en"]
    assert segunda["estado"] == "datos_insuficientes"  # lote vacío, ya analizado


def test_iniciar_lote_pide_el_analisis_del_anterior(client):
    enviar_fruta(client, "M-1", 0)
    nuevo = client.post("/api/v1/lotes")
    assert nuevo.status_code == 201
    lotes = {l["id_lote"]: l for l in client.get("/api/v1/lotes").json()}
    assert lotes[LOTE_INICIAL]["estado"] == "finalizado"
    # La única mandarina ya salió: el análisis corrió al responder
    assert lotes[LOTE_INICIAL]["prediccion"] == "datos_insuficientes"
    assert lotes[nuevo.json()["id_lote"]]["prediccion"] is None


def test_flujo_completo_pronostico_y_clasificador(client):
    contador = 0
    for numero_lote in range(3):
        for i in range(12):
            calidad = "defectos_visibles" if i < 2 + numero_lote else "alta"
            enviar_fruta(client, f"L{numero_lote}-M{i}", contador, calidad)
            contador += 1
        assert client.post("/api/v1/lotes").status_code == 201

    estado = client.get("/api/v1/predicciones").json()
    assert estado["estado"] == "lista"
    resultado = estado["resultado"]
    pronostico = resultado["pronostico_proximo_lote"]
    assert pronostico["disponible"] is True
    assert pronostico["lotes_usados"] == 3
    assert 15 <= pronostico["porcentaje_rechazo"]["valor"] <= 35
    clasificador = resultado["clasificador"]
    assert clasificador["disponible"] is True
    assert clasificador["frutas_entrenamiento"] == 36
    assert clasificador["validacion"]["exactitud"] == 1.0
    assert estado["en_vivo"]["evaluadas"] == 0

    # Nueva mandarina en el lote activo: la IA predice antes de E4
    enviar_fruta(client, "NUEVA", contador, "alta", hasta="E3")
    detalle = client.get("/api/v1/frutas/NUEVA").json()
    assert detalle["prediccion_ia"]["categoria"] == "exportacion"
    assert detalle["prediccion_ia"]["acierto"] is None

    enviar(client, "E4", "NUEVA", contador * 20 + 15, {
        "categoria_final": "exportacion", "probabilidad": 0.9,
        "requiere_revision_manual": False,
    })
    assert client.get("/api/v1/frutas/NUEVA").json()["prediccion_ia"]["acierto"] is True
    assert client.get("/api/v1/predicciones").json()["en_vivo"] == {
        "id_lote_modelo": resultado["id_lote"],
        "evaluadas": 1,
        "aciertos": 1,
        "exactitud": 1.0,
    }

    # Las mandarinas usadas para entrenar no reciben predicción
    entrenada = client.get("/api/v1/frutas/L0-M0").json()
    assert entrenada["prediccion_ia"] is None
    lote_activo = client.get("/api/v1/lotes").json()[0]["id_lote"]
    frutas = client.get(f"/api/v1/lotes/{lote_activo}/frutas").json()["frutas"]
    assert frutas[0]["prediccion_ia"]["categoria"] == "exportacion"
