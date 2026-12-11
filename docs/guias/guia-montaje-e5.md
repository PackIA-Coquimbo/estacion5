# Guía paso a paso — Montar la Estación 5 (E5)

**Para qué sirve:** dejar armada E5 (la Raspberry Pi con la API) y la red de la línea, de cero o después de desarmar todo, sin tener que leer el plan completo.
**Basada en:** `docs/plan/plan-conexiones.md`, `docs/avance/registro-conexiones.md` y `docs/integracion/guia-api-e5.md` del repo `PackIA-Coquimbo/estacion5` (revisados el 11 de diciembre de 2026, `main` en `f56dc9a`).

> **Cómo leerla**
> - Haz los pasos **en orden**. Cada uno termina con **✅ Comprueba**: no sigas si eso falla; mira la sección 9 (Problemas comunes).
> - Los comandos van en bloques grises: cópialos tal cual.
> - **⏳ POR CONFIRMAR** = todavía no está decidido. No lo inventes: pregúntalo al equipo.
> - **Nunca** escribas contraseñas en esta guía ni en el repo. Van en el grupo del equipo.

---

## 0. Resumen en 30 segundos

- E5 = **una Raspberry Pi 5 (4 GB)**, nombre `e5-pi`, usuario `packia`, IP fija **`192.168.0.10`**.
- La API de E5 corre en Docker en el puerto **`8000`**. Las estaciones le envían datos a `http://192.168.0.10:8000/api/v1/ingest/eX`.
- **Todo va por cable de red (RJ45).** No se usa Wi-Fi para las estaciones (decisión del 4 de diciembre). El Wi-Fi del router queda solo para los notebooks del equipo.
- La línea **funciona sin internet**. Internet solo se necesita para instalar o actualizar la Pi.
- La cinta lleva **una mandarina a la vez**, sin cajas.

Estado al 11 de diciembre: router listo, Pi con la API funcionando (2 de diciembre) y **estaciones ya conectadas en la jornada anterior**: cada una tiene su IP y se comprobó que sus mensajes llegan a E5. ⏳ Falta anotar qué equipo y conexión quedó en cada estación y si la IP se reservó en el router o se puso a mano en el equipo.

---

## 1. Materiales

| Material | Para qué | Estado |
|---|---|---|
| Raspberry Pi 5 de 4 GB | Computador de E5 | ✅ |
| Fuente oficial USB-C 27 W | Alimentar la Pi (una fuente débil causa reinicios) | ⏳ POR CONFIRMAR que sea la oficial |
| microSD **nueva** de marca, 32 GB o más (A1/A2) | Sistema de la Pi | ✅ La del 2/12. ⚠️ La del 27/11 está **dañada: no usarla** |
| microSD de repuesto | Por si falla la principal | ❌ Falta |
| Adaptador microSD a USB/SD | Grabar la tarjeta en un notebook | ✅ |
| Router TP-Link Archer AX1800 + su fuente | Crea la red `192.168.0.x` | ✅ |
| Switch D-Link DES-1005A (5 puertos) + su fuente | Más puertos de red. **No es router y no se configura** | ✅ Llegó el 4/12 |
| Cables de red RJ45 | 1 WAN (internet U, opcional), 1 Pi, 1 router-switch, 1 por estación (E1, E2, E3, E4, E6) y 2 de repuesto = **9** | ❌ Hay 2. Largo según distancias ⏳ |
| Monitor + cable **micro-HDMI a HDMI** | Pantalla del dashboard de E5 | ✅ |
| Teclado (y mouse) USB | Instalación y emergencias | ✅ Teclado |
| Notebook del equipo | Configurar el router, entrar por SSH, probar | ✅ |
| Adaptador USB a LAN (notebook de E4) | E4 por cable | ✅ Probado el 4/12 |
| Ethernet Shield / W5500 o notebook puente para E6 | E6 (Arduino) no tiene red | ⏳ POR DECIDIR con E6 |
| Tubos PVC, abrazaderas, tees | Ordenar cables bajo la cinta | ✅ (codos y uniones ⏳) |
| Batería RTC para la Pi 5 | Que la hora no se pierda al apagar sin internet | ⏳ POR CONFIRMAR (ver paso 8.3) |
| Relé + baliza con sirena | Alarma de E5 | ⏳ POR CONFIRMAR: aún no está en el plan de montaje |

