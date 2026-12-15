import os


CONFIANZA_MINIMA = 0.70
VENTANA_CONFIANZA = 12
MINIMO_BAJAS_TENDENCIA = 3
SEGUNDOS_SIN_SENAL = 30
INTERVALO_REVISION_SENAL = 5
ALMACENAMIENTO_ALERTA_PORCENTAJE = 80
ESTACIONES = ("E1", "E2", "E3", "E4", "E6")

# IA predictiva por lote (app/prediccion.py, docs/plan/plan-ia-predictiva.md)
SEGUNDOS_FRUTA_DETENIDA = 60  # sin lecturas nuevas por este tiempo, no se espera más
MIN_LOTES_PRONOSTICO = 2
MIN_FRUTAS_LOTE_PRONOSTICO = 5  # lotes más chicos no entran al pronóstico
MIN_FRUTAS_CLASIFICADOR = 30
ALFA_SUAVIZADO = 0.5  # peso del lote más reciente en el pronóstico
CORS_ORIGINS = tuple(
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,http://192.168.0.10:8000",
    ).split(",")
    if origin.strip()
)
