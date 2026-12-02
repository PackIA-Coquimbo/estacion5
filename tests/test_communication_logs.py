import copy
import json

from app.communication_logs import _communication_logs


def test_comunicaciones_devuelve_solo_los_cinco_posts_recientes(
    client, contratos
):
    _communication_logs.clear()
    for indice in range(6):
        mensaje = copy.deepcopy(contratos["E1"])
        mensaje["id_fruta"] = f"M-LOG-{indice}"
        respuesta = client.post("/api/v1/ingest/e1", json=mensaje)
        assert respuesta.status_code == 201

    respuesta = client.get("/api/v1/sistema/comunicaciones")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["limite"] == 5
    assert len(datos["eventos"]) == 5
    assert datos["eventos"][0]["payload"]["id_fruta"] == "M-LOG-5"
    assert datos["eventos"][-1]["payload"]["id_fruta"] == "M-LOG-1"
    assert datos["eventos"][0]["status"] == 201
    assert "headers" not in datos["eventos"][0]


def test_registra_payload_de_respuesta_422(client, contratos):
    _communication_logs.clear()
    mensaje = copy.deepcopy(contratos["E1"])
    mensaje["estacion"] = "E2"

    respuesta = client.post("/api/v1/ingest/e1", json=mensaje)
    evento = client.get("/api/v1/sistema/comunicaciones").json()["eventos"][0]

    assert respuesta.status_code == 422
    assert evento["status"] == 422
    assert evento["payload"]["estacion"] == "E2"


def test_omite_payload_json_mayor_a_64_kib(client, contratos):
    _communication_logs.clear()
    contenido = b" " * (64 * 1024 + 1) + json.dumps(contratos["E1"]).encode()

    respuesta = client.post(
        "/api/v1/ingest/e1",
        content=contenido,
        headers={"content-type": "application/json"},
    )
    evento = client.get("/api/v1/sistema/comunicaciones").json()["eventos"][0]

    assert respuesta.status_code == 201
    assert evento["body_truncated"] is True
    assert evento["payload"] is None
    assert evento["body_bytes"] > 64 * 1024
