# Estación 5 — Supervisión y Trazabilidad

API FastAPI para recibir las lecturas de E1, E2, E3, E4 y E6, consolidar la
trazabilidad **por mandarina** y entregar consultas al dashboard y a las demás
estaciones. Los contratos activos son v3: un JSON por mandarina y estación,
sin `id_grupo` ni arreglos `frutas[]`. Los contratos JSON de
[`docs/formato_datos/`](docs/formato_datos/README.md) son la fuente de verdad.

## Estado del desarrollo

- Schemas y persistencia SQLite actualizados a v3; cada mandarina tiene un
  `id_fruta` único y conserva los datos recibidos por E1–E4.
- Cada POST se guarda como lectura cruda; los reintentos idénticos son
  idempotentes.
- El panel de Sistema permite iniciar lotes automáticamente y borrar los
  registros de producción y las fotos; las ingestas usan siempre el lote activo.
- Consultas de lotes, mandarinas, métricas, alertas, cinta y estado de las
  estaciones.
- El dashboard consulta la API por defecto y actualiza la operación cada 5 s;
  la simulación local se activa explícitamente con `?sim=1`.
- Guía de conexión física, contrato v3, envío, reintentos y consultas desde las
  estaciones:
  [`docs/integracion/guia-api-e5.md`](docs/integracion/guia-api-e5.md).
- Pasos detallados de configuración del router y la Raspberry Pi:
  [`docs/plan/plan-conexiones.md`](docs/plan/plan-conexiones.md).
- Pronóstico de frutas/hora y porcentaje de rechazo preparado con evaluación
  temporal. **No se ha entrenado un modelo de producción**: el repositorio no
  tiene historial real de E5. El entrenamiento fallará explícitamente hasta
  tener al menos 24 horas históricas clasificadas.
- SQLite en modo WAL, volumen persistente de Docker, checkpoints y respaldo
  consistente por comando. No hay purga automática de lecturas.

Los repositorios de E1–E6 aún no están completamente alineados con v3. La guía
indica los cambios necesarios; no se modificaron esos repositorios en esta rama.

## API v3

| Método | Ruta | Uso |
|---|---|---|
| GET | `/` | Dashboard estático |
| GET | `/docs` | Especificación interactiva OpenAPI |
| POST | `/api/v1/ingest/e1`, `/e2`, `/e3`, `/e4`, `/e6` | Ingresar una lectura |
| GET | `/api/v1/lotes` | Lotes y cantidad de mandarinas |
| POST | `/api/v1/lotes` | Finalizar el lote activo (y pedir su análisis de IA) e iniciar otro con ID automático |
| POST | `/api/v1/lotes/{id_lote}/finalizar` | Finalizar un lote y pedir su análisis de IA (`202`) |
| GET | `/api/v1/lotes/{id_lote}/prediccion` | Estado y resultado del análisis de IA de un lote |
| GET | `/api/v1/lotes/{id_lote}/frutas?limit=20` | Mandarinas recientes (1–100) |
| GET | `/api/v1/frutas/{id_fruta}` | Trazabilidad E1–E4, salida y alertas |
| GET | `/api/v1/metricas?lote={id_lote}` | Métricas generales o filtradas por lote; el rechazo incluye las descartadas por E2 |
| GET | `/api/v1/alertas?activas=true` | Alertas activas; `false` incluye resueltas |
| PATCH | `/api/v1/alertas/{id_alerta}` | Resolver una alerta |
| GET | `/api/v1/estaciones/estado` | Señal de estaciones y estado de E6 |
| GET | `/api/v1/sistema` | CPU, RAM, temperatura y espacio del disco |
| GET | `/api/v1/eventos` | Avisos en vivo (SSE) cuando cambian datos del dashboard; el latido de E6 no avisa |
| POST | `/api/v1/diagnostico/e6` | Latido del Arduino de E6, enviado por `tools/lector_e6.py` cada 1 s |
| GET | `/api/v1/diagnostico/e6` | Conexión, salud, último latido y eventos del Arduino de E6 |
| GET | `/api/v1/diagnostico/e6/historial?minutos=10` | Serie del LDR y la tensión de E6 (1 s hasta 10 min; 10 s hasta 24 h) |
| POST | `/api/v1/sistema/reiniciar` | Borrar los datos de producción y fotos con confirmación |
| POST | `/api/v1/ingest/e1/imagen` | Cargar una imagen E1 por multipart después de la lectura JSON |
| POST | `/api/v1/ingest/e1/error` | Informar un error de E1 (cámara, captura incompleta o con error, entrega fallida) |
| GET | `/api/v1/errores?estacion=E1` | Errores informados por las estaciones |
| GET | `/api/v1/imagenes-e1` y `/api/v1/imagenes-e1/{id_imagen}` | Listar y descargar imágenes E1 |
| GET | `/api/v1/sistema/comunicaciones` | Últimos cinco POST de ingesta; historial en memoria |
| GET | `/api/v1/predicciones` | Último análisis de IA: pronóstico del próximo lote, clasificador por mandarina y exactitud en vivo |

