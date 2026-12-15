# E6 — Lector USB de la cinta en la Raspberry Pi de E5

El Arduino de la Estación 6 (cinta) se conecta **por USB a la Raspberry Pi de
E5**. El programa `tools/lector_e6.py` corre en la Pi, lee lo que informa el
Arduino y hace dos envíos a la API:

- **Producción:** el estado de la cinta, como mensajes v3 de E6
  ([`docs/formato_datos/E6.json`](../formato_datos/E6.json)). Lo usan la tarjeta
  E6 y el aviso de cinta detenida.
- **Diagnóstico:** el latido del Arduino (heartbeat `HB` v1) cada 1 s, a
  `POST /api/v1/diagnostico/e6`
  ([`docs/formato_datos/E6-diagnostico.json`](../formato_datos/E6-diagnostico.json)).
  Lo muestra el panel "Estación 6 · Arduino UNO" de **Sistema y diagnóstico**.

**Solo lee.** E5 no controla la cinta: el Arduino sigue funcionando igual,
con o sin el lector.

## 1. Esquema

```text
┌──────────────┐  USB, 9600 baudios  ┌─────────────────────────────────────────────┐
│ Arduino (E6) │ ──────────────────▶ │ Raspberry Pi 5 (E5)                         │
│ motor + LDR  │  E6;AVANZANDO;620   │ tools/lector_e6.py ──▶ API 127.0.0.1:8000   │
│              │  HB;E6;1;...        │   /ingest/e6 + /diagnostico/e6 ──▶ dashboard│
└──────────────┘                     │                                             │
                                     └─────────────────────────────────────────────┘
```

El Arduino (repo `estacion6`, commit `d5c8142`) escribe dos tipos de línea:

```text
E6;<ESTADO>;<lectura del LDR 0-1023>                     al cambiar de estado y cada 1 s
HB;E6;1;seq;uptime_s;estado;motor;pwm;buzzer;ldr;ambiente;margen;haz;frutas;alarmas;t_estado_s;vcc_mv;ram_libre;salud
                                                          cada 1 s (19 campos)
```

El significado de cada campo del latido está en el README de `estacion6`. Una
línea `HB` con otra cantidad de campos u otra versión se descarta.

| Estado del Arduino | Qué pasa en la cinta | Se envía a E5 | El dashboard muestra |
|---|---|---|---|
| `ESPERANDO_LUZ` | Encendida, sin haz de luz | `detenida` | Cinta detenida y última lectura LDR |
| `AVANZANDO` | El LDR recibe luz, avanza | `normal` | Cinta en marcha y última lectura LDR |
| `PARADA` | Una fruta cortó el haz: pausa de 5 s | `normal` | Cinta en marcha y última lectura LDR |
| `REANUDANDO` | Reanuda y espera la luz 1 s | `normal` | Cinta en marcha y última lectura LDR |
| `ALARMA` | La luz no volvió: motor parado y pitidos | `falla_mecanica`, falla `true` | Falla mecánica, lectura LDR y alerta |

`PARADA` se informa como `normal` porque es la pausa de trabajo de cada fruta:
si no, el dashboard mostraría "Cinta detenida" con cada mandarina.
El contrato conserva `lectura_ldr` (0–1023) junto al estado. El lector la envía
al cambiar el estado visible y en el heartbeat de 10 s; mensajes E6 antiguos
sin este campo siguen siendo válidos y el panel muestra "Sin dato".

**Cuándo envía:** de inmediato al cambiar lo que ve el dashboard, y cada 10 s
como *heartbeat*. Si el Arduino deja de escribir por más de 3 s, el lector deja
de enviar y a los 30 s el dashboard muestra E6 "Sin lectura". Si la API no
responde, reintenta cada 2 s. El `id_lote` es el lote más reciente de E5
(se consulta cada minuto); si la base no tiene ningún lote, usa `LINEA-E6`.
Con `--lote` se fija uno.

### Diagnóstico (latido HB)

