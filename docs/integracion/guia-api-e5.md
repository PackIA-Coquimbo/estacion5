# Guía de conexión e integración con E5

Guía operativa para conectar E1, E2, E3, E4 y E6 a la Raspberry Pi que ejecuta
la API de E5, enviar lecturas con el contrato v3 y consultar los datos
consolidados.

- **Contrato vigente:** v3, una mandarina por mensaje. Los JSON de
  [`docs/formato_datos/`](../formato_datos/README.md) son la fuente de verdad.
- **Red prevista:** router `192.168.0.1`; E5 `192.168.0.10`; API HTTP puerto
  `8000`.
- **Documentos relacionados:** [plan detallado del router y la Pi](../plan/plan-conexiones.md),
  [registro de la configuración física](../avance/registro-conexiones.md) y
  [diagramas de conexión](../plan/conexion-estaciones.html).

## 1. Topología y conexión al router

Todas las estaciones y E5 deben estar en la misma red local. Para integrarse
con E5, cada estación envía sus lecturas directamente a la API; los flujos
propios entre estaciones (por ejemplo, imagen E1→E2) se mantienen aparte. Un
switch se conecta a un puerto **LAN** del router si faltan puertos. No conectar
estaciones, la Pi o el switch al puerto **WAN/Internet** del router.

| Equipo | Dirección planificada | Estado conocido |
|---|---|---|
| Router TP-Link | `192.168.0.1/24` | Configuración registrada |
| E5, Raspberry Pi | `192.168.0.10` | Reserva DHCP anotada para la MAC cableada de la Pi |
| E1 | `192.168.0.11` | Planificada; falta registrar su MAC/reserva |
| E2 | `192.168.0.12` | Planificada; falta registrar su MAC/reserva |
| E3 | `192.168.0.13` | Planificada; falta registrar su MAC/reserva |
| E4 | `192.168.0.14` | Planificada; falta registrar su MAC/reserva |
| E6 | Sin IP | Arduino por USB directo a la Pi; lo lee `tools/lector_e6.py` ([lector-e6.md](lector-e6.md)) |

Las direcciones de E1–E4 y E6 son reservas previstas, no confirmación de que
cada estación ya esté configurada. Asignar/reservar la IP por MAC en el router
antes de fijarla manualmente en el dispositivo y registrar la configuración
final. Mientras se termina el cableado, usar Ethernet cuando el equipo tenga
puerto; el Wi-Fi de 2,4 GHz (`PackIA-Linea`) es para equipos que no soportan
5 GHz. Un switch no administrable no requiere configuración.

### Pasos de red para cada estación

1. Conectar un cable desde el equipo al puerto **LAN** del router o del switch.
   Si no tiene puerto Ethernet, conectarlo al Wi-Fi `PackIA-Linea` (2,4 GHz) o
   `PackIA-Linea-5G` (5 GHz, si el equipo lo soporta). La clave se entrega al
   equipo en persona; no guardarla en este repositorio.
2. Dejar el equipo en DHCP y reservar su dirección planificada usando la MAC en
   el panel del router. Si el router no muestra la MAC, revisar el estado de red
   del equipo. No asignar una IP manual que pueda estar ocupada.
3. Desde el equipo de la estación, comprobar conexión con E5 mediante
   `ping 192.168.0.10`; después consultar
   `http://192.168.0.10:8000/api/v1/estaciones/estado`. Si falla, revisar que
   estación y Pi estén conectadas al mismo router/subred.

La demo no necesita Internet. Si se usa el puerto WAN para instalar o actualizar
la Pi, no configurar *port forwarding* ni publicar el puerto 8000 en Internet.
E5 no implementa autenticación: permitir acceso solo desde la LAN del proyecto
y limitarlo con el firewall. CORS no autentica clientes HTTP. No enviar un
header `X-API-Key`: la API no lo valida.

> **Estado del hardware:** el último registro físico disponible, del 27 de
> noviembre de 2026, dejó anotada una microSD dañada y la instalación de la Pi
> pendiente de repetir. Antes de integrar estaciones físicas, confirma que la
> Pi está operativa y que la URL `http://192.168.0.10:8000/` responde desde la
> red del router. Que Docker funcione en un computador de desarrollo no prueba
> que la Pi esté disponible.

## 2. Preparar y comprobar E5

En la Pi, asignar/reservar `192.168.0.10` en el router y comprobarla con
`hostname -I`. En la carpeta del repositorio:

