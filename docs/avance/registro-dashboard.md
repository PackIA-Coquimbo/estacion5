# Registro de avance — Dashboard (Rol C)

**Responsable:** Christian · **Área:** `frontend/` · **Rama de origen:** `feat/c-dashboard-prototipo2` (antes `feat/c-prototipo-v2-contratos`)
**Última actualización:** 2026-12-02

> **Para qué sirve este documento:** dejar por escrito qué se hizo en el dashboard, por qué, para qué sirve y qué falta, de modo que Gabriel (backend) y Maicol (integración) puedan entender el estado sin preguntar, y que cualquiera retome el trabajo con contexto. Se actualiza agregando entradas nuevas al final de la sección 4.

> **Actualización (26 de noviembre de 2026):** la API de la rama `feat/e5-api-v3-integracion` entrega las rutas y formas de respuesta v3 esperadas por `frontend/api.js`. El dashboard principal todavía usa la simulación local: conectar `app.js` a `E5Api` sigue siendo una tarea separada. Los apartados históricos que hablan de grupos y contratos v2 no describen el contrato vigente.

> **Estado actualizado (2 de diciembre de 2026):** se añadieron vistas de
> Imágenes E1 y Comunicaciones HTTP que consultan la API real. La operación
> animada y sus métricas principales aún usan la simulación local; no asumir que
> la galería tiene imágenes hasta que E1 suba archivos. Las secciones 4–8
> registran decisiones y tareas de fechas anteriores; para integrar estaciones
> físicas, seguir la [guía operativa v3](../integracion/guia-api-e5.md).

---

## 1. Resumen en 30 segundos

- El dashboard es la pantalla de supervisión de la **Estación 5**, que se mostrará en un **monitor conectado a una Raspberry Pi 5**.
- La línea animada y sus métricas usan datos simulados. Las vistas de **Imágenes E1** y **Comunicaciones HTTP** consultan la API real.
- El dashboard oficial está en `frontend/index.html`, con cinta animada y diseño adaptable a monitor vertical u horizontal. Los prototipos y copias temporales se retiraron; `api.js` centraliza las llamadas reales usadas por las vistas de imágenes y comunicaciones.
- **Diseño elegido: `prototipo2`** (con la cinta animada). Desde el 18 de noviembre es `frontend/index.html`, separado en archivos (`app.js`, `sim.js`, `fonts/`) y optimizado para la Raspberry Pi (sección 4.5).
- Lo que sigue depende de otras personas: Gabriel debe construir los endpoints para conectar la pantalla a datos reales.

## 2. Contexto del proyecto (decisiones del equipo)

Estas decisiones están confirmadas y el dashboard se construye sobre ellas. El detalle completo está en `docs/plan/plan-avance-e5.md`.

| Tema | Decisión |
|---|---|
| Transporte | Cinta transportadora (no carrito). E6 informa `estado_cinta`. |
| Unidad de seguimiento | Una mandarina (`id_fruta`) por mensaje, dentro de un lote; no existe `id_grupo`. |
| Estación 3 | Informa `diametro_mm` y `tamano` (`pequeno`, `mediano` o `grande`) por mandarina. Ejemplo del contrato: 64 mm, mediano. |
| Equipo | Raspberry Pi 5 con monitor (modo kiosko) y base de datos SQLite. |
| Contratos | Los JSON de `docs/formato_datos/` son la fuente de verdad. |

**Roles:** Gabriel (A) backend y datos · Maicol (B) integración y calidad · Christian (C) dashboard.

## 3. Mapa de archivos del frontend