| Situación | Quién la detecta | Qué envía el lector | Panel de Sistema y diagnóstico |
|---|---|---|---|
| Latido normal | Lector | Cada latido, con `enlace: "ok"` | Luz según `salud`: verde OK, amarilla ALERTA, roja FALLA |
| Sin latido por 3 s (USB suelto, Arduino detenido) | Lector | `enlace: "sin_heartbeat"` cada 1 s | Gris, "Sin latidos del Arduino" y evento |
| No encuentra el puerto o está ocupado | Lector | `puerto_no_encontrado` o `puerto_ocupado` cada 1 s | Gris, con la causa |
| `seq` o `uptime_s` bajan | Lector y E5 | Cuenta un reinicio | Evento y alerta "El Arduino de E6 se reinició" |
| Salto en `seq` | Lector | Suma `latidos_perdidos` | Contador en "Enlace USB" |
| Lector detenido o API reiniciada | E5: 5 s sin diagnóstico | — | Gris, "El lector de la Pi no envía datos" y evento |

Al partir, el lector espera 3 s antes de informar `sin_heartbeat`, porque el
Arduino calibra la luz 2 s antes de su primer latido. E5 guarda el último
latido en memoria, una muestra cada 10 s por 24 h en `muestra_diagnostico_e6`
y los eventos por 7 días en `evento_diagnostico`. Las alertas de desconexión,
reinicio, salud ALERTA y lector sin datos van al lote activo (si no hay lote,
queda solo el evento). La salud FALLA no crea otra alerta: ya la crea el flujo
de producción (`e6_falla_cinta`).

El latido **no dispara los avisos en vivo** del dashboard (`/api/v1/eventos`):
llega cada 1 s y haría recargar todo el dashboard cada segundo sin producción.
El panel de E6 consulta su propia ruta (cada 2 s con Sistema y diagnóstico
abierto). Solo avisa cuando el diagnóstico crea una alerta (desconexión,
reinicio, salud ALERTA o lector sin datos con un lote activo).

## 2. Orden de encendido (importante)

Al encender, el Arduino mide la luz ambiente durante 2 s **con el haz apagado
o tapado** y después emite un pitido. Abrir el puerto USB desde la Pi
**reinicia el Arduino** (vuelve a medir). Si en ese momento el haz está
encendido, la medición queda mal: la cinta puede no arrancar o moverse cuando
algo tapa el sensor.

1. Haz de luz **apagado o tapado**.
2. Arduino conectado por USB a la Pi y fuente de E6 enchufada.
3. Iniciar el lector (o encender la Pi, si el servicio de la sección 4 está
   activo) y esperar el pitido del Arduino.
4. Encender el haz: la cinta arranca.

Repetir este orden si se reinicia la Pi o se desconecta el USB. Reiniciar
solo el lector no debería reiniciar el Arduino (el lector deja la señal DTR
activa al cerrar); hay que confirmarlo en la prueba de la sección 5.

**Seguridad:** el USB de la Pi alimenta el Arduino. Con la fuente de E6
enchufada, la cinta puede moverse al conectar el USB o al encender la Pi.
Manos fuera de la cinta.

## 3. Requisitos en la Pi

- El repositorio en `~/estacion5-backend` con `tools/lector_e6.py`. El lector
  solo usa la biblioteca estándar de Python: no hay que instalar nada ni
  reconstruir Docker. Traer el archivo con `git pull` requiere internet, como
  cualquier actualización de la Pi.
- El Arduino aparece como `/dev/ttyACM0` (Uno original) o `/dev/ttyUSB0`
  (clones con CH340):

  ```bash
  ls /dev/ttyACM* /dev/ttyUSB*
  ```

- El usuario `packia` debe estar en el grupo `dialout` (`groups` lo muestra).
  Si no: `sudo usermod -aG dialout packia` y cerrar sesión.
- Nada más puede tener abierto el puerto: el Monitor Serie del IDE de Arduino,
  por ejemplo, debe estar cerrado.

## 4. Puesta en marcha

**Primera prueba, sin enviar a E5** (muestra los JSON en pantalla):

```bash
cd ~/estacion5-backend
python3 tools/lector_e6.py --dry-run
```

Deben aparecer líneas como `Arduino: AVANZANDO (LDR 620)`, `Salud del Arduino: OK`
y los JSON de producción y de diagnóstico (uno por segundo). Salir
con `Ctrl+C`.

