"""Tests del canal de diagnóstico de E6 (app/diagnostico.py y sus rutas)."""

from datetime import datetime, timedelta, timezone

from app.diagnostico import MONITOR_E6
from app.models import EventoDiagnostico, MuestraDiagnosticoE6

RUTA = "/api/v1/diagnostico/e6"


def latido(**cambios) -> dict:
    hb = {
        "version": 1, "seq": 42, "uptime_s": 42, "estado": "AVANZANDO",
        "motor": True, "pwm": 200, "buzzer": False,
        "ldr": 620, "ambiente": 310, "margen": 237, "haz": True,
        "frutas": 3, "alarmas": 0, "t_estado_s": 12,
        "vcc_mv": 5012, "ram_libre": 1480, "salud": "OK",
    }
    hb.update(cambios)
    return hb


def mensaje(enlace="ok", **cambios) -> dict:
    return {
        "estacion": "E6",
        "enlace": enlace,
        "latidos_perdidos": 0,
        "reinicios": 0,
        "hb": latido(**cambios) if enlace == "ok" else None,
    }


def tipos_eventos(cliente) -> list[str]:
    return [evento["tipo"] for evento in cliente.get(RUTA).json()["eventos"]]


def test_recibe_latido_y_lo_muestra(client):
    respuesta = client.post(RUTA, json=mensaje())
    assert respuesta.status_code == 201
    assert respuesta.json()["conexion"] == "conectado"

    estado = client.get(RUTA).json()
    assert estado["conexion"] == "conectado"
    assert estado["salud"] == "OK"
    assert estado["hb"]["vcc_mv"] == 5012
    assert estado["umbral_sin_latido_s"] == 3


def test_sin_datos_antes_del_primer_latido(client):
    estado = client.get(RUTA).json()
    assert estado["conexion"] == "sin_datos"
    assert estado["salud"] == "SIN_CONEXION"
    assert estado["hb"] is None


def test_rechaza_mensajes_mal_formados(client):
    sin_hb = mensaje()
    sin_hb["hb"] = None
    assert client.post(RUTA, json=sin_hb).status_code == 422
    con_hb_sin_enlace = mensaje()
    con_hb_sin_enlace["enlace"] = "sin_heartbeat"
    assert client.post(RUTA, json=con_hb_sin_enlace).status_code == 422
    assert client.post(RUTA, json=mensaje(version=2)).status_code == 422
    assert client.post(RUTA, json=mensaje(pwm=300)).status_code == 422
    assert client.post(RUTA, json=mensaje(estado="BAILANDO")).status_code == 422
    assert client.post(RUTA, json=mensaje(salud="ok")).status_code == 422


def test_desconexion_genera_evento_y_alerta(client):
    client.post(RUTA, json=mensaje())
    respuesta = client.post(RUTA, json=mensaje("sin_heartbeat"))
    assert respuesta.json()["eventos"] == ["desconexion"]
    assert client.get(RUTA).json()["conexion"] == "sin_heartbeat"

    alertas = client.get("/api/v1/alertas").json()["alertas"]
    assert any("dejó de enviar latidos" in a["mensaje"] for a in alertas)

    respuesta = client.post(RUTA, json=mensaje(seq=43, uptime_s=43))
    assert respuesta.json()["eventos"] == ["reconexion"]


def test_puerto_no_encontrado_desde_el_inicio(client):
    respuesta = client.post(RUTA, json=mensaje("puerto_no_encontrado"))
    assert respuesta.json()["eventos"] == ["desconexion"]
    assert client.get(RUTA).json()["conexion"] == "puerto_no_encontrado"


def test_detecta_reinicio_del_arduino(client):
    client.post(RUTA, json=mensaje(seq=500, uptime_s=500))
    respuesta = client.post(RUTA, json=mensaje(seq=1, uptime_s=2, frutas=0))
    assert "reinicio" in respuesta.json()["eventos"]
    alertas = client.get("/api/v1/alertas").json()["alertas"]
    assert any("se reinició" in a["mensaje"] for a in alertas)


def test_cambios_de_salud(client):
    client.post(RUTA, json=mensaje())
    alerta = client.post(RUTA, json=mensaje(seq=43, uptime_s=43, vcc_mv=4300, salud="ALERTA"))
    assert alerta.json()["eventos"] == ["salud"]
    falla = client.post(RUTA, json=mensaje(seq=44, uptime_s=44, estado="ALARMA", buzzer=True, salud="FALLA"))
    assert falla.json()["eventos"] == ["salud"]
    normal = client.post(RUTA, json=mensaje(seq=45, uptime_s=45))
    assert normal.json()["eventos"] == ["salud"]

    eventos = client.get(RUTA).json()["eventos"]
    assert [e["nivel"] for e in eventos[:3]] == ["info", "falla", "alerta"]
    mensajes = [a["mensaje"] for a in client.get("/api/v1/alertas").json()["alertas"]]
    assert any("4300 mV" in m for m in mensajes)
    # La falla de la cinta ya la alerta el flujo de producción (e6_falla_cinta)
    assert not any("FALLA" in m for m in mensajes)