| Archivo | Qué es | Estado |
|---|---|---|
| `frontend/index.html` | **El dashboard** (diseño elegido de `prototipo2`), horizontal y vertical. Solo HTML y CSS. | Usa datos simulados. Optimizado para la Pi. |
| `frontend/app.js` | Dibuja la pantalla y anima la cinta a partir del estado. | Listo. |
| `frontend/sim.js` | Genera los datos simulados y aplica las reglas de anomalías (en el sistema real lo hará el backend). | Listo. Quedará como plan B (`?sim=1`). |
| `frontend/fonts/archivo-e5.woff2` | Tipografía de la pantalla (antes iba incrustada en el HTML). | Listo. |
| `frontend/api.js` | Capa de datos: todas las llamadas a la API pasan por aquí. | Listo, sin uso todavía. |
| `frontend/mock/*.json` | Ejemplos de lo que devolverá la API. | Propuesta para Gabriel. |

Los prototipos (`prototipo1/`, `prototipo2/`, `prototipo3-simple/` y `vertical/`) se eliminaron el 18 de noviembre (sección 4.6). Siguen en el historial de git; por ejemplo: `git show 131a760:frontend/prototipo2/index.html`.

## 4. Registro de lo realizado

### 4.1 Versión simplificada del dashboard (`prototipo3-simple`)

- **Qué es:** una segunda versión del dashboard, más simple, en una carpeta aparte. `prototipo2` no se modificó en este paso.
- **Por qué:** el dashboard original muestra mucha información y es pesado (285 KB, con una tipografía incrustada y una animación continua de la cinta). Se pidió una versión simple para tenerla como referencia y **validar en equipo cuál se usa**.
- **Para qué:** que la persona de planta vea de un vistazo si todo marcha bien, y que la Raspberry Pi lo dibuje con poco esfuerzo.
- **Qué hace:**
  - Cabecera con lote, estado de la cinta y reloj; barra roja con botón "Reanudar cinta" si hay falla.
  - Cinco tarjetas (E1, E2, E3, E4 y E6) con estado y un dato principal por estación. Ejemplo de E3: "102 mm de diámetro medio, 2 mediano, 1 grande".
  - Grupo en curso con su avance E1 a E5, tabla de los últimos 8 grupos y las últimas 6 alertas.
  - Cuatro indicadores: frutas en la última hora, % de rechazo, alertas en la última hora y categoría final por fruta.
  - Tres botones de simulación para la demo: falla de cinta, corte de señal de E3 y baja confianza de E2.

**Comparación:**

| | `prototipo2` | `prototipo3-simple` |
|---|---|---|
| Tamaño del archivo | 285 KB | 28 KB |
| Tipografía | Incrustada (240 KB) | Del sistema |
| Cinta animada con frutas | Sí | No |
| Detalle por fruta en cada estación | Sí (lista) | No (resumen por grupo) |
| Panel de la Raspberry Pi, tiempos por etapa, gráfico y anomalías por estación | Sí | No |
| Tarjeta de E5 | Sí | No (la pantalla ya corre en ese equipo) |
| Alertas, historial de grupos y botón de reanudar | Sí | Sí |

### 4.2 Renombrar `calibre` a `tamano` en `prototipo2`

- **Qué:** se cambió el nombre del campo en 5 puntos del código (generador de E3, regla de categoría, texto de la alerta, filtro de la alerta y tabla de E3).
- **Por qué:** el contrato v2 define `tamano`. Así el dashboard usa los mismos nombres que usarán las estaciones y el backend.
- **Nota:** el texto de la alerta pasó de "bajo calibre mínimo" a "bajo el tamaño mínimo".

### 4.3 Capa de datos (`frontend/api.js`) y ejemplos (`frontend/mock/`)

- **Qué es:** un archivo que concentra todas las llamadas a la API. El dashboard no debe usar `fetch` directamente.
- **Por qué:** si el backend cambia un campo o una ruta, se corrige en un solo archivo y no en toda la pantalla. Además, permite trabajar antes de que exista el backend.
- **Para qué:** que el dashboard pueda pasar de datos simulados a datos reales sin reescribirlo, y que Gabriel tenga una especificación concreta de lo que necesita la pantalla.

**Funciones:**

