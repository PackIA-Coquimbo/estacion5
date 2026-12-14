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


# ---------- latido HB v1 (canal de diagnóstico) ----------

from tools.lector_e6 import INTERVALO_DIAGNOSTICO, Salud, interpretar_heartbeat  # noqa: E402

HB_EJEMPLO = "HB;E6;1;42;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;OK\r\n"


def hb_linea(seq, uptime=None, estado="AVANZANDO", salud="OK"):
    uptime = seq if uptime is None else uptime
    return f"HB;E6;1;{seq};{uptime};{estado};1;200;0;620;310;237;1;3;0;12;5012;1480;{salud}"


class ClienteConDiagnostico(ClienteFalso):
    def __init__(self, ok=True):
        super().__init__(ok)
        self.diagnosticos = []

    def enviar_diagnostico(self, mensaje):
        self.diagnosticos.append(mensaje)
        return self.ok


def test_interpretar_heartbeat_del_readme_de_e6():
    latido = interpretar_heartbeat(HB_EJEMPLO)
    assert latido == {
        "version": 1, "seq": 42, "uptime_s": 42, "estado": "AVANZANDO",
        "motor": True, "pwm": 200, "buzzer": False, "ldr": 620, "ambiente": 310,
        "margen": 237, "haz": True, "frutas": 3, "alarmas": 0, "t_estado_s": 12,
        "vcc_mv": 5012, "ram_libre": 1480, "salud": "OK",
    }


@pytest.mark.parametrize(
    "linea",
    [
        "HB;E6;1;42;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480",  # cortada
        "HB;E6;2;42;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;OK",  # otra versión
        "HB;E4;1;42;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;OK",
        "HB;E6;1;42;42;VOLANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;OK",
        "HB;E6;1;42;42;AVANZANDO;2;200;0;620;310;237;1;3;0;12;5012;1480;OK",
        "HB;E6;1;x;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;OK",
        "HB;E6;1;42;42;AVANZANDO;1;200;0;620;310;237;1;3;0;12;5012;1480;BIEN",
        "E6;AVANZANDO;620",
    ],
)
def test_interpretar_heartbeat_descarta_lineas_invalidas(linea):
    assert interpretar_heartbeat(linea) is None


def test_latido_cumple_el_contrato_de_la_api():
    from app.schemas import DiagnosticoE6

    salud = Salud()
    salud.registrar(interpretar_heartbeat(HB_EJEMPLO), 0.0)
    DiagnosticoE6.model_validate(salud.mensaje(0.0))
    DiagnosticoE6.model_validate(salud.mensaje(10.0))  # sin latido: hb null


def test_salud_detecta_reinicio_y_latidos_perdidos():
    salud = Salud()
    salud.registrar(interpretar_heartbeat(hb_linea(10)), 0.0)
    salud.registrar(interpretar_heartbeat(hb_linea(13)), 1.0)
    assert salud.latidos_perdidos == 2
    aviso = salud.registrar(interpretar_heartbeat(hb_linea(1)), 2.0)
    assert salud.reinicios == 1 and "reinició" in aviso


def test_salud_sin_latido_por_3_segundos():
    salud = Salud()
    assert salud.enlace(0.0) == "sin_heartbeat"
    salud.registrar(interpretar_heartbeat(hb_linea(1)), 0.0)
    assert salud.enlace(3.0) == "ok"
    assert salud.enlace(3.1) == "sin_heartbeat"
    salud.puerto("puerto_no_encontrado")
    assert salud.mensaje(3.1)["enlace"] == "puerto_no_encontrado"


def test_salud_espera_el_primer_latido_al_partir():
    salud = Salud()
    assert not salud.debe_enviar(0.0)
    assert not salud.debe_enviar(SIN_DATOS)
    assert salud.debe_enviar(SIN_DATOS + 0.5)
    assert salud.mensaje(SIN_DATOS + 0.5)["enlace"] == "sin_heartbeat"


def test_salud_envia_cada_latido_y_cada_segundo_sin_latido():
    salud = Salud()
    salud.registrar(interpretar_heartbeat(hb_linea(1)), 0.0)
    assert salud.debe_enviar(0.0)
    salud.resultado_envio(True, 0.0)
    assert not salud.debe_enviar(0.5)  # sin latido nuevo
    assert not salud.debe_enviar(3.0)
    assert salud.debe_enviar(3.5)  # enlace caído: informa
    salud.resultado_envio(True, 3.5)
    assert not salud.debe_enviar(3.5 + INTERVALO_DIAGNOSTICO / 2)
    assert salud.debe_enviar(3.5 + INTERVALO_DIAGNOSTICO)


def test_salud_reintenta_con_pausa_si_la_api_falla():
    salud = Salud()
    salud.registrar(interpretar_heartbeat(hb_linea(1)), 0.0)
    salud.resultado_envio(False, 0.0)
    salud.registrar(interpretar_heartbeat(hb_linea(2)), 1.0)
    assert not salud.debe_enviar(1.0)
    assert salud.debe_enviar(REINTENTO_ENVIO)


def test_procesar_lineas_mezcladas_del_firmware_d5c8142():
    lineas = [
        "Listo. Esperando luz fuerte.\r\n",
        "E6;ESPERANDO_LUZ;40\r\n",
        hb_linea(1, estado="ESPERANDO_LUZ") + "\r\n",
        "E6;AVANZANDO;620\r\n",
        hb_linea(2) + "\r\n",
        None,
        None,
    ]
    cliente = ClienteConDiagnostico()
    procesar(iter(lineas), Informador(), cliente, reloj_de([0, 1, 1, 2, 2, 6, 7]), salud=Salud())

    assert [m["datos"]["estado_cinta"] for m in cliente.mensajes] == ["detenida", "normal"]
    assert [d["enlace"] for d in cliente.diagnosticos] == ["ok", "ok", "sin_heartbeat", "sin_heartbeat"]
    assert [d["hb"]["seq"] for d in cliente.diagnosticos[:2]] == [1, 2]


def test_diagnostico_del_lector_aceptado_por_la_api(client):
    salud = Salud()
    salud.registrar(interpretar_heartbeat(HB_EJEMPLO), 0.0)
    respuesta = client.post("/api/v1/diagnostico/e6", json=salud.mensaje(0.0))
    assert respuesta.status_code == 201
    respuesta = client.post("/api/v1/diagnostico/e6", json=salud.mensaje(10.0))
    assert respuesta.status_code == 201
    assert respuesta.json()["eventos"] == ["desconexion"]
