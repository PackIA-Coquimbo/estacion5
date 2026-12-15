"""Errores de E1 fuera de las lecturas: POST /api/v1/ingest/e1/error.

Contrato en docs/formato_datos/E1-error.json.
"""

import copy
import json

from conftest import CONTRATOS

RUTA = "/api/v1/ingest/e1/error"


def contrato_error() -> dict:
    with open(CONTRATOS / "E1-error.json", encoding="utf-8") as archivo:
        return json.load(archivo)


def error(**cambios) -> dict:
    datos = contrato_error()
    datos.update(cambios)
    return datos


def test_el_contrato_de_ejemplo_es_valido():
    from app.schemas import ErrorE1

    ErrorE1.model_validate(contrato_error())


def test_error_de_una_mandarina_crea_alerta_y_se_guarda(client, contratos):
    assert client.post("/api/v1/ingest/e1", json=contratos["E1"]).status_code == 201

    respuesta = client.post(RUTA, json=error())
    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["duplicado"] is False
    assert cuerpo["alerta"] is True
    assert cuerpo["id_lote"] == "LOTE-2026-11-A"
    assert cuerpo["detalle"]["camaras_faltantes"] == ["cam2"]

    alertas = client.get("/api/v1/alertas").json()["alertas"]
    alerta = next(a for a in alertas if a["estacion"] == "E1")
    assert alerta["severidad"] == "alerta"
    assert alerta["id_fruta"] == "M-0001"
    assert alerta["mensaje"].startswith("Captura incompleta: ")

    # La alerta queda en la trazabilidad de la mandarina
    assert client.get("/api/v1/frutas/M-0001").json()["alertas"]


def test_error_de_camara_sin_mandarina(client):
    datos = error(
        id_fruta=None,
        tipo="camara_no_disponible",
        severidad="falla",
        mensaje="cam3 abre pero entrega fotogramas negros",
        detalle={"camara": "cam3", "brillo_medio": 2.1},
    )
    respuesta = client.post(RUTA, json=datos)
    assert respuesta.status_code == 201, respuesta.text
    alerta = client.get("/api/v1/alertas").json()["alertas"][0]
    assert alerta["severidad"] == "falla"
    assert alerta["id_fruta"] is None
    assert alerta["mensaje"] == "Cámara no disponible: cam3 abre pero entrega fotogramas negros"


def test_sin_lote_activo_se_guarda_sin_alerta(client):
    client.post("/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"})
    respuesta = client.post(RUTA, json=error(id_fruta=None, tipo="captura_error"))
    assert respuesta.status_code == 201
    assert respuesta.json()["alerta"] is False
    assert respuesta.json()["id_lote"] is None
    assert client.get("/api/v1/alertas").json()["alertas"] == []
    assert client.get("/api/v1/errores?estacion=E1").json()["errores"][0]["tipo"] == "captura_error"


def test_reenviar_el_mismo_error_no_lo_duplica(client):
    primera = client.post(RUTA, json=error())
    segunda = client.post(RUTA, json=error())
    assert segunda.status_code == 201
    assert segunda.json()["duplicado"] is True
    assert segunda.json()["id"] == primera.json()["id"]
    assert len(client.get("/api/v1/errores").json()["errores"]) == 1


def test_errores_repetidos_dan_una_alerta_activa_por_tipo_y_mandarina(client):
    client.post(RUTA, json=error(id_fruta=None, tipo="camara_no_disponible", mensaje="cam1 no abre"))
    client.post(RUTA, json=error(
        id_fruta=None, tipo="camara_no_disponible", mensaje="cam1 no abre",
        timestamp="2026-11-25T10:16:00Z",
    ))
    assert len(client.get("/api/v1/errores").json()["errores"]) == 2
    assert len(client.get("/api/v1/alertas").json()["alertas"]) == 1


def test_rechaza_errores_mal_formados(client):
    assert client.post(RUTA, json=error(tipo="explosion")).status_code == 422
    assert client.post(RUTA, json=error(severidad="critica")).status_code == 422
    assert client.post(RUTA, json=error(estacion="E2")).status_code == 422
    assert client.post(RUTA, json=error(mensaje="")).status_code == 422
    assert client.post(RUTA, json=error(timestamp="2026-11-25T10:15:32")).status_code == 422
    assert client.post(RUTA, json=error(detalle={"x": "a" * 5000})).status_code == 422
    sin_mensaje = error()
    del sin_mensaje["mensaje"]
    assert client.post(RUTA, json=sin_mensaje).status_code == 422
    con_extra = copy.deepcopy(error())
    con_extra["datos"] = {}
    assert client.post(RUTA, json=con_extra).status_code == 422


def test_listado_filtra_por_estacion_y_valida_parametros(client):
    client.post(RUTA, json=error())
    assert len(client.get("/api/v1/errores?estacion=E1").json()["errores"]) == 1
    assert client.get("/api/v1/errores?estacion=E2").json()["errores"] == []
    assert client.get("/api/v1/errores?estacion=X9").status_code == 422
    assert client.get("/api/v1/errores?limit=0").status_code == 422


def test_el_reinicio_borra_los_errores(client):
    client.post(RUTA, json=error())
    respuesta = client.post("/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"})
    assert respuesta.json()["registros_eliminados"]["error_estacion"] == 1
    assert client.get("/api/v1/errores").json()["errores"] == []


def test_queda_en_el_registro_de_comunicaciones(client):
    client.post(RUTA, json=error(tipo="explosion"))
    evento = client.get("/api/v1/sistema/comunicaciones").json()["eventos"][0]
    assert evento["path"] == RUTA
    assert evento["station"] == "E1"
    assert evento["status"] == 422
    assert evento["payload"]["tipo"] == "explosion"
