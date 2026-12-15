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