| Función | Ruta de la API | Devuelve |
|---|---|---|
| `getGrupos({lote, limit})` | `GET /api/v1/lotes/{lote}/grupos` | Últimos grupos con sus frutas, estado y hora de salida |
| `getMetricas(lote)` | `GET /api/v1/metricas` | Frutas de la última hora, % de rechazo, conteo por categoría |
| `getAlertas({activas})` | `GET /api/v1/alertas` | Alertas con severidad, estación, mensaje, grupo y hora |
| `getEstaciones()` | `GET /api/v1/estaciones/estado` | Última lectura y señal de E1 a E4 y E6 |
| `getGrupo(id)` | `GET /api/v1/grupos/{id}` | Trazabilidad completa de un grupo |

**Modos de uso (parámetro en la URL):**

| URL | Qué hace |
|---|---|
| (sin parámetros) | Usa la API real. Si la sirve la propia API, usa su dirección; si se abre como archivo, usa `localhost:8000`. |
| `?api=http://IP:8000` | Usa la API en otra dirección, por ejemplo la Raspberry Pi. |
| `?mock=1` | Lee los ejemplos de `frontend/mock/`. Requiere abrir la página desde un servidor. |
| `?sim=1` | El dashboard usa sus datos simulados internos. Es el plan B de la demo si falla algo. |

Si la API no responde en 5 segundos o devuelve error, `api.js` entrega un mensaje claro para mostrarlo en pantalla.

### 4.4 Versiones adaptables a monitor vertical (`frontend/vertical/`)

- **Qué es:** copias de `prototipo2` y `prototipo3-simple` que cambian de diseño según la orientación del monitor. Los originales no se modificaron.
- **Por qué:** es probable que en la presentación el monitor de la Raspberry Pi esté **vertical** (por ejemplo, 1080 × 1920). Los prototipos originales están pensados para una pantalla horizontal; en vertical, sus columnas quedan demasiado angostas y la letra demasiado chica.
- **Para qué:** tener la pantalla lista para cualquiera de las dos orientaciones, sin mantener dos versiones distintas de cada diseño.
- **Cómo funciona:**
  - **Automático:** si la pantalla es más alta que ancha (y mide al menos 700 px de ancho), se usa el diseño vertical. Si se gira el monitor con la página abierta, el diseño cambia solo. Los celulares mantienen el diseño que ya tenían.
  - **Forzado:** `?orientacion=vertical` o `?orientacion=horizontal` en la URL, por si la detección falla en la Pi.
  - En horizontal, cada copia se ve **igual que su original**.
  - Todo el diseño vertical está en un solo bloque CSS (reglas sobre `html.vertical`), más un script corto en el `<head>` que pone o quita esa clase. Se puede llevar tal cual al `frontend/index.html` final.
- **Qué cambia en vertical:**

| | `prototipo2` | `prototipo3-simple` |
|---|---|---|
| Cabecera | Dos líneas: marca arriba; lote, turno, cinta, baliza y reloj debajo | Dos líneas: marca arriba; lote, cinta y reloj debajo |
| Estaciones | E1 a E4 en 4 columnas con la cinta animada debajo; luego el grupo en curso; abajo E5 y E6 | E1 a E4 en una fila; E6 en una franja ancha debajo |
| Historial | A todo el ancho, 11 grupos (12 en horizontal) | 11 grupos (8 en horizontal) |
| Alertas e indicadores | Lado a lado: alertas a la izquierda, 4 indicadores a la derecha | Alertas debajo de los grupos; 3 indicadores y la barra de categorías al pie |

- **En la Raspberry Pi:** la pantalla se gira en el sistema operativo, no en el navegador (*Preferencias → Screen Configuration → Orientation*, o `wlr-randr --output HDMI-A-1 --transform 90`). Chromium en modo kiosko recibe entonces una ventana vertical. Ese comando no se ha probado todavía.

### 4.5 `prototipo2` como dashboard oficial, separado y optimizado para la Raspberry Pi

