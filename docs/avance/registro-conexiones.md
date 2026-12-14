# Registro de avance — Conexiones de la línea

**Jornadas:** 18, 25 y 27 de noviembre y 2, 4 y 11 de diciembre de 2026, en la universidad · **Plan que se sigue:** [`docs/plan/plan-conexiones.md`](../plan/plan-conexiones.md)
**Última actualización:** 2026-12-11, E2 conectada y probada de punta a punta (hora de Chile)

> Registro de lo que se hizo en cada fase del plan de conexiones, lo que salió distinto a lo planeado y lo que falta. **Sin contraseñas.** Las claves se guardan en el grupo del equipo.

> Para repetir el montaje o integrar estaciones, sigue la
> [guía operativa v3](../integracion/guia-api-e5.md). Este documento es el
> registro de la última sesión física anotada (27/11/2026), no una comprobación
> en vivo del estado actual de la Raspberry Pi.

---

## 1. Resumen

- ✅ **Fase 1 (router): lista, rehecha el 25 de noviembre.** Se olvidó la clave de administrador y hubo que volver a fábrica y configurarlo de nuevo (sección 3). Quedan por confirmar algunos ajustes (sección 6).
- ✅ **Fase 2 (Pi + API): lista el 2 de diciembre.** Con una microSD nueva, la Pi arrancó con la IP fija `192.168.0.10`, se instalaron Docker y la API, y la API responde desde un notebook en `http://192.168.0.10:8000/docs` y vuelve sola después de reiniciar la Pi. (El 27 de noviembre la microSD anterior quedó dañada; ver sección 4.)
- ⏳ **Fase 4 (estaciones reales): en curso.** E2 conectada y probada de punta a punta el 11/12 (sección 8.6). Lo que falta está en la sección 8.
- ⚠️ **La API no volvía sola tras reiniciar la Pi** con `API_BIND_ADDRESS=192.168.0.10`. Corregido el 11/12 con `0.0.0.0` (sección 8.6); falta repetir la prueba de reinicio.
- Fases 3 y 5 a 7: ver el plan.

## 2. Jornada 1 (18 de noviembre) — Router

| Paso | Resultado |
|---|---|
| 1.2 Conexión física | Router y Pi a la corriente. Cable de red de la U al puerto **WAN**. |
| Estado inicial | El router **venía configurado de antes**: Wi-Fi con otro nombre y clave de administrador desconocida. |
| 1.9 Reset de fábrica | Hecho (botón Reset ~10 s). |
| 1.3 Primer ingreso | Clave de administrador nueva creada. TP-Link ID omitido. |
| 1.4 Asistente | Zona horaria Santiago. Internet: **Dynamic IP**, sin clonar MAC. Smart Connect **desactivado**, cada banda por separado. Actualización automática de firmware **desactivada**; no se actualizó el firmware. |
| Aviso "otro router en la red" | Se eligió **"This router is independent of my modem"** (modo router, no Access Point). |
| Internet | ✅ Un notebook en `PackIA-Linea-5G` abre páginas web. |
| 1.6 LAN | IP del router `192.168.0.1` (sin cambios). Plan de direcciones de la sección 2 del plan se mantiene. |
| 1.6 DHCP | Venía con rango `192.168.0.2 – 192.168.0.253`, que incluía las IP fijas. **Cambiado a `192.168.0.100 – 192.168.0.249`.** |
| 1.7 Reinicios | Actualización automática y reinicio programado desactivados. |
| 1.8 Respaldo | Hecho. ⚠️ Ya no sirve: guarda la clave de administrador olvidada (ver sección 3). |

En esa jornada no se avanzó con la Pi: no había lector de microSD y había un solo cable de red (ocupado en el WAN). Se había acordado usar un pendrive y Wi-Fi provisoria, pero el 25 se resolvió de otra forma (sección 4).

## 3. Jornada 2 (25 de noviembre) — Router otra vez

