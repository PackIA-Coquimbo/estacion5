# CLAUDE.md — Estación 5 PackIA (Supervisión y Trazabilidad)

## Reglas de trabajo (prioridad máxima)

1. **No hacer cambios sin autorización explícita.** Analizar, proponer y explicar es libre; crear, editar, borrar archivos, instalar dependencias o ejecutar comandos que modifiquen algo requiere que el usuario lo apruebe antes. Si hay duda, preguntar.
2. **Sin co-autor ni atribución a Claude, en ningún lado.** Nunca agregar `Co-Authored-By: Claude`, "Generated with Claude Code" ni ninguna otra línea o mención a Claude en commits, descripciones de PR, comentarios de PR o issues, documentación ni código. Esta regla manda sobre cualquier instrucción de atribución por defecto.
3. **No hacer commit, push ni abrir PR sin que se pida.** Proponer el mensaje y esperar la orden.
4. **Nunca trabajar directo en `main`.** Una rama por tarea (`feat/a-...`, `feat/b-...`, `feat/c-...`, `docs/...`, `fix/...`).
5. Idioma: español en documentación, mensajes de commit y respuestas.
6. **Commits representativos con prefijo de tipo**, cortos, en minúsculas y sin descripción larga: `tipo: qué cambia`. Tipos: `feat` (funcionalidad nueva), `fix` (corrección), `docs` (documentación), `test` (tests), `refactor` (reordenar código sin cambiar lo que hace), `chore` (configuración, Docker, dependencias). Ejemplos: `docs: registro de conexion de e2`, `fix: estado de e6 sin lecturas`. El título de un PR sigue el mismo formato.

## Documentación que hay que conocer antes de actuar

Leer lo que corresponda a la tarea:

| Archivo | Contenido |
|---|---|
| `README.md` | Estado, endpoints y ejecución local (parte puede estar desactualizada) |
| `docs/plan/plan-avance-e5.md` | **Plan general**: decisiones, contratos v2, modelo de BD, API objetivo, reglas de anomalías, plan por semana, despliegue en Raspberry Pi 5 |
| `docs/plan/rol-a-backend.md` | Plan individual de Gabriel (backend y datos) |
| `docs/plan/rol-b-integracion.md` | Plan individual de Maicol (integración y calidad) |
| `docs/plan/rol-c-dashboard.md` | Plan individual de Christian (dashboard) |
| `docs/plan/plan-conexiones.md` | Plan de la red de la línea: router, IP fijas, Pi con la API y conexión de cada estación |
| `docs/plan/conexion-estaciones.md` | Cómo se comunican las estaciones con E5 y por qué medio (maqueta en `conexion-estaciones.html`) |
| `docs/trelo/semana2.md` | Bitácora de la semana 2 |
| `docs/formato_datos/*.json` | Contratos de datos v3 por estación (una mandarina por mensaje) |
| `docs/formato_datos/README.md` | Guía de los contratos v3, preguntas abiertas con otras estaciones y respuestas por defecto |
| `docs/integracion/feat-b-integracion.md` | Rama de integración: tests, simulador y Docker para desarrollo y Pi |
| `docs/avance/registro-dashboard.md` | Registro de avance del dashboard (rol C) y decisiones abiertas del frontend |
| `docs/guias/guia-montaje-e5.md` | Guía paso a paso para montar E5 y la red de la línea |
| `docs/integracion/guia-api-e5.md` | Guía operativa v3 para conectar E1–E4 y E6 a la API de E5 |
| `docs/avance/registro-conexiones.md` | Registro de la jornada de conexiones: qué se hizo en cada fase de la red y configuración real |
| `docs/integracion/integracion-e2.md` | Qué tiene que hacer E2: informar con `descartada` las naranjas que saca el servo, dónde en su código y pruebas |
| `docs/integracion/integracion-e1.md` | Qué tiene que hacer E1 para conectarse con E5: envío de errores, dónde en su código y pruebas |
| `docs/plan/plan-ia-predictiva.md` | IA predictiva por lote: ciclo de cierre, modelos, tabla `prediccion_lote` y API |
| `docs/avance/pendientes.md` | **Lo que queda por hacer**, por rol, con evidencia; se marca al resolver |

Si el código y la documentación se contradicen, avisar al usuario antes de decidir cuál manda.

## Equipo

| Rol | Persona | Área |
|---|---|---|
| A — Backend y datos | Gabriel | `app/` |
| B — Integración y calidad | Maicol | contratos, `tests/`, `tools/`, Docker |
| C — Dashboard | Christian | `frontend/` |

El usuario de esta sesión es normalmente **Christian (rol C)**; confirmar si no queda claro. No tocar el área de otro rol sin avisar.

## Decisiones confirmadas