```bash
cp .env.example .env
# Configurar API_BIND_ADDRESS=0.0.0.0 en .env (las estaciones usan http://192.168.0.10:8000)
docker compose -f docker-compose.yml up -d --build
docker compose -f docker-compose.yml ps
```

El servicio `backend` debe quedar `healthy`. Desde la Pi y desde un computador
conectado al mismo router, comprobar:

```bash
curl http://192.168.0.10:8000/
curl http://192.168.0.10:8000/api/v1/estaciones/estado
```

En Windows PowerShell, usar `curl.exe` para evitar el alias de PowerShell.
También se puede abrir `http://192.168.0.10:8000/docs` para consultar y probar
las rutas. Los nombres de configuración exactos del router y la preparación
completa de Raspberry Pi están en el [plan de conexiones](../plan/plan-conexiones.md).

## 3. Direcciones y rutas de ingesta

La URL base de producción es `http://192.168.0.10:8000`; en desarrollo local,
`http://localhost:8000`. Las estaciones que hacen solicitudes HTTP directas
(Python, C++, Arduino u otro cliente) no necesitan CORS; CORS solo regula
solicitudes iniciadas por navegadores.

## 4. Enviar lecturas v3

Cada estación envía un `POST` a su ruta y reutiliza el mismo `id_fruta` asignado
por E1:

| Estación | Ruta |
|---|---|
| E1 — Captura | `POST /api/v1/ingest/e1` |
| E2 — Calidad visual | `POST /api/v1/ingest/e2` |
| E3 — Diámetro y tamaño | `POST /api/v1/ingest/e3` |
| E4 — Decisión comercial | `POST /api/v1/ingest/e4` |
| E6 — Cinta | `POST /api/v1/ingest/e6` |

E1–E4 envían un mensaje por mandarina. E6 envía un mensaje al cambiar el estado
y un *heartbeat* cada 10 segundos. Todos los ejemplos siguientes describen la
mandarina `M-0001` del lote `LOTE-2026-11-A`.

### Ejemplos

```json
{
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "estacion": "E1",
  "timestamp": "2026-11-25T10:15:30Z",
  "datos": {
    "validez_imagen": true,
    "estado_captura": "aceptada",
    "posicion_correcta": true
  }
}
```

```json
{
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "estacion": "E2",
  "timestamp": "2026-11-25T10:15:36Z",
  "datos": {
    "calidad_visual": "alta",
    "confianza_visual": 0.92,
    "defectos_detectados": []
  }
}
```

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

```json
{
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "estacion": "E4",
  "timestamp": "2026-11-25T10:15:45Z",
  "datos": {
    "categoria_final": "exportacion",
    "probabilidad": 0.88,
    "requiere_revision_manual": false
  }
}
```

```json
{
  "id_lote": "LOTE-2026-11-A",
  "estacion": "E6",
  "timestamp": "2026-11-25T10:15:46Z",
  "datos": {
    "estado_cinta": "normal",
    "falla_mecanica_detectada": false,
    "id_fruta_en_cinta": "M-0001",
    "lectura_ldr": 620
  }
}
```

`lectura_ldr` es opcional; si se incluye, E5 valida un entero entre 0 y 1023.
El lector USB de E6 lo toma del mensaje serie del Arduino y el dashboard muestra
la última lectura recibida. Los emisores antiguos que no envían este campo
siguen siendo compatibles.

El `timestamp` debe ser ISO 8601 con zona horaria. E3 informa `tamano`; E5
almacena el resultado y **no** vuelve a calcularlo. Los rangos 60/70 mm son la
propuesta del contrato E5 y requieren confirmación de E3.

### Lote activo

El operador inicia el lote desde el panel **Sistema y diagnóstico →
Administración de producción**. E5 genera un `id_lote` nuevo, finaliza el lote
anterior y reemplaza el `id_lote` de cada payload recibido por el activo. Esto
también aplica a las fotos: el campo `id_lote` del formulario multipart es
opcional y E5 guarda la imagen bajo el lote activo. Las estaciones pueden seguir
enviando el campo según el contrato v3; el valor recibido no prevalece sobre el
lote activo. Si no hay lote activo, la ingesta responde `409` hasta que el
operador inicie uno.

Para iniciar un lote con la API:

```bash
curl.exe -i -X POST "http://192.168.0.10:8000/api/v1/lotes"
```