- **Qué:** `frontend/index.html` pasa a ser `prototipo2`, partiendo de su copia en `frontend/vertical/` para conservar el modo vertical. El código se separó en archivos y se aplicaron cuatro optimizaciones. La pantalla se ve y se comporta igual que antes.
- **Por qué:** se eligió `prototipo2` por la cinta animada, pero la Pi estará encendida todo el turno: la animación no debe gastar CPU cuando no hay nada que mover.
- **Para qué:** dejar la pantalla lista para conectarla a la API sin rediseñarla, y que la Pi trabaje menos y se caliente menos.

**Archivos:**

| Archivo | Contenido |
|---|---|
| `index.html` | HTML y CSS. Carga `sim.js` y luego `app.js` (scripts normales, no módulos, para que funcione abierto como archivo en el kiosko). |
| `app.js` | Estado de la pantalla, dibujo de tarjetas, historial, alertas e indicadores, y animación de la cinta. |
| `sim.js` | Generadores de lecturas de E1–E4 y E6, reglas de anomalías, turno precargado y métricas simuladas de la Pi. Se usa con `E5Sim.crear(S, util)`. |
| `fonts/archivo-e5.woff2` | La tipografía. El HTML original la traía incrustada **dos veces** (idénticas); ahora va una sola vez en su archivo. |

**Optimizaciones:**

| # | Antes | Ahora |
|---|---|---|
| 1 | La animación corría a 60 cuadros por segundo siempre, aunque el grupo estuviera detenido en una estación o la cinta parada. | Corre solo mientras el grupo se traslada; el resto del tiempo un temporizador espera el fin de la fase. |
| 2 | En cada cuadro se medían las posiciones de las estaciones y el ancho del grupo (obliga a recalcular la página). | Se miden al cargar, al cambiar el tamaño u orientación, y cuando cambia el tamaño de la cinta o de una tarjeta (`ResizeObserver`). |
| 3 | En cada cuadro se reasignaba el color de alerta de cada fruta. | Se actualiza solo cuando llega el resultado de una estación. |
| 4 | La textura de la cinta se movía cambiando la posición del fondo (repinta en cada cuadro). | Se mueve con `transform`, que la GPU desplaza sin repintar. |

Tamaño: el HTML pasó de 293 KB a 31 KB, más la tipografía de 90 KB en su propio archivo.

### 4.6 Limpieza final del frontend, corrección visual de la cinta y desvanecimiento al salir

- **Qué:** se dejó `frontend/` sin rastros de prototipo ni código sin uso, se corrigió un error visual en horizontal y el grupo ahora se desvanece al terminar el recorrido.
- **Por qué:** el frontend tiene que quedar pulido para la demo y para que cualquiera lo retome sin confundirse con versiones viejas.

**Limpieza:**

| Qué se quitó | Detalle |
|---|---|
| Carpetas de prototipos | `prototipo1/`, `prototipo2/`, `prototipo3-simple/` y `vertical/` (siguen en el historial de git). |
| 77 reglas CSS sin uso | Restos de `prototipo1` (`.belt`, `.box`, `.step`, `.ftbl`, `.grp`, `.st`, entre otras). Se comprobó en el navegador que ninguna de esas clases aparece en pantalla, en ninguna orientación ni con los botones de simulación. |
| Reglas duplicadas | `.app` (solo dejaba valores por defecto), `.sim` y `.verdict` definidos dos veces, y dos bloques `@media (max-width:1100px)` fusionados en uno. |
| Etiqueta `claude:viewport-fit-sides` | La dejó el visor de Claude donde se generó el primer prototipo; ningún navegador la usa. |
| Textos y comentarios viejos | "cinta con cajas", "caja en curso", "Distribución v4" y "simulados para el prototipo". El panel de simulación ahora dice: "Modo simulación: los datos se generan en este equipo, no vienen de las estaciones." |
| Variables sin uso en el JS | `LOTE`, `S.x` y `S.last.E3miss`. |