---

## 2. Qué va conectado a qué

### 2.1 Dibujo

```text
   Red de la U (opcional, solo para instalar/actualizar)
            │ cable
            ▼
   ┌──────────────────────────────┐
   │ ROUTER TP-Link  192.168.0.1  │
   │  WAN ◄─ red de la U          │
   │  LAN1 ─────────────► Raspberry Pi 5 (E5)  192.168.0.10 ──micro-HDMI──► Monitor
   │  LAN2 ─────────────► E2  192.168.0.12
   │  LAN3 ─────────────► E3  192.168.0.13
   │  LAN4 ──┐                    │
   └─────────┼────────────────────┘
             │ cable
             ▼
   ┌──────────────────────────────┐
   │ SWITCH D-Link DES-1005A      │
   │  P1 ◄─ cable del router      │
   │  P2 ─────────────► E1  192.168.0.11
   │  P3 ─────────────► E4  notebook puente (adaptador USB-LAN) 192.168.0.14 ──USB──► Arduino E4
   │  P4 ─────────────► E6  192.168.0.16  (Arduino: shield o puente ⏳)
   │  P5   libre (repuesto / notebook de pruebas)
   └──────────────────────────────┘
```

### 2.2 Tabla de conexiones

| Equipo | IP | Se enchufa en | Tipo de equipo |
|---|---|---|---|
| Router | `192.168.0.1` | — | TP-Link AX1800 |
| **Pi E5** | **`192.168.0.10`** | **Router LAN 1** | Raspberry Pi 5 |
| E1 | `192.168.0.11` | Switch | Notebook con RJ45 |
| E2 | `192.168.0.12` | Router LAN 2 | Raspberry Pi |
| E3 | `192.168.0.13` | Router LAN 3 | Raspberry Pi |
| E4 | `192.168.0.14` | Switch | Arduino por USB a notebook puente con adaptador USB-LAN |
| E6 | `192.168.0.16` | Switch | Arduino; ⏳ shield/W5500 o notebook puente |
| Switch | — | Router LAN 4 | D-Link DES-1005A |

**Reglas que no se rompen:**
- El cable del switch va a un **puerto LAN** del router, **nunca al WAN**.
- **Nunca** conectes un puerto del switch a otro puerto del mismo switch (bucle: se cae toda la red).
- Da lo mismo el puerto exacto: la IP va amarrada a la **MAC** del equipo, no al puerto. La tabla sirve para ordenarse.
- Etiqueta cada cable **en ambos extremos**: `E5-Pi`, `E1`, `E2`, … `Router-Switch`.

### 2.3 La Pi por dentro

| Conector de la Pi 5 | Qué va |
|---|---|
| Puerto Ethernet (RJ45) | Cable a **Router LAN 1** |
| USB-C (power) | Fuente 27 W. **Se enchufa al final** |
| micro-HDMI 0 (el más cercano al USB-C) | Monitor |
| USB | Teclado / mouse |
| Ranura microSD (por debajo) | microSD. **Poner y sacar solo con la Pi desenchufada** |

---

## 3. Paso 1 — Router (solo si está reseteado o es nuevo)

> Hoy el router ya está configurado. Haz este paso solo si alguien lo reseteó o no hay acceso. Detalle completo: sección 3 del plan.

1. Enchufa el router. Si quieres internet, conecta el cable de la red de la U al puerto **WAN** (azul/“Internet”).
2. Conecta el notebook al Wi-Fi del router o por cable a un LAN, y abre **`http://192.168.0.1`** (o `http://tplinkwifi.net`).
3. Revisa o deja así:

| Ajuste | Valor |
|---|---|
| Modo | Router (“This router is independent of my modem”) |
| Internet | Dynamic IP |
| IP del router | `192.168.0.1` / `255.255.255.0` |
| Rango DHCP | **`192.168.0.10` – `192.168.0.249`** (si no incluye la .10 no deja reservarla) |
| Reserva | MAC `2C:CF:67:24:38:7B` → `192.168.0.10` (descripción `E5 Raspberry Pi`) |
| Wi-Fi | `PackIA-Linea` / `PackIA-Linea-5G`, solo para notebooks |
| Actualización automática y reinicio programado | Desactivados |