El reinicio de producción elimina todos los lotes, mandarinas, lecturas,
alertas, eventos de cinta y fotos; conserva la configuración y el modelo de
pronóstico. Requiere la confirmación exacta `BORRAR`:

```bash
curl.exe -i -X POST "http://192.168.0.10:8000/api/v1/sistema/reiniciar" \
  -H "Content-Type: application/json" \
  -d '{"confirmacion":"BORRAR"}'
```

### Respuestas, duplicados y reintentos

- `201 Created`: lectura guardada. El JSON de respuesta incluye `lectura_id` y
  `duplicado: false`.
- `201 Created` con `duplicado: true`: reintento exacto ya recibido; no crea otra
  lectura ni otra alerta.
- `422 Unprocessable Entity`: estructura, estación, valor o timestamp inválido.
- `409 Conflict`: no hay lote activo o `id_fruta` ya está asociado a otro lote.

Respuesta normal de una ingesta v3:

```json
{
  "status": "success",
  "estacion": "E3",
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "lectura_id": 1,
  "duplicado": false
}
```

Ante un timeout, guardar el mensaje pendiente y reintentar **el mismo JSON sin
cambiar el timestamp** para que la clave de idempotencia detecte el duplicado.
Usar timeout finito y espera creciente. La cola y los reintentos deben
implementarse en el emisor de cada estación; E5 no almacena mensajes que nunca
alcanzaron su API.

Ejemplo mínimo con Python:

```python
import requests

url = "http://192.168.0.10:8000/api/v1/ingest/e3"
mensaje = {
    "id_lote": "LOTE-2026-11-A",
    "id_fruta": "M-0001",
    "estacion": "E3",
    "timestamp": "2026-11-25T10:15:41Z",
    "datos": {"diametro_mm": 64, "tamano": "mediano"},
}
respuesta = requests.post(url, json=mensaje, timeout=3)
respuesta.raise_for_status()
print(respuesta.status_code, respuesta.json())
```

### Carga de la imagen de E1

La imagen es una carga separada del JSON. Primero E1 debe enviar correctamente
su lectura a `/api/v1/ingest/e1`; después sube el archivo como
`multipart/form-data` a `/api/v1/ingest/e1/imagen` con `id_fruta` e
`imagen`. E5 asocia la foto al lote activo y comprueba que la fruta pertenezca a
ese lote. Este
flujo adicional a E5 no reemplaza el mecanismo que E1 use para compartir la
imagen con E2.

```python
import requests

base = "http://192.168.0.10:8000"
with open(r"C:\capturas\M-0001.jpg", "rb") as archivo:
    respuesta = requests.post(
        f"{base}/api/v1/ingest/e1/imagen",
        data={"id_fruta": "M-0001"},
        files={"imagen": ("M-0001.jpg", archivo, "image/jpeg")},
        timeout=15,
    )
respuesta.raise_for_status()
print(respuesta.status_code, respuesta.json())
```

Se aceptan JPEG, PNG y WebP de hasta 10 MiB. La API conserva las 500 imágenes
más recientes y responde con metadatos y una URL de descarga. Un reenvío de los
mismos bytes para la misma mandarina devuelve `duplicado: true`. `404` significa
que E1 aún no registró esa fruta; `413` que el archivo excede el límite; `415`
que el tipo o la firma no corresponde a un formato admitido.

### Errores de E1

