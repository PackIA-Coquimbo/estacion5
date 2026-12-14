# Pendientes del equipo — Estación 5

**Corte:** 2 de diciembre de 2026 · **Base revisada:** `main` con la integración v3 y el avance de conexiones hasta el 27/11

> Lista de lo que queda por hacer, por rol, con la evidencia de cada punto. Al resolver uno, márcalo `[x]` y anota el PR o la rama. Los planes completos están en `docs/plan/`.

> **Aviso de vigencia (2 de diciembre de 2026):** este archivo conserva una
> fotografía antigua del trabajo y varias tareas v2 que ya no representan el
> estado actual del código. No usar sus checkboxes de backend v2 como lista
> activa. El contrato vigente es v3 en
> [`../formato_datos/README.md`](../formato_datos/README.md); la guía actual de
> conexión y API está en
> [`../integracion/guia-api-e5.md`](../integracion/guia-api-e5.md). El estado
> físico más reciente de la Pi se registra en
> [`registro-conexiones.md`](registro-conexiones.md).

## Actualización — 2 de diciembre de 2026

La rama `feat/e5-api-v3-integracion` migró schemas, modelos SQLite, rutas,
métricas, reglas, simulador y tests a los contratos v3 por mandarina. El
dashboard también consulta la API v3 en la rama `feat/c-conectar-api`; conserva
`?sim=1` como respaldo. Las rutas de grupos de las secciones históricas
siguientes ya no son la API vigente. La guía para adaptar E1–E6 está en
[`docs/integracion/guia-api-e5.md`](../integracion/guia-api-e5.md).

Pendiente: validar los cambios con los equipos de E1–E6, desplegar y probar en
Raspberry Pi (la microSD anterior falló), y entrenar el pronóstico con al menos
24 horas de historial real de E5. No se encontró una base SQLite v2 en este
checkout y no se incluye migración automática de bases existentes.

---

## 1. Estado en 30 segundos

