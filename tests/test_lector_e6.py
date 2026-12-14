"""Tests del lector USB de E6 (tools/lector_e6.py), sin Arduino ni red."""

import os

import pytest

from app.schemas import E6Payload
from tools import lector_e6
from tools.lector_e6 import (
    HEARTBEAT,
    REINTENTO_ENVIO,
    SIN_DATOS,
    Informador,
    LecturaE6,
    construir_mensaje,
    interpretar_linea,
    procesar,
)


class ClienteFalso:
    """Guarda los mensajes en vez de enviarlos; `ok` decide la respuesta de E5."""

    def __init__(self, ok=True):
        self.ok = ok
        self.mensajes = []

    def id_lote(self, _ahora):
        return "LOTE-PRUEBA"

    def enviar(self, mensaje):
        self.mensajes.append(mensaje)
        return self.ok


def reloj_de(tiempos):
    """Reloj falso: entrega los tiempos dados, uno por línea procesada."""
    iterador = iter(tiempos)
    return lambda: next(iterador)


@pytest.mark.parametrize(
    "linea, esperado",
    [
        ("E6;AVANZANDO;620\r\n", LecturaE6("AVANZANDO", 620)),
        ("E6;ESPERANDO_LUZ;0", LecturaE6("ESPERANDO_LUZ", 0)),
        ("E6;ALARMA;1023", LecturaE6("ALARMA", 1023)),
        ("Listo. Esperando luz fuerte.", None),  # mensaje de inicio del Arduino
        ("E6;CORRIENDO;500", None),  # estado desconocido
        ("E6;AVANZANDO;abc", None),
        ("E6;AVANZANDO;1024", None),  # fuera del rango del ADC
        ("E6;AVANZANDO", None),
        ("\x00\xffE6;AVANZANDO;620", None),  # basura del reinicio
        ("", None),
    ],
)
def test_interpretar_linea(linea, esperado):
    assert interpretar_linea(linea) == esperado


@pytest.mark.parametrize(
    "estado, estado_cinta, falla",
    [
        ("ESPERANDO_LUZ", "detenida", False),
        ("AVANZANDO", "normal", False),
        ("PARADA", "normal", False),
        ("REANUDANDO", "normal", False),
        ("ALARMA", "falla_mecanica", True),
    ],
)
def test_mensaje_cumple_contrato_v3(estado, estado_cinta, falla):
    mensaje = construir_mensaje("LOTE-PRUEBA", estado, "2026-12-11T18:00:00Z")
    payload = E6Payload.model_validate(mensaje)
    assert payload.datos.estado_cinta == estado_cinta
    assert payload.datos.falla_mecanica_detectada is falla
    assert payload.datos.id_fruta_en_cinta is None
    assert payload.datos.lectura_ldr is None


@pytest.mark.parametrize("lectura_ldr", [0, 620, 1023])
def test_lectura_ldr_opcional_y_en_rango(lectura_ldr):
    mensaje = construir_mensaje(
        "LOTE-PRUEBA",
        "AVANZANDO",
        "2026-12-11T18:00:00Z",
        lectura_ldr=lectura_ldr,
    )
    payload = E6Payload.model_validate(mensaje)
    assert payload.datos.lectura_ldr == lectura_ldr


@pytest.mark.parametrize("lectura_ldr", [-1, 1024, True])
def test_lectura_ldr_rechaza_valores_invalidos(lectura_ldr):
    mensaje = construir_mensaje(
        "LOTE-PRUEBA",
        "AVANZANDO",
        "2026-12-11T18:00:00Z",
        lectura_ldr=lectura_ldr,
    )
    with pytest.raises(ValueError):
        E6Payload.model_validate(mensaje)


def test_envia_al_cambiar_y_luego_cada_heartbeat():
    informador = Informador()
    informador.registrar(LecturaE6("AVANZANDO", 620), 0.0)
    assert informador.debe_enviar(0.0)
    informador.resultado_envio(True, 0.0, "AVANZANDO")

    # La pausa de 5 s (PARADA) se ve igual en el dashboard: no reenvía
    informador.registrar(LecturaE6("PARADA", 200), 1.0)
    assert not informador.debe_enviar(1.0)

    informador.registrar(LecturaE6("PARADA", 200), HEARTBEAT - 0.5)
    assert not informador.debe_enviar(HEARTBEAT - 0.5)
    informador.registrar(LecturaE6("AVANZANDO", 610), HEARTBEAT)
    assert informador.debe_enviar(HEARTBEAT)