Si una captura no se puede completar, E1 informa el error en
`POST /api/v1/ingest/e1/error`. Los campos, los tipos y la severidad sugerida
para cada situación están en el
[contrato de errores de E1](../formato_datos/README.md#errores-de-e1). Qué
tiene que hacer E1, en qué parte de su código y cómo probarlo está en
[integracion-e1.md](integracion-e1.md).

```python
import json
from urllib.request import Request, urlopen

error = {
    "id_fruta": "M-0001",          # None si el error no es de una mandarina
    "estacion": "E1",
    "timestamp": "2026-11-25T10:15:32Z",
    "tipo": "captura_incompleta",
    "severidad": "alerta",
    "mensaje": "La cámara cam2 no entregó una vista válida antes del plazo",
    "detalle": {"camaras_faltantes": ["cam2"], "motivos": {"cam2": {"plazo_excedido": 1}}},
}
peticion = Request(
    "http://192.168.0.10:8000/api/v1/ingest/e1/error",
    data=json.dumps(error).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urlopen(peticion, timeout=3) as respuesta:
    print(respuesta.status, json.load(respuesta))
```

Responde `201` con el error guardado, `alerta: true` si quedó como alerta en el
dashboard (hay un lote) y `duplicado: true` si ya se había recibido el mismo
mensaje. `422` indica un campo que no cumple el contrato. El error se guarda
aunque no haya lote activo: no hay `409`.

### Ejemplo de envío desde PowerShell

Con el repositorio clonado y el computador conectado al router:

```powershell
curl.exe -i -X POST "http://192.168.0.10:8000/api/v1/ingest/e3" `
  -H "Content-Type: application/json" `
  --data-binary "@docs\formato_datos\E3.json"
```

Cambiar `e3` por la ruta de la estación y usar el JSON correspondiente. Si se
repite la prueba con el mismo JSON, `duplicado: true` es un resultado esperado.

## 5. Recibir o consultar datos de E5

Las rutas `GET` permiten a E4 u otra estación recuperar lo que E5 ya recibió.
Por ejemplo, E4 puede consultar la trazabilidad antes de tomar una decisión:

```powershell
curl.exe "http://192.168.0.10:8000/api/v1/frutas/M-0001"
curl.exe "http://192.168.0.10:8000/api/v1/estaciones/estado"
```

| Método y ruta | Respuesta / uso |
|---|---|
| `GET /api/v1/lotes` | Lotes y `total_frutas` |
| `GET /api/v1/lotes/{id_lote}/frutas?limit=20` | `{id_lote, total_frutas, frutas:[...]}`; `limit` entre 1 y 100 |
| `GET /api/v1/frutas/{id_fruta}` | Trazabilidad de una fruta: datos E1–E4, estado, fechas y alertas |
| `GET /api/v1/metricas?lote={id_lote}` | Métricas generales o filtradas por lote; `rechazadas` suma las de E4 (`rechazadas_e4`) y las descartadas por E2 (`descartadas_e2`) |
| `GET /api/v1/alertas?activas=true` | Objeto `{ "alertas": [...] }`; `false` incluye resueltas |
| `PATCH /api/v1/alertas/{id_alerta}` | Resolver una alerta |
| `GET /api/v1/estaciones/estado` | `{id_lote, ahora, estaciones:[...]}` con señal de cada estación y estado de E6 |
| `GET /api/v1/imagenes-e1?limit=50` | Metadatos de imágenes disponibles y sus URLs; `limit` entre 1 y 500 |
| `GET /api/v1/imagenes-e1/{id_imagen}` | Bytes de la imagen E1 |
| `GET /api/v1/sistema/comunicaciones` | Últimos cinco POST recibidos por E5, para diagnóstico local |
| `GET /api/v1/errores?estacion=E1&limit=50` | Errores informados por las estaciones (hoy E1), del más reciente al más antiguo |
| `GET /api/v1/sistema` | CPU, RAM, temperatura y uso de almacenamiento |
| `GET /api/v1/diagnostico/e6` | Conexión, salud, último latido y eventos del Arduino de E6 ([lector-e6.md](lector-e6.md)) |
| `GET /api/v1/diagnostico/e6/historial?minutos=10` | Serie del LDR, haz y tensión de E6; `minutos` entre 1 y 1440 |
| `GET /api/v1/predicciones` | Último análisis de IA por lote: pronóstico del próximo lote, clasificador y exactitud en vivo ([plan-ia-predictiva.md](../plan/plan-ia-predictiva.md)) |
| `GET /api/v1/lotes/{id_lote}/prediccion` | Estado y resultado del análisis de IA de un lote |
| `POST /api/v1/lotes/{id_lote}/finalizar` | Finaliza el lote; sus mandarinas en la línea terminan el recorrido en él y luego se analiza |

Las consultas pueden devolver `404` si el lote, la mandarina o la imagen no
existen. La respuesta de trazabilidad puede contener `null` en estaciones que
aún no han enviado su lectura.

Las rutas antiguas de grupos (`/lotes/{id}/grupos`, `/grupos/{id}`) fueron
reemplazadas por rutas de mandarinas. Una lectura E4 cierra la mandarina; si
llegan mensajes fuera de orden, se consolidan por `id_fruta`.

## 6. Adaptaciones de las estaciones actuales

Revisión de `main` de los repositorios el 4 de diciembre de 2026. Esta tabla
actualiza la observación antigua del 26 de noviembre; la presencia de un módulo
no confirma que se ejecute automáticamente ni que se haya probado con la red y
el equipo físico. La guía no modifica código de las otras estaciones.

| Estación | Evidencia actual | Pendiente para integración automática |
|---|---|---|
| [estacion1](https://github.com/PackIA-Coquimbo/estacion1) | Revisión del 15 de diciembre: `src/send_e5.py` envía `/ingest/e1` y la imagen, pero solo de las capturas completas (`READY`) y siempre como válidas. Las capturas `INCOMPLETE` o `ERROR` y las cámaras que no abren no llegan a E5. | Enviar esos casos a `POST /api/v1/ingest/e1/error` y probar el envío desde el notebook de E1 por la red: pasos en [integracion-e1.md](integracion-e1.md). |
| [estacion2](https://github.com/PackIA-Coquimbo/estacion2) | Revisión del 15 de diciembre: `src/e5_client.py` envía a `/ingest/e2` todas las naranjas calificadas, también las `mal_estado` (como `calidad_visual: "baja"`). El servo descarta las malas, pero el mensaje no lo dice: en E5 quedan en proceso y no cuentan como rechazo. | Enviar `descartada: true` cuando el servo saca la naranja: pasos en [integracion-e2.md](integracion-e2.md). |
| [estacion3](https://github.com/PackIA-Coquimbo/estacion3) | Tiene `envio_e5.py` para v3 y consulta de frutas. | Integrar el módulo al ciclo real de medición y asegurar un diámetro positivo y un `tamano` permitido. Cerrar con E3 el mapeo de revisión/calibre y los cortes de tamaño. |
| [estacion4](https://github.com/PackIA-Coquimbo/estacion4) | Tiene consultas `GET` de frutas en E5 y envío `POST /api/v1/ingest/e4` en `fuentes.py`. | Confirmar que consulta y decisión corran en el flujo automático con una decisión por `id_fruta`; conservar reintentos idempotentes. |
| [estacion6](https://github.com/PackIA-Coquimbo/estacion6) | El Arduino escribe por USB el estado `E6;ESTADO;LDR` y el latido `HB` v1 cada 1 s (commit `d5c8142`). El lector de la Pi los envía a `/ingest/e6` y `/diagnostico/e6`. | Cargar `d5c8142` en el Arduino, instalar el servicio del lector y hacer las pruebas de [lector-e6.md](lector-e6.md). |

Los campos, valores admitidos y payloads son los de los
[contratos v3](../formato_datos/README.md); el detalle de lo que cada equipo
debe activar o incorporar está en el
[traspaso de integración](feat-b-integracion.md). E5 no adapta clases o
calibres silenciosamente. La validación en código no reemplaza una prueba de
`201` desde cada equipo físico.

## 7. Seguridad, diagnóstico y operación

- E5 debe escuchar en la interfaz LAN `192.168.0.10`, puerto `8000`; las demás
  estaciones deben estar en la misma red.
- No reenviar el puerto desde el router hacia Internet. La API aún no incorpora
  autenticación; CORS no es autenticación ni control para clientes HTTP. No
  incluir información sensible en los mensajes y limitar el acceso al router
  de la línea.
- `GET /api/v1/sistema/comunicaciones` permite revisar los cinco últimos POST de
  ingesta. Es un historial en memoria, incluye el payload JSON de hasta 64 KiB
  y se borra al reiniciar la API. No registra headers ni bytes de imágenes.
  Como la ruta no tiene autenticación, usarla solo dentro de la LAN.
- SQLite usa WAL y conserva lecturas crudas. No hay purga automática: programar
  respaldos verificados fuera de la tarjeta/SSD y comprobar el uso del disco en
  `GET /api/v1/sistema`. El endpoint activa `almacenamiento_alerta` desde 80 %.
- En la Raspberry Pi, configura `BACKUP_DIR` en `.env` con el punto de montaje
  del disco externo, por ejemplo `/mnt/e5-respaldo`; luego ejecuta
  `docker compose -f docker-compose.yml exec backend python tools/backup_db.py --destino /backups`.
- El modelo de E5 es un baseline autorregresivo que pronostica frutas/hora y
  porcentaje de rechazo. Requiere al menos 24 horas con datos clasificados;
  conviene acumular varios días antes de evaluar su utilidad. No se entrega un
  modelo entrenado ni métricas de producción mientras no exista ese historial.