4. Respaldo: **System Tools → Backup** y guárdalo fuera del repo.

✅ **Comprueba:** el notebook abre `http://192.168.0.1` y entra con la clave de administrador (está en el grupo del equipo).

---

## 4. Paso 2 — Instalar la Pi desde cero

> Hazlo solo si la microSD es nueva o hay que reinstalar. Si la Pi ya enciende con la API funcionando, salta al **Paso 3**.

### 4.1 Grabar la microSD (en el notebook)

1. Instala **Raspberry Pi Imager** (`raspberrypi.com/software`).
2. Elige **Raspberry Pi 5** → **Raspberry Pi OS (64-bit)** → la microSD (⚠️ revisa que sea la microSD: se borra completa).
3. En **personalizar / editar ajustes**:

| Opción | Valor |
|---|---|
| Hostname | `e5-pi` |
| Usuario | `packia` |
| Contraseña | La del grupo del equipo |
| Wi-Fi | **No configurar** |
| Zona horaria | `America/Santiago` |
| Teclado | `latam` o `es` |
| SSH | **Activado**, con contraseña |

4. Espera a que termine **escribir y verificar**. Saca la tarjeta.

### 4.2 Primer arranque

1. microSD en la Pi (con la Pi desenchufada).
2. Cable de red Pi → **Router LAN 1**. Monitor y teclado opcionales.
3. Enchufa la fuente al final. Espera **3 a 5 minutos** sin tocar nada.

✅ **Comprueba** (en la Pi con teclado, o en el router en *Clients*):

```bash
hostname -I
```

Debe mostrar `192.168.0.10`. Si sale vacío u otra IP, reinicia una vez (`sudo reboot`): el 2/12 la `.10` apareció recién en el segundo arranque.

### 4.3 Entrar por SSH desde el notebook

En el notebook (Windows: PowerShell; Mac/Linux: Terminal):

```bash
ssh-keygen -R 192.168.0.10      # solo si la Pi fue reinstalada (borra la huella vieja)
ssh packia@192.168.0.10
```

Primera vez: escribe `yes`. La contraseña no se ve al escribirla (es normal).

✅ **Comprueba:** aparece `packia@e5-pi:~ $`.

### 4.4 Actualizar e instalar git y Docker (necesita internet en el router)

Todo dentro de la sesión SSH:

```bash
sudo systemctl stop packagekit                   # evita que el actualizador del escritorio bloquee apt
sudo apt update && sudo apt full-upgrade -y      # 10-20 minutos
sudo dmesg | grep -iE "i/o error|ext4-fs error"  # NO debe mostrar nada (si muestra, la microSD está mala)
sudo apt install -y git
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
exit
```

Vuelve a entrar (`ssh packia@192.168.0.10`) y:

```bash
docker --version
docker compose version
```

✅ **Comprueba:** los dos muestran un número de versión.

### 4.5 Bajar el proyecto y levantar la API

```bash
cd ~
git clone https://github.com/PackIA-Coquimbo/estacion5.git estacion5-backend
cd estacion5-backend
cp .env.example .env
sed -i 's/^API_BIND_ADDRESS=.*/API_BIND_ADDRESS=0.0.0.0/' .env
grep API_ .env                                   # debe decir API_BIND_ADDRESS=0.0.0.0 y API_PORT=8000
docker compose -f docker-compose.yml up -d --build
```

- La primera vez tarda varios minutos (descarga Python para ARM64).
- `API_BIND_ADDRESS=0.0.0.0` y no `192.168.0.10`: con la IP fija, si Docker arranca antes de que el router le entregue la IP a la Pi, la API queda detenida después de un reinicio (`cannot assign requested address`). Las estaciones igual usan `http://192.168.0.10:8000`.
- ⚠️ **No te saltes el `.env`.** Sin él la API solo responde dentro de la Pi.
- Usa siempre `-f docker-compose.yml` en la Pi (sin el modo desarrollo).