Una ingesta válida responde `201` e incluye `lectura_id` y `duplicado`. Si se
reenvía exactamente el mismo payload, responde `201` con `duplicado: true`.
Mensajes inválidos reciben `422`; un `id_fruta` asociado a otro lote recibe
`409`. Reintentar el mismo JSON sin cambiar su timestamp permite deduplicarlo.
La interfaz asigna automáticamente el lote activo a cada ingesta y foto,
reemplazando el `id_lote` enviado por la estación. Sin lote activo, las ingestas
responden `409`; inicia uno desde el panel de producción.

El reinicio solicita confirmación y borra todos los lotes, mandarinas, lecturas,
alertas, eventos de cinta y archivos de fotos. Conserva configuración y modelo
de pronóstico; detén las estaciones antes de usarlo.

## Contratos de las estaciones

Todos los mensajes requieren `id_lote`, `timestamp` ISO 8601 con zona horaria y
`estacion` correspondiente a la ruta. E1–E4 incluyen `id_fruta` y un objeto
`datos`; E6 informa `estado_cinta`, opcionalmente `id_fruta_en_cinta` y la
lectura cruda `lectura_ldr` (0–1023) cuando la envía el lector USB.

Ejemplo E3:

```json
{
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "estacion": "E3",
  "timestamp": "2026-11-25T10:15:41Z",
  "datos": {
    "diametro_mm": 64,
    "tamano": "mediano"
  }
}
```

E5 guarda `tamano` como lo informa E3; no vuelve a clasificar el diámetro. Los
cortes 60/70 mm siguen pendientes de confirmación entre E3 y E5. Ver ejemplos
completos y el mapeo de los repositorios actuales en la
[guía de integración](docs/integracion/guia-api-e5.md).

## Base de datos y Raspberry Pi

La aplicación crea tablas al iniciar. SQLite es el valor por defecto y utiliza
WAL, claves foráneas, `synchronous=NORMAL`, espera de bloqueo de 5 s y
autocheckpoint WAL. Compose persiste `e5.db` en el volumen `e5_datos`; PostgreSQL
sigue disponible configurando `DATABASE_URL`.

Para una Pi de 32 GB:

- El endpoint `/api/v1/sistema` informa uso total del volumen y
  `almacenamiento_alerta` se activa al llegar a 80 %.
- No borrar lecturas automáticamente: `lectura` conserva el payload crudo.
- Respaldar regularmente a un disco/servidor distinto de la tarjeta o volumen
  de la Pi y verificar los respaldos:

```powershell
python tools/backup_db.py --destino D:\respaldos\e5
```

El comando usa la API de respaldo de SQLite y comprueba `integrity_check`; no
copia manualmente el archivo WAL. Configura una tarea programada y una política
de rotación **en el destino externo** según el espacio disponible. En la Pi,
monta el disco externo, configura `BACKUP_DIR=/mnt/e5-respaldo` en `.env` y
ejecuta:

```bash
docker compose -f docker-compose.yml exec backend \
  python tools/backup_db.py --destino /backups
```