| Área | Estado |
|---|---|
| Backend (A, Gabriel) | Migrado a **contratos v3** por mandarina (PR #21): schemas, modelos SQLite, rutas, métricas, reglas, simulador y tests; además pronóstico y respaldo SQLite. Falta validar con E1–E6 y probar en la Pi. |
| Integración (B, Maicol) | Simulador, tests y Docker hechos desde el 13 de noviembre. Sin avances nuevos; quedan la coordinación con otras estaciones y la prueba en la Pi. |
| Dashboard (C, Christian) | Conectado a la API v3 desde `feat/c-conectar-api`: consulta lote, mandarinas, métricas, alertas, estado de estaciones y sistema cada 5 s; `?sim=1` queda como respaldo. Falta validar en la Pi/monitor y con datos de las estaciones reales. |
| Red de la línea | Fase 1 (router) lista (rehecha el 25/11). Consultar `docs/avance/registro-conexiones.md` para el estado físico vigente de la Pi y validar allí la fase 2 antes de usar este pendiente histórico como estado actual. |

## 1b. Cambio a una mandarina por pasada (contratos v3) — 25 de noviembre

**Requerimiento vigente:** la cinta lleva **una sola mandarina a la vez**. Los contratos v3 (`docs/formato_datos/`) usan un mensaje por mandarina y por estación, `id_fruta` en vez de `id_grupo` y resultados dentro de `datos`. Backend, simulador y tests se migraron en PR #21; el dashboard se conecta a esos endpoints en la rama `feat/c-conectar-api`. Las secciones v2 posteriores son antecedentes y no describen la API vigente.

**Gabriel (A):**
- [ ] `app/schemas.py`: `E1Payload`…`E4Payload` con `id_fruta` y `datos` (sin `id_grupo` ni `frutas[]`). E1 sin `frutas_detectadas`. E6 con `id_fruta_en_cinta`.
- [ ] `app/models.py`: unir `Grupo` y `Fruta` en una sola tabla `fruta` (clave `id_fruta`, con `id_lote`, campos de E1, estado, ingreso y salida). `Lectura` y `Alerta` con `id_fruta` en vez de `id_grupo`. Actualizar `app/script.sql`.
- [ ] `app/main.py`: cierre por mandarina al llegar E4; `GET /api/v1/lotes/{id}/frutas` y `GET /api/v1/frutas/{id}` en vez de las rutas de grupos; `/metricas` en mandarinas (del turno y de la última hora); estado de E6 con `id_fruta_en_cinta`.
- [ ] `app/reglas.py`: quitar la regla de "tamaños irregulares en el grupo" (15 mm). El mínimo de tamaño pasa a mandarina (sugerido: alerta bajo 55 mm).

**Maicol (B):**
- [ ] `tools/simulador.py`: una mandarina por pasada (`M-0001`, …), mensajes v3, diámetros de 50 a 80 mm y `--rangos 60,70` por defecto.
- [ ] `tests/`: migrar `test_contratos.py` (formato v3, ejemplo 64 mm → mediano) y los tests que usan grupos (`test_ingesta.py`, `test_persistencia.py`, `test_consultas.py`, `test_cierre_grupo.py`, `test_reglas.py`, `conftest.py`).
- [ ] Enviar el formato v3 a E1–E4 y E6 (mensaje listo en `docs/formato_datos/README.md`) y confirmar con E3 los rangos de 60 y 70 mm.

## 2. Gabriel (A) — Backend

Encontrado al levantar la API con Python 3.11 y alimentarla con `tools/simulador.py` (8 grupos, todos los mensajes respondieron `201`).

- [ ] **Los grupos nunca se cierran.** Todo grupo queda con `estado = "en_proceso"` y `salida = null`, aunque haya pasado por E4: el modelo los crea así (`app/models.py`, campos `estado` y `salida`) y ninguna parte de `app/main.py` los cambia. Sin esto no funcionan el historial ni los estados Aprobado / Con anomalía / Con rechazo. **Prioridad alta.**
- [ ] **El estado de la cinta (E6) no se puede consultar.** Se guarda en `EventoCinta`, pero ninguna ruta `GET` lo devuelve. `GET /api/v1/estaciones/estado` solo trae `estacion`, `estado`, `ultima_lectura` y `segundos_desde_lectura`. El aviso de "cinta detenida" del dashboard lo necesita. **Prioridad alta.**
- [ ] **Detalle por fruta en la lista de grupos.** `GET /api/v1/lotes/{id}/grupos` no trae las frutas (categoría, tamaño, diámetro), el diámetro medio ni la uniformidad, que usa la tabla "Últimos grupos". **Prioridad alta.**
- [x] **Los tests escriben en el archivo real `./e5.db`** en vez de una base de datos en memoria, como pedía el plan. Revisar `tests/conftest.py` (también es área de Maicol). → Resuelto por Maicol en `tests/conftest.py` (rama `feat/b-test-persistencia`, PR pendiente).
- [ ] Datos menores que espera el dashboard: grupos del turno y de la última hora en `/metricas`; grupo actual y severidad de la última lectura por estación; alertas de un grupo en `/grupos/{id}`.
- [ ] Descripción del PR #13 (está vacía): qué se hizo y cómo probarlo.
- [ ] Opcional (se recorta primero): `GET /api/v1/stream` con SSE.

## 3. Maicol (B) — Integración

- [ ] Enviar los contratos v2 a E1–E4 y E6 y cerrar las preguntas abiertas (`docs/formato_datos/README.md`): quién asigna `id_grupo` e `id_fruta`, **rangos de diámetro de E3**, lista de defectos de E2 y frecuencia de E6.
- [x] Tests de comportamiento ahora que existe la persistencia: duplicados sin filas nuevas, mensajes en desorden, consultas y reglas. → `tests/test_persistencia.py`, `tests/test_consultas.py`, `tests/test_reglas.py` (rama `feat/b-test-persistencia`, PR pendiente).
- [x] Usar una base de datos en memoria en `tests/conftest.py` (ver sección 2). → SQLite en memoria con `StaticPool`, `get_db` sobrescrito y lifespan sin el engine real (rama `feat/b-test-persistencia`, PR pendiente).
- [ ] Probar `docker compose -f docker-compose.yml up -d --build` **en la Pi** (fase 2 de conexiones).
- [ ] Bitácora `docs/trelo/semana3.md`.
- [ ] Primera prueba real con E4 y E6 → `docs/integracion/semana5.md`.

## 4. Christian (C) — Dashboard

- [x] Conectar la pantalla a las respuestas reales v3 en `feat/c-conectar-api`: `api.js` consulta la API y `app.js` actualiza la pantalla por polling cada 5 s; `?sim=1` conserva el simulador como plan B. También se puede elegir lote con `?lote=` y usar fixtures con `?mock=1`.
- [x] Mostrar el estado real de E1–E6, alertas, métricas, trazabilidad resumida por mandarina y datos disponibles de la Pi (`/api/v1/sistema`). Si una respuesta no existe, la pantalla indica que no hay datos; si falla la API, informa el error sin sustituirlo por datos simulados.
- [ ] Probar con datos reales de E1–E6 y validar el polling, la cinta detenida y la visualización en Raspberry Pi/monitor.
- [ ] Script de kiosko con arranque automático y prueba en el monitor real (fase 7 de conexiones).
- [ ] El API no informa duraciones por estación; el panel de tiempos queda explícitamente como no disponible hasta que exista ese dato.

## 5. Red de la línea (todos)

Detalle en `docs/avance/registro-conexiones.md` y pasos en `docs/plan/plan-conexiones.md`.

- [x] Fase 1 — Router configurado y respaldado.
- [x] **Fase 2 — Pi con la API**: lista el 2/12 con una microSD nueva (Docker, API en `192.168.0.10:8000`, prueba de reinicio).
- [ ] Fase 3 — Prueba de red con el simulador.
- [ ] Fase 4 — Conectar las estaciones reales.
- [ ] Fase 5 — Switch · Fase 6 — Tubos PVC · Fase 7 — Ensayo general.

**Material que falta:** cables de red (uno por estación) y switch de 8 puertos. Opcional: una microSD de respaldo o un SSD por USB para la Pi.

**Corrección hecha:** `docs/plan/conexion-estaciones.md` ya usa `192.168.0.10` (antes `192.168.10.10`).

## 6. Decisiones abiertas del equipo

| Decisión | Quién |
|---|---|
| Rangos de tamaño de E3 para mandarina. Propuesta v3 (contrato y dashboard): bajo 60 mm pequeño, 60–70 mediano, sobre 70 grande. Falta que E3 los confirme y que el simulador los adopte (hoy 35/45 mm). | Maicol con E3 |
| ¿El dashboard se adapta a la API tal como está, o la API cambia a la forma de `frontend/mock/`? Propuesta: el dashboard adapta los nombres en `api.js` y la API agrega solo los datos que faltan (sección 2). | Gabriel y Christian |
| Orientación del monitor en la demo (vertical u horizontal). | Todos |