✅ **Comprueba en la Pi:**

```bash
docker compose ps                                # "backend" en running / healthy
curl -s http://192.168.0.10:8000/api/v1/sistema  # devuelve un JSON (CPU, disco, temperatura)
```

---

## 5. Paso 3 — Probar E5 desde un notebook

Notebook conectado por cable a un puerto libre (o al Wi-Fi `PackIA-Linea`):

```bash
ping 192.168.0.10
```

Debe responder en **pocos milisegundos**. Si da más de 1000 ms, revisa cable y puerto (pasó el 2/12). En Mac/Linux corta con `Ctrl+C`.

```bash
curl http://192.168.0.10:8000/api/v1/sistema
```

(En Windows PowerShell escribe `curl.exe` en vez de `curl`.)

En el navegador, escribiendo **`http://`** (no `https://`):

| Dirección | Qué debe verse |
|---|---|
| `http://192.168.0.10:8000/` | El dashboard de E5 |
| `http://192.168.0.10:8000/docs` | La documentación de la API con las rutas de ingesta |

> Nota: `/docs` carga sus estilos desde internet. **Sin internet puede verse en blanco** aunque la API funcione bien. Para probar sin internet usa `curl` o el dashboard.

**Prueba de reinicio:** en la Pi `sudo reboot`, espera 2 minutos sin tocar nada y recarga `http://192.168.0.10:8000/`.

✅ **Comprueba:** vuelve a abrir solo.

---

## 6. Paso 4 — Simulador (probar la red sin estaciones)

En el notebook, dentro de la carpeta del repo, una sola vez:

**Windows (PowerShell):**
```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

**Mac / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Correr:

```bash
python tools/simulador.py --url http://192.168.0.10:8000 --frutas 50
```

- **201** = aceptado. **422** = llegó pero el formato está mal (la red funciona). **Error de conexión / timeout** = problema de red.
- Ver los mensajes llegando en la Pi: `cd ~/estacion5-backend && docker compose logs -f` (salir con `Ctrl+C`).
- Pruebas extra del plan: `--falla-cinta`, `--sin-e3`, `--baja-confianza`, `--duplicados`, y carga con `--frutas 200 --velocidad 5`.

✅ **Comprueba:** 50 mandarinas sin errores de conexión. Anota el resultado en `docs/avance/registro-conexiones.md` (Fase 3 la corrió Maicol; ⏳ falta su registro).

---

## 7. Paso 5 — Conectar el switch y las estaciones

> **Ya se hizo en la jornada anterior.** Repite esta sección solo si se cambia o reinstala el equipo de una estación, o para comprobar una que dejó de enviar.

### 7.1 Switch

1. Enchufa la fuente del switch.
2. Cable **Router LAN 4 → cualquier puerto del switch**.

✅ **Comprueba:** se encienden las luces de ese puerto en el router y en el switch.

### 7.2 Cada estación (repetir con E1, E2, E3, E4, E6)

1. Cable del equipo de la estación a su puerto (tabla 2.2). Enciéndelo.
2. Saca la **MAC del puerto por cable** (no la del Wi-Fi):

| Equipo | Comando |
|---|---|
| Raspberry Pi / Linux | `cat /sys/class/net/eth0/address` |
| Windows | `getmac /v` (fila “Ethernet” o la del adaptador USB-LAN) |
| Mac | `ifconfig` (línea `ether` del adaptador por cable) |
| Arduino con shield/W5500 | La define el programa (`byte mac[] = {...}`); debe ser única |
| Cualquiera | Router → **Advanced → Network → DHCP Server** (lista de clientes) |

3. En el router: **Advanced → Network → DHCP Server → Address Reservation → Add**, MAC → IP de la tabla 2.2, descripción `E1`, `E2`…
4. Reinicia el equipo de la estación (o su red) para que tome la IP.
5. Desde el equipo de la estación:

```bash
ping 192.168.0.10
```

6. Prueba de envío (desde la estación o un notebook con el repo; cambia `e6`/`E6` por la estación):

**Mac / Linux / Pi:**
```bash
curl -X POST http://192.168.0.10:8000/api/v1/ingest/e6 \
     -H "Content-Type: application/json" \
     --data-binary @docs/formato_datos/E6.json
