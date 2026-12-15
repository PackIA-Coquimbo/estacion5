# Contratos de datos v3 — Estación 5

Estos JSON son la **única fuente de verdad** de lo que cada estación envía a la API de E5. Si un campo cambia, se actualiza primero aquí, se avisa al equipo y recién después se cambian `app/schemas.py`, la base de datos y el frontend.

**Regla general:** la cinta lleva **una mandarina a la vez**. Cada estación envía **un mensaje por mandarina**, con sus resultados en `datos`. E6 informa el estado de la cinta y no depende de una mandarina.

> **Cambio v2 → v3 (25 de noviembre de 2026):** se elimina el grupo de frutas. Ya no existen `id_grupo` ni la lista `frutas[]`; cada mensaje trae un solo `id_fruta`. E1 deja de enviar `frutas_detectadas` y E6 informa `id_fruta_en_cinta`.
>
> **Estado (2 de diciembre de 2026):** la API y el simulador de E5 usan v3. La integración física con E1–E6 todavía requiere validación; consulta la [guía operativa](../integracion/guia-api-e5.md). Los cortes 60/70 mm siguen pendientes de confirmación de E3.

Para conectar el router, preparar E5 y comunicar cada estación por HTTP, sigue
la [guía operativa de integración](../integracion/guia-api-e5.md). Los pasos
específicos del TP-Link Archer y el despliegue de la Raspberry Pi están en el
[plan de conexiones](../plan/plan-conexiones.md).

## Endpoints

| Estación | Método y ruta | Ejemplo |
|---|---|---|
| E1 — Recepción y captura | `POST /api/v1/ingest/e1` | [E1.json](E1.json) |
| E2 — Calidad visual | `POST /api/v1/ingest/e2` | [E2.json](E2.json) |
| E3 — Diámetro y tamaño | `POST /api/v1/ingest/e3` | [E3.json](E3.json) |
| E4 — Decisión comercial | `POST /api/v1/ingest/e4` | [E4.json](E4.json) |
| E6 — Estado de la cinta | `POST /api/v1/ingest/e6` | [E6.json](E6.json) |

Respuesta esperada: **201** si el mensaje es válido y **422** si falta un campo, un valor está fuera de rango o `estacion` no coincide con la ruta.

### Diagnóstico del Arduino de E6 (canal aparte)

Además del estado de la cinta, el Arduino de E6 envía por USB un latido
(heartbeat `HB` v1, repo estacion6 commit `d5c8142`) cada 1 s. El lector de la
Pi lo reenvía a `POST /api/v1/diagnostico/e6` con el formato de
[E6-diagnostico.json](E6-diagnostico.json). No es un mensaje de producción: no
lleva `id_lote` ni `timestamp` (la hora la pone E5 al recibir), no crea
lecturas y el reinicio de producción no lo borra.

| Campo | Tipo | Notas |
|---|---|---|
| `estacion` | `"E6"` | |
| `enlace` | `ok`, `sin_heartbeat`, `puerto_no_encontrado`, `puerto_ocupado` | Estado del USB visto por el lector. Solo `ok` trae `hb` |
| `latidos_perdidos`, `reinicios` | entero ≥ 0 | Contados por el lector desde que arrancó |
| `hb` | objeto o `null` | Los 16 campos del latido más `version: 1`. Rangos: `pwm` 0–255, `ldr`/`ambiente`/`margen` 0–1023, `vcc_mv` 0–10000, `ram_libre` 0–4096; `salud` = `OK`, `ALERTA` o `FALLA` |

El detalle de cada campo del latido está en el README de estacion6 y en
[`../integracion/lector-e6.md`](../integracion/lector-e6.md).

La carga de imagen de E1 es una solicitud multipart aparte y no cambia el
contrato JSON de E1; su orden, límites y endpoint están descritos más abajo.

### Imagen capturada por E1

La imagen no forma parte del JSON de ingesta. E1 debe enviar primero el mensaje
JSON a `POST /api/v1/ingest/e1` y, si fue aceptado, subir el archivo a
`POST /api/v1/ingest/e1/imagen` como `multipart/form-data` con los campos
`id_lote`, `id_fruta` e `imagen`. El lote y la fruta deben coincidir con una
mandarina ya registrada por E1.

