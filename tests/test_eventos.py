"""Avisos en vivo del dashboard: GET /api/v1/eventos (SSE).

El flujo no termina nunca, así que se prueba el generador directamente.
"""

import asyncio

import app.main as main


def _siguiente(flujo, segundos=2):
    return asyncio.wait_for(flujo.__anext__(), timeout=segundos)


def test_avisa_al_guardar_una_lectura(client, contratos):
    async def escenario():
        flujo = main._flujo_eventos()
        try:
            assert "event: cambio" in await _siguiente(flujo)
            respuesta = await asyncio.to_thread(
                client.post, "/api/v1/ingest/e1", json=contratos["E1"]
            )
            assert respuesta.status_code == 201, respuesta.text
            assert "event: cambio" in await _siguiente(flujo)
        finally:
            await flujo.aclose()

    asyncio.run(escenario())


def test_sin_cambios_solo_envia_latido(monkeypatch):
    monkeypatch.setattr(main, "INTERVALO_EVENTOS", 0.01)
    monkeypatch.setattr(main, "SEGUNDOS_LATIDO_EVENTOS", 0.03)

    async def escenario():
        flujo = main._flujo_eventos()
        try:
            await _siguiente(flujo)
            assert await _siguiente(flujo) == ": latido\n\n"
        finally:
            await flujo.aclose()

    asyncio.run(escenario())


# ---------- qué commits avisan ----------

LATIDO = {
    "version": 1, "seq": 1, "uptime_s": 1, "estado": "AVANZANDO",
    "motor": True, "pwm": 200, "buzzer": False,
    "ldr": 620, "ambiente": 310, "margen": 237, "haz": True,
    "frutas": 0, "alarmas": 0, "t_estado_s": 1,
    "vcc_mv": 5012, "ram_libre": 1480, "salud": "OK",
}


def _diagnostico(enlace="ok", seq=1):
    hb = dict(LATIDO, seq=seq, uptime_s=seq) if enlace == "ok" else None
    return {"estacion": "E6", "enlace": enlace, "latidos_perdidos": 0, "reinicios": 0, "hb": hb}


def test_latido_de_e6_no_avisa(client):
    antes = main._version_datos
    for seq in range(1, 6):
        respuesta = client.post("/api/v1/diagnostico/e6", json=_diagnostico(seq=seq))
        assert respuesta.status_code == 201
    assert main._version_datos == antes


def test_desconexion_de_e6_avisa_porque_crea_una_alerta(client):
    client.post("/api/v1/diagnostico/e6", json=_diagnostico())
    antes = main._version_datos
    client.post("/api/v1/diagnostico/e6", json=_diagnostico("sin_heartbeat"))
    assert main._version_datos == antes + 1
    assert client.get("/api/v1/alertas").json()["alertas"]


def test_monitor_sin_cambios_no_avisa(client):
    antes = main._version_datos
    main._revisar_senales()
    main._avanzar_predicciones()
    assert main._version_datos == antes


def test_ingesta_y_reinicio_avisan(client, contratos):
    antes = main._version_datos
    assert client.post("/api/v1/ingest/e1", json=contratos["E1"]).status_code == 201
    despues_ingesta = main._version_datos
    assert despues_ingesta > antes

    respuesta = client.post("/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"})
    assert respuesta.status_code == 200
    assert main._version_datos > despues_ingesta


def test_rollback_no_deja_un_aviso_pendiente(db):
    from app.models import Lote

    antes = main._version_datos
    with db() as session:
        session.add(Lote(id_lote="LOTE-DESCARTADO"))
        session.flush()
        session.rollback()
        session.commit()
    assert main._version_datos == antes