El HTML bajó de 31 KB a 23 KB. Para comprobar que la limpieza del CSS no cambió nada, se cargaron la versión anterior y la nueva con los mismos datos y la misma hora, y se compararon **todos los estilos calculados y la posición de los 544 elementos** en horizontal y vertical: son idénticos (solo cambian `flex-direction` y `gap` del contenedor `.app`, que no tenían efecto porque es un bloque normal).

**Error visual en horizontal (venía de `prototipo2`):** al registrarse, el grupo quedaba **encima de la tarjeta del grupo en curso**, y al entrar asomaba fuera del panel por la izquierda. En vertical no pasaba porque esa vista ya recortaba la fila de la cinta.
- La fila de la cinta recorta lo que se sale en ambas orientaciones (`.beltrow{overflow:hidden}`).
- Los puntos de entrada y salida se calculan con el ancho del grupo, para que quede completamente fuera de la cinta en vez de medio asomado.

**Desvanecimiento al terminar el recorrido:** al dejar E4, el grupo se desvanece mientras avanza hasta el final de la cinta (opacidad de 1 a 0 en cerca de medio segundo) y ya es invisible cuando cruza el borde. Durante el registro la cinta queda vacía, y el grupo siguiente entra desde fuera por la izquierda. Si la cinta falla a mitad de la salida, el grupo queda quieto con la opacidad que tenía y continúa al reanudar. El cambio de opacidad lo hace la GPU, igual que el movimiento.

### 4.7 Una mandarina por pasada (contratos v3)

**Requerimiento nuevo (25 de noviembre):** la cinta lleva **una sola mandarina a la vez**. Se eliminó el grupo de frutas en los contratos (v3, `docs/formato_datos/`) y el dashboard se adaptó:

- `sim.js`: simula una mandarina por pasada (`M-0001`, …) con los campos v3. Diámetros de 48 a 84 mm (media 65) y cortes propuestos para mandarina: bajo 60 mm pequeño, 60–70 mediano, sobre 70 grande. Alerta bajo 55 mm. Se quitó la regla de "tamaños irregulares en el grupo". Defectos de cítrico: `mancha_leve`, `color_irregular`, `golpe`, `podredumbre`, `piel_danada`.
- `app.js`: la cinta lleva una mandarina; las tarjetas E2–E4 muestran la lectura de la última mandarina (no una lista); "Mandarina en curso" con su ID, diámetro y veredicto; historial "Últimas mandarinas" con salida, diámetro, categoría y estado; indicadores en mandarinas (por hora, rechazadas, categoría final).
- `index.html`: textos, encabezados de la tabla, ícono de mandarina y estilos sin uso eliminados (`.frl`, `.dots`, `.sumline`).
- `api.js` y `mock/`: rutas propuestas `GET /api/v1/lotes/{id}/frutas` y `GET /api/v1/frutas/{id}`; `mock/grupos.json` y `mock/grupo.json` pasan a `frutas.json` y `fruta.json`; alertas y estaciones con `id_fruta`.

**Verificado:** la página carga sin errores de JavaScript en Chrome sin interfaz, en horizontal (1920 × 1080) y vertical (1080 × 1920). **No verificado:** en la Raspberry Pi ni con la API real (el backend sigue en v2; ver `docs/avance/pendientes.md`, sección 1b).

## 5. Qué se verificó y qué no