```

**Windows PowerShell:**
```powershell
curl.exe -X POST http://192.168.0.10:8000/api/v1/ingest/e6 -H "Content-Type: application/json" --data-binary "@docs/formato_datos/E6.json"
```

7. Respaldar el router y anotar MAC e IP en el registro (sección 8.1 de `registro-conexiones.md`).

✅ **Comprueba:** `ping` responde y el `POST` devuelve **201**. La prueba definitiva es que **el equipo real** de la estación envíe su mensaje.

**Lo que se le entrega a cada estación:**
- Cable al puerto asignado, sin Wi-Fi. IP fija reservada en el router (no configurarla a mano).
- `POST http://192.168.0.10:8000/api/v1/ingest/eX`, encabezado `Content-Type: application/json`.
- Formato: `docs/formato_datos/EX.json` (contrato v3, un mensaje por mandarina). Guía: `docs/integracion/guia-api-e5.md`.
- Si no hay respuesta: guardar el mensaje y reintentar el **mismo JSON** (sin cambiar el timestamp).

**Casos especiales:**
- **E4:** Arduino por USB a un notebook; el notebook corre el programa puente (serial → HTTP, lo escribe E4) y va por cable con adaptador USB-LAN. La reserva `.14` se hace con la **MAC del adaptador**. Notebook sin suspensión y con Wi-Fi apagado. Detalle: `docs/integracion/puente-e4-notebook.md`.
- **E6:** ⏳ POR DECIDIR: Ethernet Shield/W5500 sobre el Arduino (usa pines 10-13 y el 4 si tiene SD; revisar que no choquen con motores/sensores) **o** notebook puente como E4.
- **E1:** notebook con RJ45; falta conectarlo por cable y que envíe su mensaje real.
- **E3:** Raspberry Pi; ya envió un `POST` con `201` el 4/12; falta que su programa envíe el mensaje real.

---

## 8. Paso 6 — Uso diario

### 8.1 Encender (en este orden)

1. Router → esperar **2 minutos**.
2. Switch.
3. Raspberry Pi → esperar **2 minutos** (la API arranca sola).
4. Monitor de E5.
5. Equipos de las estaciones.

✅ **Comprueba:** desde un notebook `curl http://192.168.0.10:8000/api/v1/sistema` responde, y `http://192.168.0.10:8000/api/v1/estaciones/estado` muestra las estaciones.

**Si la API no levantó sola** (en la Pi):

```bash
cd ~/estacion5-backend
docker compose -f docker-compose.yml up -d
docker compose ps                                # backend: running / healthy
docker compose logs --tail 30                    # solo si no aparece running: ver el error
```

### 8.2 Dashboard en el monitor de E5

En la Pi (con monitor y teclado, en el escritorio):

```bash
chromium --kiosk http://192.168.0.10:8000/
```

- Usa la IP, **no `localhost`**: la API escucha solo en `192.168.0.10` (así está en el `.env`), por eso `localhost` no responde ni dentro de la Pi.
- Si `chromium` no existe, usa `chromium-browser`.
- Sin datos reales, modo simulado: `chromium --kiosk "http://192.168.0.10:8000/?sim=1"`.
- Si la orientación sale mal, agrega `?orientacion=vertical` o `?orientacion=horizontal`.
- Salir del kiosko: `Alt+F4`.

### 8.3 Revisar la hora

Sin internet, la Pi no puede corregir su reloj, y la hora se usa para los registros de cada mandarina.

```bash
date
```

Si la hora está mal: ⏳ POR CONFIRMAR si se instala la batería RTC de la Pi 5. Mientras tanto, corrígela a mano antes de partir (ejemplo):

```bash
sudo date -s "2026-12-11 10:30:00"
```

### 8.4 Apagar (en este orden)

1. Equipos de las estaciones.
2. Pi: `sudo shutdown -h now` y esperar a que se **apague la luz verde**. ⚠️ Nunca desenchufarla encendida (daña la microSD y la base de datos).
3. Monitor, switch y router.

### 8.5 Comandos útiles (dentro de `~/estacion5-backend`)