def test_alarma_se_envia_de_inmediato():
    informador = Informador()
    informador.registrar(LecturaE6("AVANZANDO", 620), 0.0)
    informador.resultado_envio(True, 0.0, "AVANZANDO")
    informador.registrar(LecturaE6("ALARMA", 150), 0.3)
    assert informador.debe_enviar(0.3)


def test_no_envia_si_el_arduino_deja_de_escribir():
    informador = Informador()
    informador.registrar(LecturaE6("AVANZANDO", 620), 0.0)
    informador.resultado_envio(True, 0.0, "AVANZANDO")
    assert not informador.debe_enviar(SIN_DATOS + HEARTBEAT)


def test_si_la_api_falla_reintenta_con_pausa():
    informador = Informador()
    informador.registrar(LecturaE6("ALARMA", 150), 0.0)
    informador.resultado_envio(False, 0.0, "ALARMA")
    informador.registrar(LecturaE6("ALARMA", 150), 1.0)
    assert not informador.debe_enviar(1.0)
    informador.registrar(LecturaE6("ALARMA", 150), REINTENTO_ENVIO)
    assert informador.debe_enviar(REINTENTO_ENVIO)


def test_procesar_una_secuencia_real():
    lineas = [
        "Listo. Esperando luz fuerte.\r\n",
        "E6;ESPERANDO_LUZ;40\r\n",
        "E6;AVANZANDO;620\r\n",
        "E6;PARADA;180\r\n",
        "E6;REANUDANDO;175\r\n",
        "E6;ALARMA;170\r\n",
        "E6;AVANZANDO;615\r\n",
    ]
    cliente = ClienteFalso()
    procesar(iter(lineas), Informador(), cliente, reloj_de([0, 1, 2, 3, 4, 5, 6]))

    enviados = [
        (m["datos"]["estado_cinta"], m["datos"]["falla_mecanica_detectada"])
        for m in cliente.mensajes
    ]
    assert enviados == [
        ("detenida", False),
        ("normal", False),
        ("falla_mecanica", True),
        ("normal", False),
    ]
    assert [m["datos"]["lectura_ldr"] for m in cliente.mensajes] == [
        40,
        620,
        170,
        615,
    ]
    assert all(m["id_lote"] == "LOTE-PRUEBA" for m in cliente.mensajes)


def test_mensaje_del_lector_aceptado_por_la_api(client):
    respuesta = client.post(
        "/api/v1/ingest/e6",
        json=construir_mensaje(
            "LOTE-PRUEBA",
            "ALARMA",
            "2026-12-11T18:00:00Z",
            lectura_ldr=170,
        ),
    )
    assert respuesta.status_code == 201

    estado = client.get("/api/v1/estaciones/estado").json()
    e6 = next(e for e in estado["estaciones"] if e["estacion"] == "E6")
    assert e6["estado_cinta"] == "falla_mecanica"
    assert e6["falla_mecanica_detectada"] is True
    assert e6["lectura_ldr"] == 170
    assert e6["estado"] == "falla"

    alertas = client.get("/api/v1/alertas").json()["alertas"]
    assert any(a["estacion"] == "E6" for a in alertas)


def test_ingesta_e6_legacy_sin_lectura_ldr_sigue_compatible(client):
    respuesta = client.post(
        "/api/v1/ingest/e6",
        json=construir_mensaje("LOTE-PRUEBA", "AVANZANDO", "2026-12-11T18:00:00Z"),
    )
    assert respuesta.status_code == 201

    estado = client.get("/api/v1/estaciones/estado").json()
    e6 = next(e for e in estado["estaciones"] if e["estacion"] == "E6")
    assert e6["lectura_ldr"] is None


@pytest.mark.skipif(os.name != "posix", reason="pty y termios solo existen en Linux/macOS")
def test_lee_lineas_de_un_puerto_serie_simulado():
    import pty

    maestro, esclavo = pty.openpty()
    try:
        fd = lector_e6.abrir_puerto(os.ttyname(esclavo))
        try:
            os.write(maestro, b"E6;AVANZ")
            os.write(maestro, b"ANDO;620\r\nE6;PARADA;180\r\n")
            lineas = lector_e6.lineas_de_puerto(fd, espera=1.0)
            assert interpretar_linea(next(lineas)) == LecturaE6("AVANZANDO", 620)
            assert interpretar_linea(next(lineas)) == LecturaE6("PARADA", 180)
        finally:
            os.close(fd)
    finally:
        os.close(maestro)
        os.close(esclavo)