| Paso | Resultado |
|---|---|
| Problema | **Nadie recordaba la clave de administrador** creada el 18. Se probó con la del Wi-Fi, sin éxito. |
| Decisión | Reset de fábrica y configurar de nuevo. **No se usó Restore** con el respaldo del 18, porque traería la misma clave olvidada. |
| 1.9 Reset de fábrica | Hecho. |
| 1.3 Primer ingreso | Clave de administrador nueva creada. ⚠️ Confirmar que quedó anotada en el grupo del equipo. |
| 1.4 Asistente | Internet: **Dynamic IP** con **"Use Default MAC Address"** (sin clonar). Actualización automática **desactivada**. Wi-Fi `PackIA-Linea` / `PackIA-Linea-5G` con la misma clave de antes. |
| Wi-Fi | ✅ Notebooks conectados a `PackIA-Linea-5G` y entrando a `tplinkwifi.net` con la clave nueva. |
| Lista de clientes | En esta versión del firmware no apareció **Network Map**; la lista de equipos se vio en **Advanced → Network → DHCP Server**. |
| 1.6 DHCP | ⚠️ Por confirmar que se volvió a cambiar el rango a `192.168.0.100 – 192.168.0.249` (de fábrica viene `.2 – .253`). |
| 1.7 Reinicios | ⚠️ Por confirmar el reinicio programado desactivado. |
| 1.8 Respaldo | ⏳ Pendiente hacer uno nuevo. |

## 4. Fase 2 — Pi en la red (en curso)

**Cambio respecto de lo acordado el 18:** apareció un **adaptador SD** para la microSD y llegaron **2 cables de red** y el teclado. Por eso se volvió al plan original: sistema **en la microSD** (sin pendrive) y Pi **por cable** en el LAN 1.

| Paso | Resultado |
|---|---|
| 2.1 Grabar la microSD | ✅ Hecho con Raspberry Pi Imager en un notebook Windows del equipo, usando el adaptador SD. Raspberry Pi 5 · Raspberry Pi OS (64-bit) · SSH activado con contraseña. Windows pidió instalar un controlador de **Raspberry Pi Limited** (se aceptó). Se borró el proyecto anterior que tenía la tarjeta. |
| Ajustes del Imager | ⚠️ **Por confirmar** el nombre del equipo y el usuario que quedaron. Durante la grabación se escribieron `Estacion5PackIA` (hostname) y `pack_ia` (usuario); lo recomendado por el plan es `e5-pi` y `packia`. También falta confirmar si se configuró el Wi-Fi `PackIA-Linea-5G`. |
| 2.2 Primer arranque | ❌ **No se hizo:** la microSD grabada **no se alcanzó a poner en la Pi**, así que la Pi todavía no ha arrancado con el sistema nuevo. El cable de la Pi se conectó al **LAN 1** del router. |
| 2.3 Encontrarla en la red | ❌ La Pi no apareció en la lista de DHCP Server (solo dos notebooks). Era esperable sin la microSD. Además, el **cable de red de la Pi resultó malo**. |

**Se detuvo aquí** para seguir el plan en orden y no resolverlo con un atajo. Se retoma otro día con un cable bueno.

**Siguientes pasos al cierre del 25** (hechos el 27, ver abajo): confirmar los pendientes del router (sección 6) → **poner la microSD en la Pi** (ranura por debajo de la placa) → cable bueno de la Pi al LAN 1 → encender y esperar 3–5 min → 2.3 encontrarla en DHCP Server (MAC de Raspberry Pi empieza con `2C:CF:67`, `D8:3A:DD`, `DC:A6:32`, `E4:5F:01`, `28:CD:C1` o `B8:27:EB`) → 2.4 SSH → 2.5 reservar `192.168.0.10` con la MAC **cableada** → respaldo del router → 2.6 Docker → 2.7 API → 2.8 y 2.9 pruebas.

### Jornada 3 (27 de noviembre) — Pi en la red

