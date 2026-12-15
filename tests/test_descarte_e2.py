"""Mandarinas que E2 descarta con el servo (`datos.descartada` en el contrato de E2).

Una descartada no llega a E3 ni a E4: E5 la cierra como rechazo con salida en E2.
"""

import copy

import app.main as main


def mensaje(contratos, estacion, id_fruta, **datos):
    payload = copy.deepcopy(contratos[estacion])
    payload["id_fruta"] = id_fruta
    payload["datos"].update(datos)
    return payload


def enviar(client, contratos, estacion, id_fruta, **datos):
    respuesta = client.post(
        f"/api/v1/ingest/{estacion.lower()}",
        json=mensaje(contratos, estacion, id_fruta, **datos),
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def descartar(client, contratos, id_fruta):
    enviar(client, contratos, "E1", id_fruta)
    enviar(
        client, contratos, "E2", id_fruta,
        calidad_visual="baja", confianza_visual=0.93,
        defectos_detectados=["defecto_visible"], descartada=True,
    )


def test_la_descartada_sale_en_e2_como_rechazo(client, contratos):
    descartar(client, contratos, "M-0001")

    fruta = client.get("/api/v1/frutas/M-0001").json()
    assert fruta["estado"] == "rechazo"
    assert fruta["salida"] is not None
    assert fruta["salida"].startswith(contratos["E2"]["timestamp"][:19])
    assert fruta["e2"]["descartada"] is True
    assert fruta["e4"] is None

    listado = client.get("/api/v1/lotes/LOTE-2026-11-A/frutas").json()["frutas"]
    assert listado[0]["descartada_e2"] is True


def test_sin_descarte_sigue_en_proceso(client, contratos):
    enviar(client, contratos, "E1", "M-0001")
    enviar(client, contratos, "E2", "M-0001", calidad_visual="baja")
    fruta = client.get("/api/v1/frutas/M-0001").json()
    assert fruta["estado"] == "en_proceso"
    assert fruta["e2"]["descartada"] is False


def test_mensaje_de_e2_sin_el_campo_sigue_siendo_valido(client, contratos):
    payload = mensaje(contratos, "E2", "M-0001")
    del payload["datos"]["descartada"]
    assert client.post("/api/v1/ingest/e2", json=payload).status_code == 201
    assert client.get("/api/v1/frutas/M-0001").json()["estado"] == "en_proceso"


def test_descartada_debe_ser_booleano(client, contratos):
    for valor in ("true", "si", 1, None):
        payload = mensaje(contratos, "E2", "M-0001", descartada=valor)
        assert client.post("/api/v1/ingest/e2", json=payload).status_code == 422, valor


def test_metricas_cuentan_el_descarte_como_rechazo(client, contratos):
    descartar(client, contratos, "M-0001")
    for id_fruta, categoria in (("M-0002", "rechazo"), ("M-0003", "exportacion")):
        enviar(client, contratos, "E1", id_fruta)
        enviar(client, contratos, "E4", id_fruta, categoria_final=categoria)

    metricas = client.get("/api/v1/metricas?lote=LOTE-2026-11-A").json()
    assert metricas["frutas_terminadas"] == 3
    assert metricas["descartadas_e2"] == 1
    assert metricas["rechazadas_e4"] == 1
    assert metricas["rechazadas"] == 2
    assert metricas["porcentaje_rechazo"] == 66.67
    # La mezcla de categorías sigue siendo solo la de E4
    assert sum(metricas["por_categoria"].values()) == 2


def test_descartada_que_sigue_en_la_linea_genera_alerta(client, contratos):
    descartar(client, contratos, "M-0001")
    enviar(client, contratos, "E3", "M-0001")

    alertas = client.get("/api/v1/alertas").json()["alertas"]
    alerta = next(a for a in alertas if a["estacion"] == "E2")
    assert "siguió en la línea" in alerta["mensaje"]
    assert alerta["id_fruta"] == "M-0001"

    # E4 manda: si llega, la mandarina se cierra con su categoría
    enviar(client, contratos, "E4", "M-0001", categoria_final="exportacion")
    fruta = client.get("/api/v1/frutas/M-0001").json()
    assert fruta["e4"]["categoria_final"] == "exportacion"
    assert fruta["estado"] == "anomalia"  # tiene la alerta del descarte fallido
    metricas = client.get("/api/v1/metricas").json()
    assert metricas["descartadas_e2"] == 0
    assert metricas["rechazadas"] == 0


def test_el_analisis_del_lote_no_espera_a_las_descartadas(client, contratos):
    descartar(client, contratos, "M-0001")
    enviar(client, contratos, "E1", "M-0002")
    enviar(client, contratos, "E4", "M-0002", categoria_final="exportacion")

    # Ninguna queda en proceso: el análisis corre al finalizar, sin esperar
    client.post("/api/v1/lotes/LOTE-2026-11-A/finalizar")
    main._avanzar_predicciones()
    prediccion = client.get("/api/v1/lotes/LOTE-2026-11-A/prediccion").json()
    assert prediccion["estado"] in ("lista", "datos_insuficientes")
    analizado = prediccion["resultado"]["lote_analizado"]
    assert analizado["frutas"] == 2
    assert analizado["incompletas"] == 0
    assert analizado["porcentaje_rechazo"] == 50.0


def test_migracion_agrega_la_columna_a_una_base_existente(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.db import agregar_columnas_faltantes

    motor = create_engine(f"sqlite:///{tmp_path / 'antigua.db'}")
    with motor.begin() as conexion:
        conexion.execute(text("CREATE TABLE fruta (id_fruta VARCHAR(100) PRIMARY KEY)"))
        conexion.execute(text("INSERT INTO fruta (id_fruta) VALUES ('M-VIEJA')"))

    assert agregar_columnas_faltantes(motor) == ["fruta.e2_descartada"]
    columnas = {c["name"] for c in inspect(motor).get_columns("fruta")}
    assert "e2_descartada" in columnas
    with motor.connect() as conexion:
        valor = conexion.execute(text("SELECT e2_descartada FROM fruta")).scalar_one()
    assert valor == 0  # las mandarinas antiguas quedan como no descartadas
    assert agregar_columnas_faltantes(motor) == []  # repetirlo no cambia nada
    motor.dispose()