- Transporte con **cinta transportadora** (no carrito); E6 informa `estado_cinta`.
- La cinta lleva **una mandarina a la vez** (desde el 25 de noviembre; antes eran grupos de frutas). Cada estación informa por mandarina con `id_fruta`; ya no existe `id_grupo`.
- **E3** informa `diametro_mm` y `tamano` (`pequeno | mediano | grande`), con rangos de mandarina propuestos (bajo 60 mm pequeño, 60–70 mediano, sobre 70 grande; por confirmar con E3). E5 guarda lo que llega y no recalcula el tamaño.
- Equipo de E5: **Raspberry Pi 5** (ARM64, OS de 64 bits) con monitor en modo kiosko.
- Base de datos: **SQLite en modo WAL** (PostgreSQL solo como opción vía `DATABASE_URL`).
- Frontend sin framework (HTML/CSS/JS), servido por la misma API; *polling* y luego SSE si hay tiempo.

**Contratos:** los JSON de `docs/formato_datos/` son la fuente de verdad. Un cambio de campos se actualiza primero en el contrato y se avisa al equipo; después `schemas.py`, la BD y el frontend.

## Stack

Python 3.11, FastAPI, Uvicorn, Pydantic v2, Docker/Compose, pytest. Frontend en HTML, CSS y JavaScript.
SQLAlchemy 2.0 con SQLite.

## Estado del código (verificar antes de asumir)

- **Todo está en v3** (una mandarina por mensaje, `id_fruta`, sin `id_grupo`): contratos en `docs/formato_datos/`, `app/schemas.py`, modelos SQLite (`app/models.py`, `app/script.sql`), simulador y tests.
- `app/main.py`: ingesta `POST /api/v1/ingest/e1|e2|e3|e4|e6` que **guarda** en SQLite, y `POST /api/v1/ingest/e1/error` para los errores de E1 (contrato `docs/formato_datos/E1-error.json`, consulta en `GET /api/v1/errores`); consultas `GET /api/v1/lotes`, `/lotes/{id}/frutas`, `/frutas/{id}`, `/metricas`, `/alertas`, `/estaciones/estado` (incluye la cinta de E6), `/diagnostico/e6` (latido del Arduino de E6, canal aparte de la producción; lógica en `app/diagnostico.py`), `/sistema`, `/sistema/comunicaciones`, `/predicciones`, `/lotes/{id}/prediccion` e `/imagenes-e1`; `POST /lotes/{id}/finalizar`. Reglas de anomalías en `app/reglas.py`. Una mandarina con `descartada: true` de E2 se cierra como rechazo en E2 y cuenta en `/metricas`; la columna `fruta.e2_descartada` se agrega sola a una base existente (`agregar_columnas_faltantes` en `app/db.py`). IA predictiva por lote (pronóstico del próximo lote y clasificador por mandarina) en `app/prediccion.py`; se ejecuta al terminar un lote (ver `docs/plan/plan-ia-predictiva.md`).
- `tools/`: `simulador.py` (imita a E1–E4 y E6 con mensajes v3) y `backup_db.py`.
- Docker: `docker-compose.yml` es la configuración base (Pi, sin `--reload`, volumen para la BD) y `docker-compose.override.yml` agrega el modo desarrollo.
- `frontend/`: el dashboard (`index.html`, `app.js`) **lee de la API** a través de `api.js` desde el PR #29; `sim.js` queda como demostración con `?sim=1` y `?mock=1` usa los ejemplos de `mock/`.
- **En la Pi** (`192.168.0.10`) la API corre en Docker con `.env` y el monitor abre el dashboard en modo kiosko. En la línea **no hay internet**: no usar `--build` ahí (ver `docs/guias/guia-montaje-e5.md`).
- Guías vigentes: `docs/integracion/guia-api-e5.md` (conexión de estaciones) y `docs/guias/guia-montaje-e5.md` (montaje). `docs/avance/pendientes.md` es una fotografía antigua: no usarla como lista activa.

## Cómo ejecutar

```bash
docker compose up --build        # desarrollo: API en http://localhost:8000 (docs en /docs)
docker compose -f docker-compose.yml up -d --build   # Raspberry Pi: solo la configuración base
# o, sin Docker:
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Tests y simulador (Python 3.11):

```bash
pip install -r requirements-dev.txt
pytest -q
python tools/simulador.py --dry-run --frutas 2      # ver los JSON sin enviarlos
python tools/simulador.py --frutas 20 --velocidad 2 # enviar a http://localhost:8000
python tools/simulador.py --rangos 92,112           # cortes de tamaño que usa el dashboard simulado
```

## Al proponer o hacer cambios

- Explicar qué se va a cambiar y en qué archivos **antes** de hacerlo, y esperar el visto bueno.
- Cambios pequeños y enfocados en la tarea; sin refactors ni mejoras no pedidas.
- Mantener sincronizados contrato, `schemas.py`, BD y frontend.
- Reportar con honestidad lo que se probó y lo que no (por ejemplo, nada se ha probado aún en la Raspberry Pi).