**Enviando a E5:**

```bash
python3 tools/lector_e6.py --url http://127.0.0.1:8000
```

**Arranque automático con la Pi** (servicio de systemd). Crear el archivo
`/etc/systemd/system/packia-lector-e6.service`:

```ini
[Unit]
Description=PackIA E5 - lector USB de la cinta (E6)
After=docker.service

[Service]
User=packia
WorkingDirectory=/home/packia/estacion5-backend
ExecStart=/usr/bin/python3 tools/lector_e6.py --url http://127.0.0.1:8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now packia-lector-e6
journalctl -u packia-lector-e6 -f    # ver lo que hace (Ctrl+C para salir)
```

Si la API todavía no arrancó, el lector reintenta solo. Para detenerlo:
`sudo systemctl stop packia-lector-e6` (y `disable` para que no arranque con la Pi).

## 5. Prueba

| # | Prueba | Resultado esperado |
|---|---|---|
| 1 | `--dry-run` con el Arduino conectado | Una línea `Arduino: ...` por cambio y JSON válidos |
| 2 | Enviando a E5, con el haz encendido | Tarjeta E6 "Conectada" y "Cinta en marcha" |
| 3 | Tapar el haz (fruta) | Sigue "Cinta en marcha" durante la pausa de 5 s |
| 4 | Dejar el haz tapado al reanudar | "Falla mecánica" y una alerta de E6 |
| 5 | Destapar | Vuelve a "Cinta en marcha" |
| 6 | Desconectar el USB | A los 30 s, E6 "Sin lectura"; al reconectar, vuelve sola (repetir el orden de la sección 2) |
| 7 | `sudo systemctl restart packia-lector-e6` | El Arduino **no** pita de nuevo (no se reinició) |
| 8 | `sudo reboot` de la Pi | El lector arranca solo y E6 vuelve a aparecer |
| 9 | Abrir **Sistema y diagnóstico** con todo conectado | Panel de E6 verde, "Salud OK", último latido hace 0–1 s y gráfico del LDR moviéndose |
| 10 | Desconectar el USB | En 3 a 5 s el panel queda gris ("Sin latidos" o "no encontrado") y aparece el evento |
| 11 | Reconectar el USB (orden de la sección 2) | Vuelve a verde; eventos de reconexión y de reinicio del Arduino |
| 12 | Tapar el haz al reanudar | Panel rojo "Salud en FALLA", buzzer "Sonando" |
| 13 | `sudo systemctl stop packia-lector-e6` | A los 5 s, "El lector de la Pi no envía datos"; al iniciarlo, vuelve |

## 6. Problemas comunes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `No se encuentra el Arduino` | USB desconectado o puerto con otro nombre | `ls /dev/tty*`; usar `--puerto /dev/ttyXXX` |
| `Permission denied` al abrir el puerto | `packia` no está en `dialout` | Sección 3 |
| `Device or resource busy` | Otro programa tiene el puerto | Cerrar el Monitor Serie u otro lector |
| Solo `Línea ignorada` con caracteres raros | Velocidad distinta o programa antiguo en el Arduino | Confirmar que tiene cargado el commit `d5c8142` del repo `estacion6` (9600 baudios) |
| Ninguna línea `E6;...` | El Arduino tiene un programa sin el informe | Cargar la versión actual del repo `estacion6` |
| La cinta no arranca con el haz encendido | El Arduino midió la luz ambiente con el haz encendido | Repetir el orden de la sección 2 |
| `E5 rechazó el mensaje a ... (422)` | Contrato distinto entre el lector y la API | Revisar `docs/formato_datos/E6.json`, `E6-diagnostico.json` y `app/schemas.py` |
| Panel de E6 gris con la cinta funcionando | El Arduino tiene el programa anterior, sin latido `HB` | Cargar el commit `d5c8142` del repo `estacion6` |
| `E5 rechazó el mensaje a /api/v1/diagnostico/e6 (404)` | La API de la Pi es anterior a esta versión | `git pull` y `docker compose -f docker-compose.yml up -d --build` |