| Paso | Resultado |
|---|---|
| Primer intento | La Pi encendía (luz verde fija) pero no daba imagen ni aparecía en el router. |
| Diagnóstico | Sin la microSD, la Pi mostró su pantalla de diagnóstico: **Raspberry Pi 5 de 4 GB**, bootloader del 2025-05-08, fuente **USB-PD 5000 mA** (correcta), HDMI correcto y MAC cableada `2C:CF:67:24:38:7B`. Así se descartaron monitor, cable HDMI y fuente. |
| 2.2 Primer arranque | ✅ Al volver a poner la microSD (la primera vez no estaba bien insertada) arrancó Raspberry Pi OS con escritorio. |
| Ajustes del Imager | ✅ Confirmados: hostname **`e5-pi`** y usuario **`packia`**, como dice el plan. |
| 2.3 Encontrarla en la red | ✅ `hostname -I` mostró `192.168.0.189` (asignada por DHCP). |
| 2.4 SSH | ✅ `ssh packia@192.168.0.189` desde un notebook. |
| 2.5 Reservar la IP | El router rechazó la reserva con *"Enter an IP address within the IP address pool"*: **solo permite reservar dentro del rango**. Se cambió el rango a **`192.168.0.10 – 192.168.0.249`** (el primer intento no se guardó porque el router cortó la conexión al guardar) y se reservó `192.168.0.10` para `2C:CF:67:24:38:7B`. Tras `sudo reboot`, ✅ `hostname -I` muestra `192.168.0.10` y se entra con `ssh packia@192.168.0.10`. Como la reserva usa la MAC cableada, la Pi está conectada **por cable**. |
| 1.8 Respaldo | ✅ Respaldo nuevo del router (27/11), guardado fuera del repo. El navegador lo marca como "descarga no segura" porque el router usa http; es normal. |
| 2.6 Primera actualización | ❌ `sudo apt full-upgrade` falló a la mitad: `dpkg: unrecoverable fatal error … Input/output error`, `Illegal instruction` y después `Read-only file system`. El sistema bloqueó la microSD en solo lectura por errores de escritura; los comandos quedaban pegados. Causa probable: la tarjeta mal asentada (al inicio de la jornada la Pi no la detectaba) o un fallo de la tarjeta. |
| Recuperación | Se apagó la Pi a la fuerza y se **regrabó la microSD** con el Imager (mismos ajustes: `e5-pi`, `packia`, SSH). Windows ofreció "examinar y reparar bootfs" al ponerla; se omitió porque el Imager la borra entera. |
| Segundo arranque | El primer inicio quedó en consola de texto con inicio de sesión automático y **sin red** (`hostname -I` vacío, `eth0` en `DOWN`). Con `sudo reboot` arrancó el escritorio y la red. |
| 2.6 Actualización | ✅ `sudo apt update && sudo apt full-upgrade -y` terminó sin errores, desde la terminal de la propia Pi. `dmesg` sin errores de disco: tarjeta de 30 GiB detectada y montada en lectura y escritura. |
| 2.6 Docker | ❌ git se instaló, pero la instalación de Docker (`get.docker.com`) falló: `dpkg returned an error code (2)` y otra vez `Read-only file system`. |
| Diagnóstico de la tarjeta | `mount` mostró la raíz en **`emergency_ro`** y `dmesg` mostró muchos `Buffer I/O error on device mmcblk0p2`, `Journal has aborted` y al final un `I/O error … (READ)`. **La microSD está dañada** (falla al escribir y ya también al leer). No es la fuente (5 A correcta), ni el cable, ni la configuración. |
| Decisión | Se apagó la Pi y **se descartó la microSD** (marcarla como dañada para que nadie la reutilice). Se retoma otro día con **una microSD nueva**. |

**Qué queda hecho y no hay que repetir:** router configurado, rango DHCP `.10 – .249`, reserva de `192.168.0.10` para la MAC de la Pi (va con la placa, no con la tarjeta) y respaldo del router del 27.

**Qué hay que repetir con la tarjeta nueva:** 2.1 grabar con el Imager (Raspberry Pi 5, Raspberry Pi OS 64-bit, `e5-pi`, `packia`, SSH, `America/Santiago`) → 2.2 arrancar (si el primer inicio queda en consola sin red, `sudo reboot`) → comprobar `hostname -I` = `192.168.0.10` → `ssh-keygen -R 192.168.0.10` en el notebook antes de entrar por SSH → 2.6 actualización y Docker → 2.7 `.env` y API → 2.8 y 2.9 pruebas. Después de la actualización, revisar `dmesg | grep -iE "i/o error|ext4-fs error"`.

### Jornada 4 (2 de diciembre) — Pi con la API