Se aceptan JPEG, PNG y WebP, hasta 10 MiB por archivo. El servidor comprueba el
tipo declarado y la firma del contenido; conserva como máximo las 500 imágenes
más recientes y elimina los archivos asociados a las más antiguas. La carga es
idempotente para una misma imagen y mandarina. E1 puede consultar las imágenes
en `GET /api/v1/imagenes-e1` y obtener cada archivo usando la URL de la
respuesta.

### Errores de E1

Cuando E1 no puede entregar una captura normal, informa el problema en
`POST /api/v1/ingest/e1/error` ([E1-error.json](E1-error.json)). Es un mensaje
aparte de la lectura por mandarina: E1 puede enviarlo aunque nunca envíe el
JSON de esa mandarina.

| Campo | Tipo | Obligatorio | Valores |
|---|---|---|---|
| `id_lote` | texto | no | E5 usa el lote de la mandarina, si ya existe, o el lote activo |
| `id_fruta` | texto | no | La mandarina afectada; `null` en un error de la estación (cámara) |
| `estacion` | `E1` | sí | |
| `timestamp` | fecha ISO 8601 con zona horaria | sí | Cuándo ocurrió |
| `tipo` | texto | sí | `camara_no_disponible`, `captura_incompleta`, `captura_error`, `entrega_fallida`, `otro` |
| `severidad` | texto | no (por defecto `alerta`) | `info`, `alerta`, `falla` |
| `mensaje` | texto | sí | Lo que verá el operador, 1 a 300 caracteres |
| `detalle` | objeto | no | Datos libres para diagnosticar (cámaras faltantes, motivos, brillo medido…), hasta 4 KiB en JSON |

| Situación en E1 | `tipo` | `severidad` sugerida | `id_fruta` |
|---|---|---|---|
| Una cámara no abre, entrega fotogramas negros o se cae (arranque de cámaras) | `camara_no_disponible` | `falla` | `null` |
| La captura terminó `INCOMPLETE`: faltan vistas o se acabó el plazo | `captura_incompleta` | `alerta` | La de la mandarina |
| La captura terminó `ERROR` | `captura_error` | `falla` | La de la mandarina, si ya tiene |
| No se pudo entregar la captura a E2 (`needs_review`) | `entrega_fallida` | `alerta` | La de la mandarina |
| Cualquier otro problema que el operador deba ver | `otro` | `alerta` | Opcional |

E5 guarda cada error, aunque no haya lote activo. Si hay un lote, además crea
una alerta en el dashboard: una sola activa por tipo y mandarina, aunque el
error se repita. Reenviar exactamente el mismo mensaje responde `201` con
`duplicado: true`. Los errores se consultan en `GET /api/v1/errores?estacion=E1`
y se borran con el reinicio de producción. Qué tiene que hacer E1 y cómo
probarlo: [`docs/integracion/integracion-e1.md`](../integracion/integracion-e1.md).

### Registro de comunicaciones

`GET /api/v1/sistema/comunicaciones` entrega los cinco últimos `POST` de ingesta
recibidos por E5, incluidos errores de validación. Cada evento registra fecha,
estación, método, ruta, código HTTP, duración, tipo y tamaño del contenido. Para
JSON también muestra el payload si no supera 64 KiB; cargas mayores se marcan
como truncadas y los bytes de imagen nunca se guardan en el log. El historial
vive en memoria y se reinicia junto con la API. No registra headers,
credenciales ni cookies. La API no tiene autenticación: mantenerla restringida
a la red local y configurar el firewall; no exponer estos endpoints a Internet.

## Campos comunes

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `id_lote` | texto | sí | Ejemplo: `LOTE-2026-11-A`. E5 lo reemplaza por el lote activo al guardar la ingesta. |
| `id_fruta` | texto | sí (excepto E6) | E1 lo asigna y las demás estaciones lo reutilizan. Debe ser único entre lotes. Ejemplo: `M-0001` |
| `estacion` | `E1`, `E2`, `E3`, `E4` o `E6` | sí | Debe coincidir con la ruta |
| `timestamp` | fecha ISO 8601 **con zona horaria** | sí | La pone la estación al medir. Ejemplo: `2026-11-25T10:15:30Z` |
| `datos` | objeto | sí | Campos propios de cada estación (abajo) |

El operador crea el lote activo desde el dashboard. E5 lo asigna a todas las
ingestas y fotos aunque las estaciones envíen otro `id_lote`; si no hay lote
activo, la API responde `409` y no guarda el mensaje.

## Campos de `datos` por estación