**Verificado:**
- La sintaxis del JavaScript de `app.js`, `sim.js` y `api.js`.
- `prototipo3-simple`: se ejecutó el código en Node con un documento simulado, durante 400 pasos de reloj acelerado. Recorre E1 a E4, el registro y el grupo siguiente; también la falla de cinta, el corte de E3 y la baja de confianza. Esa prueba encontró y corrigió un error que habría roto la página al iniciar.
- `api.js`: se probaron sus tres modos con un `fetch` simulado y se comprobó que arma bien cada dirección.
- Los JSON de ejemplo: se revisó que los números sean coherentes entre sí (tamaños según diámetro, categorías que suman el total, detalle igual al primer grupo de la lista).
- `frontend/vertical/`: se tomaron capturas de ambas copias con Edge en modo sin ventana, a 1080 × 1920 (vertical) y 1920 × 1080 (horizontal). En vertical se corrigieron textos cortados en la tarjeta E1, filas cortadas en el historial y la altura de las tarjetas con 4 o 5 frutas. En horizontal se ven igual que los originales.
- `frontend/index.html` (sección 4.5), con Chrome sin ventana en un Mac, abriéndolo como archivo (`file://`, como en el kiosko):
  - Capturas a 1920 × 1080 y 1080 × 1920: se ve igual que `vertical/prototipo2` y la tipografía carga desde `fonts/`.
  - Sin errores en la consola.
  - Prueba automática en tiempo real comparada con el original: el grupo recorre E1 → E4 igual; con falla de cinta se detiene y no avanza de fase; al reanudar continúa. También con la falla **a mitad de un traslado**: queda quieto en ese punto y al reanudar sigue desde ahí hasta E2.
  - CPU de Chrome durante 40 s (dos rondas, alternadas): original 15,9 % y 16,6 % de un núcleo; nuevo 12,4 % y 12,2 %. Una página vacía usa 1,6 %, así que el trabajo propio de la pantalla bajó de ~14,7 % a ~10,7 % (cerca de 27 % menos).
- Limpieza y salida del grupo (sección 4.6), con el mismo método:
  - Estilos calculados y posiciones idénticos antes y después de la limpieza del CSS (544 elementos, ambas orientaciones).
  - Seguimiento cada 100 ms de un grupo completo, de E4 hasta que el siguiente llega a E1, en 1920 × 1080 y 1080 × 1920: el grupo nunca invade la tarjeta del grupo en curso, se desvanece antes de cruzar el final de la cinta y entra desde fuera por la izquierda. Sin errores de JavaScript.

**No verificado:**
- El diseño vertical solo se vio en capturas a 1080 × 1920; falta verlo en el monitor real (distancia de lectura y tamaño de letra).
- Nada se ha probado en la Raspberry Pi. La medición de CPU se hizo en un Mac: sirve para comparar antes y después, no indica cuánto usará la Pi.
- `api.js` no se ha probado contra una API real, porque los endpoints aún no existen.
- Ninguna pantalla usa todavía `api.js`.

## 6. Qué necesita cada persona

> **Lista histórica:** los puntos siguientes se escribieron antes de completar
> la API v3. No usar la solicitud de “construir endpoints” ni los pasos v2 como
> tareas activas. La conexión física actual y las adaptaciones por estación se
> describen en la [guía de integración](../integracion/guia-api-e5.md).

| Persona | Qué se necesita | Referencia |
|---|---|---|
| **Gabriel** | Revisar la forma de las respuestas (`frontend/api.js`, comentario del encabezado, y `frontend/mock/`) y construir los endpoints con esa forma. Confirmar un punto: en `estaciones.json`, la entrada de E6 incluye `estado_cinta` y `falla_mecanica_detectada`. | `docs/plan/rol-a-backend.md`, días 3 y 4 |
| **Maicol** | Confirmar los contratos v2 con las otras estaciones y pedir a E3 los **rangos reales de diámetro** para pequeño, mediano y grande. | `docs/plan/rol-b-integracion.md`, día 1 |
| **Todos** | Confirmar si el monitor de la demo estará vertical. El diseño ya está decidido. | Sección 4.4 |

## 7. Decisiones abiertas