| Paso | Resultado |
|---|---|
| 2.1 Grabar la microSD nueva | ✅ Con el Imager, mismos ajustes (`e5-pi`, `packia`, SSH, `America/Santiago`). Windows no ofrecía "Expulsar" en la ranura SD interna; se sacó después de "Write Successful". |
| 2.2 Arranque | ✅ La tarjeta se puso con la Pi desenchufada. Arrancó al escritorio. `hostname -I` no mostró la `.10` en el primer intento; tras reiniciar, ✅ `192.168.0.10`. La reserva del 27 siguió funcionando sin tocar el router. |
| 2.6 Actualización | ✅ `sudo apt update && sudo apt full-upgrade -y` terminó rápido (la imagen era reciente) y sin errores de disco. |
| 2.6 Docker, primer intento | ❌ `Could not get lock … held by process … (packagekitd)` y `The package cache file is corrupted`: el actualizador automático del escritorio estaba usando apt al mismo tiempo. Se resolvió con `sudo systemctl stop packagekit` y `sudo apt-get update`. |
| 2.6 Docker, segundo intento | ❌ `curl: (6) Could not resolve host: download.docker.com`: corte momentáneo de la red de la U. `ping` a `8.8.8.8`, `google.com` y `download.docker.com` respondían, pero con **2000–4000 ms** (red de la U muy lenta). |
| 2.6 Docker | ✅ Instalado al reintentar (`curl -fsSL https://get.docker.com \| sh`, `usermod -aG docker`, reinicio). |
| 2.7 API | ✅ Repo clonado en `~/estacion5-backend`, `.env` con `API_BIND_ADDRESS=192.168.0.10` (`API_PORT=8000` sin cambios), `docker compose -f docker-compose.yml up -d --build`. El contenedor quedó **healthy**. |
| 2.8 Prueba desde un notebook | ✅ `http://192.168.0.10:8000/docs` abre desde un notebook en la red de la línea. El navegador mostró primero `ERR_SSL_PROTOCOL_ERROR` porque intentó `https://`; hay que escribir `http://` explícitamente (la API no usa HTTPS). |
| 2.9 Prueba de reinicio | ✅ Después de `sudo reboot`, `/docs` volvió a abrir sola, sin levantar nada a mano. |
| Actualización de la API | Ese mismo día entró a `main` el PR #25 (galería de imágenes de E1 y logs HTTP, con una dependencia nueva). En la Pi: `git pull` y `docker compose -f docker-compose.yml up -d --build`. ✅ Aplicado en la Pi el mismo día (confirmado por Christian; no se registró la salida de `docker compose ps`). |

## 5. Material

| Material | Estado |
|---|---|
| Cables de red | 2 en uso: WAN y Pi (LAN 1), ambos funcionando el 27. Falta uno por estación después. |
| Adaptador SD para la microSD | ✅ Disponible |
| Teclado USB | ✅ Disponible |
| Switch | ✅ D-Link DES-1005A (5 puertos 10/100, no administrable), llegó el 2026-12-04 |

## 6. Pendientes

| Pendiente | Prioridad |
|---|---|
| **Fase 3:** prueba de red con el simulador desde los notebooks (`--frutas 50` por Wi-Fi 5 GHz, 2,4 GHz y cable) y anotar resultados. | Alta |
| Probar un mensaje real: `POST /api/v1/ingest/e6` con `docs/formato_datos/E6.json` desde un notebook (debe responder `201`). | Alta |
| Más adelante: evaluar un **SSD por USB** para la Pi (más durable para Docker y la base de datos) y tener una segunda tarjeta o pendrive grabado como respaldo. | Media |
| Confirmar que la **clave de administrador nueva** está en el grupo del equipo. | Alta |
| Revisar en el router: reinicio programado desactivado y Hide SSID desactivado. | Media |
| **Fase 4:** completar la tabla de la sección 8.1 con cada estación y resolver lo de la sección 8.4. | Alta |
| Repetir la prueba de reinicio de la Pi (`sudo reboot`) con `API_BIND_ADDRESS=0.0.0.0` y confirmar que la API vuelve sola. | Alta |
| ~~Corregir el plan (pasos 4.2, 4.4 y Fase 5) para solo cable~~ | ✅ Actualizado el 2026-12-04 |
| Anotar la versión del firmware del router. | Baja |
| Probar un notebook en `PackIA-Linea` (2,4 GHz). | Baja |
| ~~Corregir `conexion-estaciones.md`: usaba `192.168.10.10`, la red real es `192.168.0.x`~~ | ✅ Corregido |

## 7. Registro de configuración (sección 13 del plan)

