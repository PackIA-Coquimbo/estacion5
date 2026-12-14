import copy

import pytest


@pytest.fixture
def image_store(client, monkeypatch, tmp_path):
    import app.main as main

    directory = tmp_path / "imagenes_e1"
    monkeypatch.setattr(main, "IMAGE_E1_DIR", directory)
    return client, directory


def registrar_fruta(client, contratos, id_fruta):
    mensaje = copy.deepcopy(contratos["E1"])
    mensaje["id_fruta"] = id_fruta
    respuesta = client.post("/api/v1/ingest/e1", json=mensaje)
    assert respuesta.status_code == 201, respuesta.text


def subir_imagen(client, id_fruta, contenido, content_type="image/jpeg"):
    return client.post(
        "/api/v1/ingest/e1/imagen",
        data={"id_lote": "LOTE-2026-11-A", "id_fruta": id_fruta},
        files={"imagen": ("captura.jpg", contenido, content_type)},
    )


def test_subida_lista_y_descarga_imagen_e1(image_store, contratos):
    client, directory = image_store
    registrar_fruta(client, contratos, "M-IMG-1")
    contenido = b"\xff\xd8\xffcaptura-e1"

    respuesta = subir_imagen(client, "M-IMG-1", contenido)

    assert respuesta.status_code == 201, respuesta.text
    imagen = respuesta.json()
    assert imagen["id_fruta"] == "M-IMG-1"
    assert imagen["mime_type"] == "image/jpeg"
    assert (directory / (imagen["id_imagen"] + ".jpg")).read_bytes() == contenido

    listado = client.get("/api/v1/imagenes-e1").json()
    assert listado["total"] == 1
    assert listado["imagenes"][0]["id_imagen"] == imagen["id_imagen"]
    archivo = client.get(imagen["url"])
    assert archivo.status_code == 200
    assert archivo.content == contenido


def test_subida_debe_corresponder_a_fruta_registrada(image_store):
    client, _ = image_store

    respuesta = subir_imagen(client, "M-NO-REGISTRADA", b"\xff\xd8\xffcaptura")

    assert respuesta.status_code == 404


@pytest.mark.parametrize(
    "contenido, content_type, status_code",
    [
        (b"\x89PNG\r\n\x1a\ncontenido", "image/jpeg", 415),
        (b"\xff\xd8\xffcontenido", "image/gif", 415),
        (b"", "image/jpeg", 400),
    ],
)
def test_rechaza_formato_o_contenido_invalido(
    image_store, contratos, contenido, content_type, status_code
):
    client, _ = image_store
    registrar_fruta(client, contratos, "M-IMG-INVALIDA")

    respuesta = subir_imagen(
        client, "M-IMG-INVALIDA", contenido, content_type
    )

    assert respuesta.status_code == status_code


def test_rechaza_archivo_mayor_a_10_mib(image_store, contratos):
    client, _ = image_store
    registrar_fruta(client, contratos, "M-IMG-GRANDE")

    respuesta = subir_imagen(
        client, "M-IMG-GRANDE", b"\xff\xd8\xff" + b"x" * (10 * 1024 * 1024)
    )

    assert respuesta.status_code == 413


def test_reintento_de_imagen_es_idempotente(image_store, contratos):
    client, directory = image_store
    registrar_fruta(client, contratos, "M-IMG-DUP")
    contenido = b"\xff\xd8\xffcaptura-duplicada"

    primera = subir_imagen(client, "M-IMG-DUP", contenido)
    segunda = subir_imagen(client, "M-IMG-DUP", contenido)

    assert primera.status_code == 201
    assert segunda.status_code == 201
    assert segunda.json()["duplicado"] is True
    assert client.get("/api/v1/imagenes-e1").json()["total"] == 1
    assert len(list(directory.iterdir())) == 1


def test_retiene_solo_las_imagenes_mas_recientes(
    image_store, contratos, monkeypatch
):
    import app.main as main

    client, _ = image_store
    monkeypatch.setattr(main, "MAX_E1_IMAGES", 2)

    respuestas = []
    for indice in range(3):
        id_fruta = f"M-IMG-RET-{indice}"
        registrar_fruta(client, contratos, id_fruta)
        respuestas.append(
            subir_imagen(client, id_fruta, b"\xff\xd8\xff" + bytes([indice]))
        )
        assert respuestas[-1].status_code == 201, respuestas[-1].text

    imagenes = [respuesta.json() for respuesta in respuestas]
    listado = client.get("/api/v1/imagenes-e1").json()
    assert listado["total"] == 2
    assert client.get(imagenes[0]["url"]).status_code == 404
    assert client.get(imagenes[1]["url"]).status_code == 200
    assert client.get(imagenes[2]["url"]).status_code == 200