| Para qué | Comando |
|---|---|
| ¿Está corriendo la API? | `docker compose ps` |
| Ver mensajes en vivo | `docker compose logs -f` |
| Últimos 5 mensajes recibidos | `curl http://192.168.0.10:8000/api/v1/sistema/comunicaciones` |
| Detener la API | `docker compose -f docker-compose.yml down` |
| Actualizar a lo último de `main` (con internet) | `git pull && docker compose -f docker-compose.yml up -d --build` |
| Temperatura (sobre 80 °C es demasiado) | `vcgencmd measure_temp` |
| IP de la Pi | `hostname -I` |
| Respaldo de la base | `docker compose -f docker-compose.yml exec backend python tools/backup_db.py --destino /backups` |

---

## 9. Problemas comunes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `http://192.168.0.1` no abre | Notebook en otra red o con VPN | Conectarse por cable o a `PackIA-Linea`, apagar VPN |
| Nadie sabe la clave del router | — | Reset (botón ~10 s) y rehacer el Paso 1. Anotar la clave nueva en el grupo |
| `hostname -I` vacío o sin `.10` | Primer arranque / reserva no tomada | `sudo reboot`. Revisar la reserva por MAC `2C:CF:67:24:38:7B` y el rango DHCP desde `.10` |
| `ssh`: *Connection refused* | SSH no activado | En la Pi: `sudo raspi-config` → Interface Options → SSH → Enable |
| `ssh`: *Connection timed out* | IP equivocada o cable | Revisar luces del puerto y `hostname -I` |
| `ssh`: *REMOTE HOST IDENTIFICATION HAS CHANGED* | Pi reinstalada | En el notebook: `ssh-keygen -R 192.168.0.10` |
| `Could not get lock ... packagekitd` | El actualizador del escritorio está usando apt | `sudo systemctl stop packagekit` y repetir |
| `could not resolve host` | Sin internet o red lenta | Revisar el cable WAN, reintentar; `ping 192.168.0.1` debe dar pocos ms |
| `Input/output error` o `Read-only file system` | **microSD dañada** | Cambiar la microSD. Regrabarla no sirve |
| `docker: permission denied` | Falta aplicar el permiso | `exit` y volver a entrar por SSH |
| La API abre en la Pi pero no desde el notebook | `API_BIND_ADDRESS` quedó en `127.0.0.1` en `.env` | `grep API_BIND .env`, cambiar a `0.0.0.0` y `docker compose -f docker-compose.yml up -d` |
| Después de reiniciar la Pi la API no responde y `docker compose ps -a` muestra `Exited (255)` | `API_BIND_ADDRESS=192.168.0.10`: Docker arrancó antes de que la Pi tuviera esa IP | Cambiar a `API_BIND_ADDRESS=0.0.0.0` en `.env` y `docker compose -f docker-compose.yml up -d` |
| `ERR_SSL_PROTOCOL_ERROR` | El navegador puso `https://` | Escribir `http://` explícito |
| `/docs` en blanco | Sin internet (carga estilos en línea) | Normal offline. Probar con `curl` o el dashboard |
| La API responde **422** | El mensaje no cumple el contrato v3 | Leer la respuesta: dice qué campo falla |
| Se cae toda la red al conectar el switch | Bucle: switch conectado consigo mismo | Sacar ese cable |
| La Pi se reinicia o anda lenta | Fuente débil o calor | Fuente oficial 27 W; `vcgencmd measure_temp` |
| Ping de más de 1000 ms al router | Cable o puerto malo | Cambiar cable o puerto LAN |

---

## 10. Pendientes que afectan el montaje

| Pendiente | Quién |
|---|---|
| Conseguir 7 cables de red más (y medir largos siguiendo el recorrido bajo la cinta) | Todos |
| Cómo se conecta E6 (shield/W5500 o notebook puente) | Con E6 |
| microSD de repuesto (y a futuro SSD por USB) | Todos |
| Batería RTC para la hora sin internet | Todos |
| Relé y baliza de E5: cómo y dónde se conectan | Todos |
| Fuente oficial 27 W de la Pi | Todos |
| Registrar los resultados de la Fase 3 (simulador) | Maicol |