| Dato | Valor |
|---|---|
| Red del router (IP / máscara) | `192.168.0.1` / `255.255.255.0` |
| Rango DHCP automático | `192.168.0.10 – 192.168.0.249` (desde el 27; la `.10` reservada para la Pi) |
| Nombre Wi-Fi 2,4 GHz / 5 GHz | `PackIA-Linea` / `PackIA-Linea-5G` |
| Modo del router | Router (WAN = red de la U, Dynamic IP, MAC por defecto) |
| Dónde están guardadas las contraseñas | Grupo del equipo (⚠️ confirmar la clave de administrador nueva) |
| Respaldo del router (fecha) | 2026-11-27, fuera del repo (el del 2026-11-18 quedó obsoleto) |
| Versión del firmware del router | Sin anotar |
| Equipo | Raspberry Pi 5 de **4 GB** de RAM (bootloader 2025-05-08), fuente oficial USB-PD de 5 A |
| Sistema de la Pi | Raspberry Pi OS (64-bit) en una microSD nueva, grabado el 2026-12-02 (la anterior quedó dañada el 27/11) |
| API en la Pi | `~/estacion5-backend`, Docker Compose con `.env` (`API_BIND_ADDRESS=0.0.0.0` desde el 11/12, `API_PORT=8000`); responde en `http://192.168.0.10:8000` |
| Hostname de la Pi | `e5-pi` |
| Usuario de la Pi | `packia` |
| MAC de la Pi (cable) | `2C:CF:67:24:38:7B` |
| IP de la Pi | `192.168.0.10`, reservada en el router |

## 8. Fase 4 — Estaciones reales (en preparación)

Lo que se necesita para hacer la Fase 4 del plan ([sección 6 del plan](../plan/plan-conexiones.md)). Se completa a medida que cada estación responde. **Sin contraseñas.**

> **Decisión (2026-12-04): todas las estaciones se conectan por cable de red (Ethernet, RJ45). No se usa Wi-Fi para las estaciones.** Ese día llegó un switch **D-Link DES-1005A** (5 puertos 10/100, no se configura), así que hay puertos para todas. Esto reemplaza el Wi-Fi provisorio del paso 4.2 del plan.

### 8.1 Datos de cada estación (tabla 4.1 del plan)