> **Base v2 existente:** `create_all` no transforma tablas antiguas. Antes de
> desplegar sobre una base v2, respáldala y planifica una migración/exportación;
> no reutilices una base de producción antigua directamente con los modelos v3.

## Acceso de red

La API no tiene autenticación. No publicar el puerto a Internet ni configurar
port-forwarding en el router. En la Pi, enlazar el puerto Docker solo a la
interfaz LAN y limitarlo con el firewall a la subred de las estaciones. CORS
solo se aplica a navegadores; no autentica clientes HTTP.

En `.env` de la Pi, `API_BIND_ADDRESS` debe ser `0.0.0.0` para que las otras
estaciones accedan a la Pi (en `http://192.168.0.10:8000`); el valor de
desarrollo de ejemplo es `127.0.0.1`. No usar `192.168.0.10`: si Docker arranca
antes de que la Pi reciba esa IP, el contenedor no levanta tras un reinicio.
`CORS_ORIGINS` se puede ajustar para los orígenes web autorizados.

## Ejecución

### Desarrollo

```powershell
Copy-Item .env.example .env
# Dejar API_BIND_ADDRESS=127.0.0.1 para desarrollo local
docker compose up --build
```

La API queda en `http://localhost:8000` y `http://localhost:8000/docs`. Compose
aplica `docker-compose.override.yml` para recarga en caliente.

### Raspberry Pi

Editar `.env` y fijar `API_BIND_ADDRESS=0.0.0.0`, luego iniciar solo el
Compose base, sin recarga:

```bash
docker compose -f docker-compose.yml up -d --build
docker compose -f docker-compose.yml ps
```

No se ha validado este despliegue en hardware real.

### Sin Docker

Requiere Python 3.11:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Dashboard

Abre `http://localhost:8000/`. Por defecto, la pantalla consulta la API real
cada 5 segundos y muestra el lote más reciente, con una mandarina por registro.
Puedes cambiar el origen o seleccionar un lote:

- `http://localhost:8000/?api=http://192.168.0.10:8000` para otra instancia.
- `http://localhost:8000/?lote=LOTE-2026-11-A` para fijar el lote.
- `http://localhost:8000/?mock=1` para usar los ejemplos estáticos de desarrollo.
- `http://localhost:8000/?sim=1` para volver a la simulación local como plan B.

Los errores de conexión se muestran en la cabecera; los datos del sistema se
consultan en `/api/v1/sistema` y las tarjetas de estación se actualizan con las
lecturas v3.

## Pruebas y simulador

```powershell
pip install -r requirements-dev.txt
pytest -q
python tools/simulador.py --dry-run --frutas 2
python tools/simulador.py --frutas 20 --velocidad 2
python tools/simulador.py --rangos 60,70 --baja-confianza
```

El simulador genera una mandarina por mensaje. `--duplicados` comprueba
idempotencia; `--falla-cinta` genera eventos E6; `--sin-e3` simula la falta de
señal de E3.

## IA predictiva por lote

La IA corre cuando termina un lote, no durante la producción. Al finalizar un
lote (botón "Finalizar lote y analizar" o al iniciar otro), E5 espera a que sus
mandarinas en proceso salgan por E4; las que llevan 60 s sin lecturas se
informan como incompletas. Luego analiza los lotes terminados:

- **Pronóstico del próximo lote** (suavizado exponencial): rechazo, ritmo,
  mezcla de tamaños y categorías y defectos probables, con un rango según el
  error del método en lotes anteriores. Requiere 2 lotes de 5 o más mandarinas.
- **Clasificador por mandarina** (Naive Bayes): predice la categoría de E4 con
  los datos de E2 y E3 de las mandarinas nuevas. Requiere 30 mandarinas.

No hay que entrenar nada a mano ni se instalan dependencias. Los umbrales están
en `app/config.py` y el detalle en
[`docs/plan/plan-ia-predictiva.md`](docs/plan/plan-ia-predictiva.md). Con datos
del simulador los resultados no dicen nada de la línea real.
