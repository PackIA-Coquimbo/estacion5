import copy

import pytest

from conftest import ESTACIONES


@pytest.mark.parametrize("estacion", ESTACIONES)
def test_ingesta_usa_el_lote_activo(client, contratos, estacion):
    nuevo_lote = client.post("/api/v1/lotes")
    assert nuevo_lote.status_code == 201, nuevo_lote.text
    id_lote_activo = nuevo_lote.json()["id_lote"]

    payload = copy.deepcopy(contratos[estacion])
    payload["id_lote"] = "LOTE-ENVIADO-POR-LA-ESTACION"
    respuesta = client.post(
        f"/api/v1/ingest/{estacion.lower()}", json=payload
    )

    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["id_lote"] == id_lote_activo
    if estacion != "E6":
        fruta = client.get(
            f"/api/v1/frutas/{payload['id_fruta']}"
        ).json()
        assert fruta["id_lote"] == id_lote_activo


def test_reinicio_borra_registros_y_fotos_conservando_el_modelo(
    client, contratos, monkeypatch, tmp_path
):
    import app.main as main

    directorio_imagenes = tmp_path / "imagenes_e1"
    monkeypatch.setattr(main, "IMAGE_E1_DIR", directorio_imagenes)
    ruta_modelo = tmp_path / "modelo_metricas.json"
    ruta_modelo.write_text('{"modelo":"conservado"}', encoding="utf-8")
    monkeypatch.setattr(main, "MODELO_PREDICCION_PATH", ruta_modelo)

    e1 = copy.deepcopy(contratos["E1"])
    e1["datos"]["validez_imagen"] = False
    respuesta_e1 = client.post("/api/v1/ingest/e1", json=e1)
    assert respuesta_e1.status_code == 201, respuesta_e1.text
    respuesta_e6 = client.post(
        "/api/v1/ingest/e6", json=contratos["E6"]
    )
    assert respuesta_e6.status_code == 201, respuesta_e6.text
    foto = client.post(
        "/api/v1/ingest/e1/imagen",
        data={"id_lote": "LOTE-ANTERIOR", "id_fruta": e1["id_fruta"]},
        files={"imagen": ("captura.jpg", b"\xff\xd8\xfffoto", "image/jpeg")},
    )
    assert foto.status_code == 201, foto.text
    assert foto.json()["id_lote"] == "LOTE-2026-11-A"

    respuesta = client.post(
        "/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"}
    )

    assert respuesta.status_code == 200, respuesta.text
    resultado = respuesta.json()
    assert resultado["registros_eliminados"]["lote"] == 1
    assert resultado["registros_eliminados"]["fruta"] == 1
    assert resultado["registros_eliminados"]["lectura"] == 2
    assert resultado["registros_eliminados"]["evento_cinta"] == 1
    assert resultado["registros_eliminados"]["imagen_e1"] == 1
    assert resultado["registros_eliminados"]["alerta"] >= 1
    assert resultado["archivos_imagen_eliminados"] == 1
    assert resultado["modelo_pronostico_conservado"] is True
    assert list(directorio_imagenes.iterdir()) == []
    assert ruta_modelo.read_text(encoding="utf-8") == '{"modelo":"conservado"}'
    assert client.get("/api/v1/lotes").json() == []
    assert client.get("/api/v1/imagenes-e1").json()["total"] == 0
    assert client.post("/api/v1/ingest/e1", json=contratos["E1"]).status_code == 409


def test_reinicio_exige_confirmacion(client, contratos):
    respuesta = client.post(
        "/api/v1/sistema/reiniciar", json={"confirmacion": "NO"}
    )

    assert respuesta.status_code == 422
    assert len(client.get("/api/v1/lotes").json()) == 1


def test_foto_se_asocia_al_lote_activo(client, contratos, monkeypatch, tmp_path):
    import app.main as main

    monkeypatch.setattr(main, "IMAGE_E1_DIR", tmp_path / "imagenes_e1")
    nuevo_lote = client.post("/api/v1/lotes")
    assert nuevo_lote.status_code == 201, nuevo_lote.text
    id_lote_activo = nuevo_lote.json()["id_lote"]
    assert client.post("/api/v1/ingest/e1", json=contratos["E1"]).status_code == 201

    foto = client.post(
        "/api/v1/ingest/e1/imagen",
        data={"id_lote": "LOTE-ANTERIOR", "id_fruta": "M-0001"},
        files={"imagen": ("captura.jpg", b"\xff\xd8\xfffoto", "image/jpeg")},
    )

    assert foto.status_code == 201, foto.text
    assert foto.json()["id_lote"] == id_lote_activo