### E1
| Campo | Tipo | Valores |
|---|---|---|
| `validez_imagen` | booleano | `true` / `false` |
| `estado_captura` | texto | `aceptada`, `repetir`, `revision` |
| `posicion_correcta` | booleano | `true` / `false` |

### E2
| Campo | Tipo | Valores |
|---|---|---|
| `calidad_visual` | texto | `alta`, `media`, `baja`, `defectos_visibles`, `revision` |
| `confianza_visual` | decimal | entre 0 y 1 |
| `defectos_detectados` | lista de texto | puede ir vacía; lista cerrada por confirmar con E2 |
| `descartada` | booleano | opcional, por defecto `false`. `true` cuando el servo de E2 saca la mandarina de la cinta |

**Mandarinas descartadas por E2.** Una mandarina con `descartada: true` no
llega a E3 ni a E4. E5 la cierra en ese momento como **rechazo**, con salida en
la hora de E2, y la cuenta en el porcentaje de rechazo (`GET /api/v1/metricas`
informa `rechazadas` = `rechazadas_e4` + `descartadas_e2`). Si después llega una
lectura de E3 o E4 de esa mandarina, el descarte no se cumplió: E5 crea la
alerta «E2 descartó … pero siguió en la línea» y, si llega E4, se queda con su
categoría. Qué tiene que cambiar E2 y cómo probarlo:
[`docs/integracion/integracion-e2.md`](../integracion/integracion-e2.md).

### E3
| Campo | Tipo | Valores |
|---|---|---|
| `diametro_mm` | número | mayor que 0 |
| `tamano` | texto | `pequeno`, `mediano`, `grande` |

E3 calcula el tamaño. E5 guarda el diámetro y el tamaño tal como llegan y **no** recalcula nada.

Rangos propuestos para mandarina (por confirmar con E3): **pequeño** bajo 60 mm, **mediano** de 60 a 70 mm, **grande** sobre 70 mm. Ejemplo: 64 mm → mediano.

### E4
| Campo | Tipo | Valores |
|---|---|---|
| `categoria_final` | texto | `exportacion`, `mercado_nacional`, `proceso`, `rechazo`, `revision_manual` |
| `probabilidad` | decimal | entre 0 y 1 |
| `requiere_revision_manual` | booleano | `true` / `false` |

### E6
| Campo | Tipo | Valores |
|---|---|---|
| `estado_cinta` | texto | `normal`, `detenida`, `falla_mecanica` |
| `falla_mecanica_detectada` | booleano | `true` / `false` |
| `id_fruta_en_cinta` | texto | opcional |
| `lectura_ldr` | entero | opcional; lectura cruda entre 0 y 1023 |

## Preguntas abiertas con las otras estaciones

Si una estación no responde, se avanza con la **respuesta por defecto** y se avisa en el chat.

| Pregunta | Para | Respuesta por defecto |
|---|---|---|
| ¿Quién asigna `id_fruta`? | E1 y todas | E1 asigna `M-0001`, `M-0002`, …; las demás lo reutilizan |
| Rangos de diámetro para pequeño, mediano y grande | E3 | Bajo 60 mm pequeño, 60–70 mm mediano, sobre 70 mm grande |
| Lista cerrada de `defectos_detectados` | E2 | Texto libre en minúsculas con guion bajo (`mancha_leve`) |
| Frecuencia de envío del estado de la cinta | E6 | Cada vez que cambia, más un *heartbeat* cada 10 s |
| URL de la API de E5 | todas | `http://192.168.0.10:8000` (IP reservada en el router, ver `docs/plan/plan-conexiones.md`) |

## Mensaje para enviar a las otras estaciones

> Hola, somos E5 (Supervisión y Trazabilidad). Como la cinta ahora lleva **una mandarina a la vez**, cambiamos el formato de los mensajes a **v3**: un mensaje por mandarina y por estación, con `id_fruta` (sin `id_grupo` ni lista de frutas) y los resultados dentro de `datos`. Los ejemplos están en `docs/formato_datos/` del repo de E5. Necesitamos que nos confirmen: (1) si E1 asigna el `id_fruta` (`M-0001`, …), (2) los rangos de diámetro de E3 para mandarina (proponemos 60 y 70 mm), (3) la lista de defectos de E2 y (4) cada cuánto envía E6 su estado. Si no tenemos respuesta, avanzamos con los valores por defecto del documento.
