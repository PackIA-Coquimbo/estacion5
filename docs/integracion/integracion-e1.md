# E1 — Qué tiene que hacer para conectarse con E5

Guía para el equipo de la Estación 1 (recepción y captura). Resume lo que E1 ya
envía a E5, lo que falta y cómo probarlo. Basada en la revisión del repo
[`estacion1`](https://github.com/PackIA-Coquimbo/estacion1) del 15 de diciembre
de 2026 (`main`, commit `5778ac7`). E5 no modifica código de E1: esta guía dice
**qué** enviar; cómo integrarlo en su programa lo decide el equipo de E1.

## 1. Resumen

| # | Tarea | Estado |
|---|---|---|
| 1 | Enviar a E5 cada captura completa (`POST /api/v1/ingest/e1`) y su imagen (`/ingest/e1/imagen`) | ✅ Ya existe en `src/send_e5.py` |
| 2 | Enviar a E5 los **errores**: cámaras que no abren, capturas incompletas o con error, entregas fallidas (`POST /api/v1/ingest/e1/error`) | ⏳ **Falta** (sección 3) |
| 3 | Conectar el notebook de E1 a la red de la línea (IP `192.168.0.11`) y comprobar que llega a E5 | ⏳ Falta (sección 5) |
| 4 | Probar juntos los envíos con el dashboard abierto | ⏳ Falta (sección 5) |

**Por qué hace falta el punto 2:** `src/send_e5.py` solo toma las capturas
`READY` y las envía siempre como válidas (`validez_imagen: true`,
`estado_captura: "aceptada"`). Cuando algo falla, a E5 no le llega nada y el
operador no se entera desde el dashboard.

## 2. Lo que ya funciona (no cambiar)

- `src/send_e5.py` envía el JSON v3 de cada captura completa y después su
  imagen, con reintentos y sin duplicar (comprobantes en `.e5_receipts`).
- E5 reemplaza el `id_lote` que envía E1 por el **lote activo** del dashboard.
  Si no hay lote activo, E5 responde `409` y `send_e5.py --watch` reintenta.
  El operador debe iniciar un lote antes de producir.
- Contrato de la lectura: [`docs/formato_datos/E1.json`](../formato_datos/E1.json).

## 3. Enviar los errores a E5

### 3.1 La ruta

`POST http://192.168.0.10:8000/api/v1/ingest/e1/error`, con JSON. Contrato:
[`docs/formato_datos/E1-error.json`](../formato_datos/E1-error.json) y la
sección [Errores de E1](../formato_datos/README.md#errores-de-e1).

| Campo | Obligatorio | Qué poner |
|---|---|---|
| `estacion` | sí | `"E1"` |
| `timestamp` | sí | Cuándo ocurrió, ISO 8601 **con zona horaria**: `datetime.now(timezone.utc).isoformat()` |
| `tipo` | sí | Uno de la tabla de 3.2 |
| `mensaje` | sí | Lo que leerá el operador, de 1 a 300 caracteres, en español y concreto: qué cámara, qué pasó |
| `severidad` | no | `info`, `alerta` (por defecto) o `falla` |
| `id_fruta` | no | La mandarina afectada; `null` si el error no es de una mandarina |
| `id_lote` | no | Opcional: E5 usa el lote de la mandarina o el activo |
| `detalle` | no | Objeto libre, hasta 4 KiB en JSON, con lo que sirva para diagnosticar |

### 3.2 Cuándo enviar cada tipo

| Situación | Dónde ocurre en el código de E1 | `tipo` | `severidad` | `id_fruta` | `detalle` sugerido |
|---|---|---|---|---|---|
| Una cámara no abre, entrega fotogramas negros o no da la resolución | `src/camera_bringup.py`, `bring_up()`: un `CameraStatus` con `usable` en falso | `camara_no_disponible` | `falla` | `null` | nombre e índice de la cámara, `error`, resolución usada |
| La captura queda `INCOMPLETE` (faltan vistas o se excede el plazo) | `src/cycle_output.py`, cuando el manifiesto queda con `capture_status: "INCOMPLETE"` | `captura_incompleta` | `alerta` | el `id_fruta` de la captura | `id_captura`, `missing_cameras`, `rejection_reasons` |
| La captura termina en `ERROR` | `src/timed_capture.py`, donde el ciclo pasa a `state = 'ERROR'` | `captura_error` | `falla` | el de la captura, si ya tiene | `id_captura`, el texto de la excepción |
| La entrega a E2 queda en revisión | `src/grouped_e2.py`, `update_delivery(manifest, 'needs_review')` | `entrega_fallida` | `alerta` | el de la captura | `last_error` |
| Cualquier otro problema que el operador deba ver | — | `otro` | `alerta` | opcional | lo que sirva |

Ejemplo de `mensaje` para cada caso:

- `"La cámara cam3 abre pero entrega fotogramas negros (brillo 2,1)"`
- `"La cámara cam2 no entregó una vista válida antes del plazo"`
- `"El ciclo de captura de M-0042 terminó con error: <excepción>"`
- `"E2 no confirmó la entrega de M-0042; quedó en revisión"`

### 3.3 Código de ejemplo

Misma forma que `post_json` de `src/send_e5.py`:

```python
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen


def post_error(base_url, error, timeout=3.):
    data = json.dumps(error, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    request = Request(base_url.rstrip('/') + '/api/v1/ingest/e1/error', data=data,
                      headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=timeout) as response:
        return response.status, json.load(response)


error = {
    'estacion': 'E1',
    'timestamp': datetime.now(timezone.utc).isoformat(),
    'tipo': 'captura_incompleta',
    'severidad': 'alerta',
    'id_fruta': 'M-0042',
    'mensaje': 'La cámara cam2 no entregó una vista válida antes del plazo',
    'detalle': {'id_captura': 'cap-000123', 'missing_cameras': ['cam2'],
                'rejection_reasons': {'cam2': {'plazo_excedido': 1}}},
}
status, respuesta = post_error('http://192.168.0.10:8000', error)
```

### 3.4 Recomendaciones

- **No bloquear la captura.** Si E5 no responde, el ciclo no debe esperar. Una
  forma que calza con lo que ya hace E1: guardar cada error como JSON en una
  carpeta de salida y que el emisor (`send_e5.py --watch`) los envíe y borre
  al recibir `201`, igual que las capturas.
- **Fijar el `timestamp` al crear el error, no al enviarlo.** Así un
  reintento es exactamente el mismo mensaje y E5 responde `duplicado: true`
  en vez de guardarlo dos veces.
- **No repetir el mismo error en cada ciclo.** Una cámara caída se informa
  al detectarla y de nuevo solo si cambia el motivo o, como mucho, una vez
  por minuto. E5 muestra una sola alerta activa por tipo y mandarina, pero
  guarda cada envío.
- **Sin datos privados en `detalle`:** nada de contraseñas, rutas de red con
  credenciales ni imágenes (la imagen va por `/ingest/e1/imagen`).

### 3.5 Respuestas de E5

| Código | Significa | Qué hacer |
|---|---|---|
| `201` con `alerta: true` | Guardado y visible como alerta en el dashboard | Borrar de la cola |
| `201` con `alerta: false` | Guardado, pero no había lote activo: no aparece como alerta | Borrar de la cola |
| `201` con `duplicado: true` | Ya se había recibido ese mismo mensaje | Borrar de la cola |
| `422` | Un campo no cumple el contrato; el cuerpo dice cuál | Corregir el mensaje; reintentarlo igual no sirve |
| `404` | La API de la Pi es anterior a esta ruta | Avisar a E5 para que actualice la Pi |
| Sin respuesta o error de red | E5 caída o sin red | Mantener en la cola y reintentar |

Los errores que llegaron se consultan en
`GET http://192.168.0.10:8000/api/v1/errores?estacion=E1`.

## 4. Lo que ve el operador

- **Centro de alertas del dashboard:** cada error con lote activo aparece como
  alerta de E1, con el texto `"<Tipo>: <mensaje>"` y la prioridad de la
  `severidad` (`falla` = crítica).
- **Trazabilidad de la mandarina:** si el error trae `id_fruta` de una
  mandarina ya registrada, la alerta también aparece en su detalle. Si E4 la
  clasifica después, la mandarina termina como anomalía.
- **Al resolver la alerta** en el dashboard, un error nuevo del mismo tipo
  vuelve a crear una alerta.

## 5. Pruebas

### 5.1 Sin la línea (en el notebook de E1)

1. Levantar E5 localmente desde el repo de E5: `docker compose up --build`
   (API en `http://localhost:8000`).
2. Abrir `http://localhost:8000` e iniciar un lote en **Sistema y
   diagnóstico › Administración de producción**.
3. Enviar el ejemplo de 3.3 con `base_url = 'http://localhost:8000'`: debe
   responder `201` con `alerta: true`, y la alerta aparece en el **Centro de
   alertas**.

### 5.2 En la línea

| # | Prueba | Resultado esperado |
|---|---|---|
| 1 | Notebook conectado al switch con la IP `192.168.0.11`; `python -m src.verificar_red --host 192.168.0.10:8000` | El host responde |
| 2 | Enviar una captura completa con `send_e5.py` | `201`; la mandarina aparece en Trazabilidad |
| 3 | Desconectar una cámara y arrancar la estación | Alerta crítica "Cámara no disponible: …" |
| 4 | Tapar una cámara durante una captura para que quede `INCOMPLETE` | Alerta "Captura incompleta: …" con la mandarina |
| 5 | Repetir la prueba 4 sin cambios | Sigue una sola alerta activa; `GET /api/v1/errores?estacion=E1` muestra ambos envíos |
| 6 | Con la cola de 3.4: detener la API de E5, provocar un error y volver a iniciarla | El error llega al reconectar, una sola vez |
| 7 | Sin lote activo, provocar un error | `201` con `alerta: false`; aparece en `/api/v1/errores` |

Anotar los resultados en
[`docs/avance/registro-conexiones.md`](../avance/registro-conexiones.md)
(fila de E1 de la tabla 8.1).

## 6. Problemas comunes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `422` con `timestamp` | Fecha sin zona horaria | Usar `datetime.now(timezone.utc).isoformat()` |
| `422` con `tipo` o `severidad` | Valor fuera de la lista | Usar los valores de 3.2 |
| `422` con `detalle` | Supera 4 KiB | Resumir (por ejemplo, contar motivos en vez de listar cada fotograma) |
| `404` en `/ingest/e1/error` | La Pi tiene una versión anterior de E5 | E5 actualiza la Pi ([guía de montaje](../guias/guia-montaje-e5.md), sección 8, «Actualizar a lo último de `main`») |
| `201` pero no aparece la alerta | No había lote activo (`alerta: false`) | Iniciar un lote; el error queda igual en `/api/v1/errores` |
| No conecta | Red o IP | `python -m src.verificar_red --host 192.168.0.10:8000` y revisar el cable al switch |