def test_lector_sin_datos_y_vuelta(client, db):
    client.post(RUTA, json=mensaje())
    despues = datetime.now(timezone.utc) + timedelta(seconds=6)
    with db() as session:
        eventos = MONITOR_E6.revisar_lector(session, despues)
        session.commit()
        # Solo se marca una vez
        assert MONITOR_E6.revisar_lector(session, despues + timedelta(seconds=5)) == []
    assert [e.tipo for e in eventos] == ["lector_sin_datos"]
    assert MONITOR_E6.conexion(despues) == "lector_sin_datos"

    respuesta = client.post(RUTA, json=mensaje(seq=43, uptime_s=43))
    assert respuesta.json()["eventos"] == ["lector_reconectado"]


def test_sin_latido_por_mas_de_3_segundos(client):
    client.post(RUTA, json=mensaje())
    ahora = datetime.now(timezone.utc)
    assert MONITOR_E6.conexion(ahora + timedelta(seconds=2)) == "conectado"
    assert MONITOR_E6.conexion(ahora + timedelta(seconds=4)) == "sin_heartbeat"


def test_muestras_cada_10_s_o_al_cambiar(client, db):
    for seq in range(1, 6):
        client.post(RUTA, json=mensaje(seq=seq, uptime_s=seq))
    client.post(RUTA, json=mensaje(seq=6, uptime_s=6, estado="PARADA", motor=False, pwm=0, haz=False))
    with db() as session:
        muestras = session.query(MuestraDiagnosticoE6).all()
    assert [m.estado for m in muestras] == ["AVANZANDO", "PARADA"]


def test_historial_corto_en_memoria_y_largo_en_base(client):
    for seq in range(1, 4):
        client.post(RUTA, json=mensaje(seq=seq, uptime_s=seq, ldr=600 + seq))
    corto = client.get(RUTA + "/historial?minutos=10").json()
    assert corto["resolucion_s"] == 1
    assert [p["ldr"] for p in corto["puntos"]] == [601, 602, 603]
    assert corto["ambiente"] == 310 and corto["margen"] == 237

    largo = client.get(RUTA + "/historial?minutos=60").json()
    assert largo["resolucion_s"] == 10
    assert [p["ldr"] for p in largo["puntos"]] == [601]
    assert client.get(RUTA + "/historial?minutos=2000").status_code == 422


def test_limpieza_borra_lo_viejo(db):
    from app.schemas import DiagnosticoE6

    ahora = datetime.now(timezone.utc)
    with db() as session:
        session.add(MuestraDiagnosticoE6(recibido_en=ahora - timedelta(hours=25), enlace="ok"))
        session.add(
            EventoDiagnostico(
                estacion="E6", tipo="reinicio", nivel="alerta", mensaje="viejo",
                creado_en=ahora - timedelta(days=8),
            )
        )
        session.commit()
        MONITOR_E6.registrar(session, DiagnosticoE6(**mensaje()), ahora)
        session.commit()
        assert session.query(MuestraDiagnosticoE6).count() == 1
        assert session.query(EventoDiagnostico).count() == 0


def test_reinicio_de_produccion_conserva_el_diagnostico(client):
    client.post(RUTA, json=mensaje())
    client.post(RUTA, json=mensaje("sin_heartbeat"))
    assert client.post("/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"}).status_code == 200
    assert "desconexion" in tipos_eventos(client)
    assert client.get(RUTA + "/historial?minutos=60").json()["puntos"]


def test_sin_lote_activo_solo_queda_el_evento(client):
    client.post("/api/v1/sistema/reiniciar", json={"confirmacion": "BORRAR"})
    client.post(RUTA, json=mensaje())
    respuesta = client.post(RUTA, json=mensaje("sin_heartbeat"))
    assert respuesta.status_code == 201
    assert "desconexion" in tipos_eventos(client)


def test_estado_de_estaciones_incluye_el_arduino(client):
    client.post(RUTA, json=mensaje(vcc_mv=4300, salud="ALERTA"))
    e6 = next(
        e for e in client.get("/api/v1/estaciones/estado").json()["estaciones"]
        if e["estacion"] == "E6"
    )
    assert e6["arduino"] == {"conexion": "conectado", "salud": "ALERTA"}