1. ~~**Qué diseño usar.**~~ Decidido el 18 de noviembre: `prototipo2`, con la cinta animada (sección 4.5).
2. **Rangos de tamaño de E3.** El dashboard simulado (`sim.js`) usa cortes provisorios: pequeño por debajo de 92 mm, mediano de 92 a 111 mm y grande desde 112 mm. El ejemplo del equipo (40 mm, mediano) no calza con ellos; hay que usar los valores reales que informe E3.
3. **Quién calcula las anomalías.** Hoy el navegador las calcula (`sim.js`); en el plan, las calcula el backend. Al conectar la API, el dashboard solo debe mostrar lo que entregue el servidor.
4. **Orientación del monitor.** Es probable que sea vertical. `frontend/index.html` ya funciona en ambas orientaciones (detecta sola, o se fuerza con `?orientacion=`).
5. **Qué datos llegan realmente.** Los contratos v2 aún no están confirmados por las otras estaciones. La pantalla se ajustará cuando se conozcan; mientras, todo dato simulado está en `sim.js`. La cinta hoy avanza con tiempos simulados; con datos reales deberá seguir los mensajes de E6 (`id_grupo_en_cinta`) y de cada estación.

## 8. Próximos pasos del dashboard

Según `docs/plan/rol-c-dashboard.md`:

1. ~~Decidir el diseño y dejar `frontend/index.html` igual al elegido.~~ Hecho (4.5).
2. ~~Separar el código de la pantalla en archivos (`app.js` y `sim.js`).~~ Hecho (4.5). Falta que la pantalla lea los datos con `api.js` (primero con `?mock=1`).
3. Conectar tabla de grupos, indicadores y tarjetas de estación a la API (consulta cada 3 a 5 segundos), cuando Gabriel entregue los endpoints.
4. Panel de alertas, estado de cada estación y vista de trazabilidad de un grupo.
5. Script de kiosko y pruebas en el monitor y en la Raspberry Pi.

## 9. Historial de commits