| Estación | Equipo que envía los datos | ¿Puerto de red (RJ45)? | Distancia al router (por el recorrido del cable) | Puerto asignado | MAC | IP reservada | `ping` a la Pi | `POST` con `201` |
|---|---|---|---|---|---|---|---|---|
| E1 | Notebook | Sí | ⏳ | Switch | — | `192.168.0.11` | ⏳ | ⏳ |
| E2 | Raspberry Pi (`pi-master`, usuario `icci`) | Sí | ⏳ | Router LAN 2 | `88:A2:9E:43:81:37` | `192.168.0.12` ✅ | ✅ (2026-12-11, en ambos sentidos) | ✅ (2026-12-04 y 2026-12-11, también con su programa real) |
| E3 | Raspberry Pi | Sí | ⏳ | Router LAN 3 | Reservada en el router ⏳ anotar | `192.168.0.13` ✅ | ⏳ | ✅ (2026-12-04, desde la Raspberry de E3) |
| E4 | Arduino por USB a un notebook puente ([detalle](../integracion/puente-e4-notebook.md)) | Sí, con adaptador USB a LAN | ⏳ | Switch | `9C:69:D3:9A:09:6C` (adaptador USB a LAN, "Ethernet 2") | `192.168.0.14` ✅ | ⏳ | ✅ (2026-12-04, desde el notebook de E4) |
| E6 | Arduino | No (Arduino UNO sin red) | — | USB directo a la Pi (PR #32) | — | Sin IP | — | ⏳ |

### 8.2 Preguntas para cada estación

Mensaje para el responsable de cada estación:

> Para conectarlos a E5 por cable de red necesitamos saber:
> 1. ¿Qué equipo envía los datos (PC, notebook, Raspberry, ESP32 o Arduino, y qué modelo)?
> 2. ¿Ese equipo tiene puerto de red RJ45?
> 3. ¿Dónde va a estar en la línea?

Si no lo saben, se revisa el equipo en persona: un PC o una Raspberry Pi casi siempre tienen puerto RJ45; muchos notebooks no y necesitan un adaptador USB a LAN; un ESP32 o un Arduino UNO no tienen puerto RJ45 y necesitan un módulo o shield Ethernet (por ejemplo W5500) o un equipo puente.

La distancia se mide con huincha (o a pasos) desde el router o el switch hasta la estación, **siguiendo el recorrido del cable** por el piso bajo la cinta, no en línea recta. Sirve para saber el largo de cada cable.

### 8.3 Cómo se reparten los puertos

| Equipo | Puertos | Uso |
|---|---|---|
| Router TP-Link | LAN 1 | Pi (E5) |
| | LAN 2 y LAN 3 | E2 y E3, que envían datos de cada fruta |
| | LAN 4 | Cable al switch |
| Switch D-Link DES-1005A | 1 puerto | Cable al router |
| | 3 puertos | E1, E4 (notebook puente) y E6 |
| | 1 puerto | Libre (repuesto o notebook de pruebas) |

Las reglas de la Fase 5 del plan aplican igual: el cable del router va a un puerto LAN (nunca al WAN), no se conecta un puerto del switch a otro del mismo switch, y la reserva de IP va con la MAC, no con el puerto. El Wi-Fi del router queda solo para los notebooks del equipo.

### 8.4 Lo que falta conseguir o decidir

| Qué | Para qué | Estado |
|---|---|---|
| Switch | Puertos para todas las estaciones | ✅ D-Link DES-1005A (llegó el 2026-12-04) |
| 6 cables de red: E1, E2, E3, E4, E6 y router-switch, más 2 de repuesto | Conexiones de la sección 8.3; el largo sale de las distancias de 8.1 | ❌ Hoy hay 2, ambos en uso (WAN y Pi) |
| Adaptador USB a LAN para el notebook de E4 | Conexión por cable de E4 | ⏳ Confirmar que está disponible |
| Cómo se conecta E6: Ethernet Shield o módulo W5500 para el Arduino, o notebook puente como E4 | E6 no tiene puerto de red | ✅ Resuelto: USB directo a la Pi con `tools/lector_e6.py` (PR #32); no usa cable de red ni IP |
| Qué equipo usa E1, E2 y E3 y si tiene puerto RJ45 | Completar 8.1 | ✅ E1 notebook, E2 y E3 Raspberry Pi, todos con RJ45 |
| Responsable y momento para conectar cada estación | Hacer los pasos 4.3 a 4.5 del plan con cada una | ⏳ Acordar |

### 8.5 Avance del 2026-12-04

- **API caída al empezar:** desde el notebook `/docs` daba `ERR_CONNECTION_REFUSED` y `docker compose ps` salía vacío (el contenedor no estaba corriendo; no se sabe quién lo bajó). Docker está habilitado al arranque (`systemctl is-enabled docker` → `enabled`).
- **`--build` falla en la línea:** `docker compose -f docker-compose.yml up -d --build` dio `network is unreachable` al descargar `python:3.11-slim`, porque la red de la línea no tiene internet. Se levantó sin `--build` (`docker compose -f docker-compose.yml up -d`) con la imagen ya construida. Regla: en la línea no se usa `--build`; actualizar la API (`git pull` y reconstruir) requiere conectar la Pi a internet.
- **E3:** conectada por cable al router, con su MAC reservada en `192.168.0.13`. El `POST` a `/api/v1/ingest/e3` con `E3.json` respondió `201` (`"status":"success"`, `lectura_id` 1291). En la Raspberry de E3, `hostname -I` muestra `192.168.0.13` y su envío de prueba respondió `success`. El primer `POST` del log salió desde `192.168.0.124` (otro equipo); falta ver en el log de E5 un `POST` desde `192.168.0.13`, anotar la MAC y que el programa de E3 envíe su mensaje real.
- **E4:** el notebook puente (Windows) tomó `192.168.0.14` por el adaptador USB a LAN (`9C:69:D3:9A:09:6C`) y su envío de prueba respondió `success`. En el Símbolo del sistema (CMD) `Invoke-RestMethod` no existe: usar PowerShell, o `curl` con las comillas internas como `\"`. Falta el programa puente real (Arduino → serial → HTTP).
- **E2:** MAC `88:A2:9E:43:81:37` reservada en `192.168.0.12`, pero `eth0` aparece `NO-CARRIER` / `state DOWN`: no llegaba señal por el cable (problema físico de cable, conector o puerto). Resuelto en la línea: después `hostname -I` mostró su IP y el envío de prueba respondió `success`.
- **Simulador:** en el log aparecieron `POST` a todas las rutas desde `192.168.0.174` (PC de Maicol, una sola conexión): era una prueba anterior del simulador; en los 5 minutos siguientes no llegó nada más. Esos datos simulados quedaron en la base de la Pi.
- **Log:** para ver solo las estaciones, `docker logs packia_estacion5_api 2>&1 | grep -E "192.168.0.1[1-6]:"` (cuidado con el nombre del contenedor: con un error de tipeo el `grep` oculta el aviso y no muestra nada).
- **Actualización de la API a `f56dc9a`** (PR 29, dashboard integrado): con el cable desconectado y la Pi en un Wi-Fi con internet, `git pull` y `docker compose -f docker-compose.yml build`; luego Wi-Fi apagado, cable puesto y `docker compose -f docker-compose.yml up -d`. El `up` va con el cable puesto porque la API escucha en `192.168.0.10`.
- **Pendientes:** confirmar la hora de la Pi (sin internet no sincroniza el reloj y `docker logs --since` puede fallar; solución de fondo: pila para el RTC); decidir si se limpia la base antes del ensayo general; conectar E1 y definir E6.

### 8.6 Avance del 2026-12-11 — E2

- **E2 conectada por cable:** desde E5, `ping` a `192.168.0.12` responde con la MAC `88:a2:9e:43:81:37`; desde E2, `ping` a `192.168.0.10` en 0,2 ms.
- **Acceso a E2 desde E5:** por SSH con llave, sin contraseña (`ssh icci@192.168.0.12`), con permiso del equipo de E2. Se agregó la llave pública de E5 (`e5-pi->e2`) a `~/.ssh/authorized_keys` de `icci`. Para quitar el acceso, borrar esa línea en E2.
- **API caída después de un reinicio de la Pi (12:34):** el contenedor quedó en `Exited (255)` con `failed to bind host port 192.168.0.10:8000/tcp: cannot assign requested address`. Docker arrancó antes de que el router le entregara la IP a la Pi y no reintenta ese error, aunque el servicio tiene `restart: unless-stopped`. La prueba del 2/12 salió bien por casualidad del orden de arranque; probablemente es también la causa de la caída del 4/12.
- **Corrección:** en el `.env` de la Pi, `API_BIND_ADDRESS=0.0.0.0` (antes `192.168.0.10`) y `docker compose -f docker-compose.yml up -d`. La API queda en `0.0.0.0:8000` y las estaciones siguen usando `http://192.168.0.10:8000`. ⏳ Falta repetir la prueba de reinicio.
- **Prueba simple desde E2:** `POST /api/v1/ingest/e2` con un mensaje v3 → `201` (`lectura_id` 1305), visto en el log de E5 desde `192.168.0.12`.
- **Prueba con el programa real de E2:** E2 corre el servicio `estacion2.service` (`src/station_listener.py`), que arranca solo, tiene `E5_API_URL=http://192.168.0.10:8000` y reintenta si E5 está caída. Se dejaron fotos de prueba de E2 en su bandeja `/dev/shm/estacion2_inbox/` con un manifiesto (`id_lote` `PRUEBA-E2`, `id_fruta` `E2-IMG-0001` y `E2-IMG-0002`), como lo haría E1. E2 las calificó (`mal_estado`, 100 %, 117–180 ms), envió `calidad_visual: "baja"` a E5 con `201` y E5 las muestra en `/api/v1/frutas/{id}`. En el monitor, E2 se vio conectada.
- **"Conectada" en el dashboard** significa que la estación envió un mensaje en los últimos 30 s (`SEGUNDOS_SIN_SENAL`), no que tenga cable. Sin mandarinas pasando, E2 aparece `sin_senal` aunque la red esté bien.
- ⚠️ **El programa de E2 mueve su servo con cada análisis**, también en las pruebas (45° descarte y vuelta a 0°). Antes de probar con fotos, revisar que la zona del servo esté despejada y avisar al equipo de E2.
- **Para coordinar entre E1 y E2:** cómo entrega E1 las fotos en la bandeja de E2 (hoy se pusieron a mano) y cuántas por mandarina: el programa de E2 espera 3 (`expected_photos: 3`, marca `complete: false` con 2) y su guía `PRODUCCION-RASPBERRY.md` dice 2.
- **Datos de prueba en la base:** lote `PRUEBA-E2` con `E2-0001`, `E2-0002`, `E2-IMG-0001` y `E2-IMG-0002`.
- **E3:** la API tiene una lectura de E3 del 9/12 (`E3-0008`) que no está anotada en este registro.

### 8.7 Listo cuando (del plan)

- [ ] La tabla 8.1 está completa.
- [ ] Cada estación está conectada por cable y hace `ping` a la Pi desde su equipo real.
- [ ] Cada estación envía al menos un mensaje que la API responde con `201`.