**Rama `feat/c-dashboard-prototipo2`** (PR #11): `prototipo2` como dashboard, separado en archivos y optimizado para la Pi; después, limpieza final del frontend, corrección visual de la cinta en horizontal y desvanecimiento al salir.

**Rama `feat/c-prototipo-v2-contratos`** (mergeada en el PR #7):

| Commit | Mensaje |
|---|---|
| `2573f10` | agrega prototipo 3 simple del dashboard como referencia |
| `3215f74` | renombra calibre a tamano en prototipo 2 según contrato v2 |
| `72e20a8` | agrega capa de datos api.js y ejemplos de respuesta del dashboard |
| `34e0c09` | agrega registro de avance del dashboard |
| `726ab14` | agrega versiones de prototipo 2 y 3 adaptables a monitor vertical |
| `8ff6908` | actualiza registro de avance con las versiones para monitor vertical |

### 9.1 Vistas de navegación y lectura detallada (2 de diciembre de 2026)

- Se reorganizó `frontend/index.html` en vistas navegables por hash: resumen ejecutivo, línea y estaciones, producción, calidad, trazabilidad, alertas y sistema/simulación.
- Se agregó menú lateral plegable en escritorio y navegación adaptable en pantallas pequeñas. Los enlaces actualizan la vista y permiten volver con el historial del navegador.
- En trazabilidad, seleccionar el ID abre el detalle de la mandarina con calidad, defectos, diámetro, categoría y alertas. El listado permite recorrer hasta 100 registros recientes.
- El centro de alertas permite filtrar por estación y prioridad. El resumen mantiene ritmo, rechazo y estado operativo visibles por separado.
- Los datos continúan siendo producidos por el simulador local; estas vistas no implican que el dashboard ya consuma el historial real de la API.

### 9.2 Galería E1 e historial de comunicaciones HTTP

- Se agregaron las vistas **Imágenes E1** y **Comunicaciones HTTP** al menú del dashboard.
- La galería consulta los archivos reales almacenados por la API; indica claramente cuando no hay imágenes o no es posible conectarse. Actualiza la lista cada 15 segundos mientras está abierta.
- La vista de comunicaciones muestra los cinco últimos `POST` de ingesta, su estación, ruta, resultado, duración y payload JSON plegable. El payload solo se conserva en memoria y se omite si supera 64 KiB.
- La recepción de imágenes se documenta como una solicitud multipart separada después de registrar la mandarina E1. La API acepta JPEG, PNG y WebP de hasta 10 MiB y conserva las 500 más recientes.
- Antes de integrar estaciones físicas, E1 debe implementar la carga multipart y la API debe quedar restringida a la red local; la galería queda vacía hasta recibir archivos reales.

### 9.3 Avisos en tiempo real en Línea y estaciones (15 de diciembre de 2026)

- Nuevo apartado **Avisos en tiempo real** bajo la línea, en la vista **Línea y estaciones**. Cada alerta nueva entra arriba a la izquierda, queda unos segundos con una barra que se acorta y se desvanece: informativas 12 s, de atención 20 s y críticas (falla) 40 s. Se muestran como máximo 6 a la vez; si llega una séptima, la más antigua sale antes.
- Detecta lo nuevo comparando con las alertas que ya vio (por `id` en vivo). Al abrir el dashboard solo muestra las que llegaron hace menos de lo que dura un aviso, para no llenar la pantalla con alertas antiguas. Las alertas que E5 no repite (una activa por tipo y mandarina) tampoco se repiten aquí.
- En vivo se actualiza con el aviso en vivo (SSE) o la consulta de respaldo cada 5 s; con `?sim=1` muestra las alertas simuladas, por ejemplo la falla de cinta.
- Accesibilidad: la lista es `role="log"` con `aria-live="polite"`; con «reducir movimiento» del sistema, los avisos aparecen y desaparecen sin animación.
- Verificado con Chrome sin ventana contra la API local: dos avisos enviados con la página abierta aparecieron al instante y el informativo desapareció antes que el de atención; en `?sim=1`, la falla de cinta apareció como aviso crítico. No se probó en el monitor de la Pi ni en modo vertical.

### 9.4 Mandarinas descartadas por E2 (15 de diciembre de 2026)

- E2 puede informar `descartada: true` cuando su servo saca la naranja de la cinta. El dashboard la muestra como **«Descartada en E2»** en la columna Categoría del historial, «Rechazo (descartada en E2)» y «Descarte en E2: Sí» en su detalle, y «Servo: Descartada» en la tarjeta de E2 en la línea.
- El indicador de rechazo (Resumen y Calidad) cuenta las rechazadas por E4 más las descartadas por E2, sobre las mandarinas terminadas: por ejemplo «1 de 3 mandarinas terminadas · 1 descartada en E2». La mezcla por categoría sigue siendo solo la de E4.
- Verificado con Chrome sin ventana contra la API local. No se probó con E2 real: falta que E2 envíe el campo (`docs/integracion/integracion-e2.md`).

### 9.5 Las descartadas por E2 se retiran de Línea y estaciones (15 de diciembre de 2026)

- Cuando E2 informa `descartada: true`, la mandarina se ve marcada en **Línea y estaciones** durante 8 s: la tarjeta de E2 dice «Servo: Descartada: sale de la línea», el recuadro de la mandarina en curso dice «Descartada por el servo de E2» y en la cinta aparece tachada, sin avanzar. En el último 0,6 s se desvanece y luego se retira: la tarjeta de E2 queda «Esperando la siguiente mandarina» y la mandarina sale de la cinta y del recuadro en curso.
- Solo se retira de esta vista: sigue en **Trazabilidad** («Descartada en E2 · Rechazada») y en el % de rechazo. Si después llega una lectura de E3 o E4 (el servo no la sacó), se muestra como cualquier otra mandarina.
- Los 8 s se cuentan desde la lectura de E2 con la hora del servidor; al abrir el dashboard, una descartada antigua ya aparece retirada.
- Verificado con Chrome sin ventana contra la API local: marcada a los 3 s, desvaneciéndose a los 7,7 s y retirada a los 10 s; Trazabilidad la conserva. No se probó en el monitor de la Pi ni con E2 real.
