# E4 — Conexión del Arduino a E5 mediante un notebook puente

**Decisión de Christian, 3 de diciembre de 2026.** La Estación 4 usa un Arduino
sin red propia. Para que sus decisiones lleguen a E5, el Arduino se conecta por
USB a un notebook, y ese notebook es el que habla con la API de la Raspberry Pi
por la red de la línea.

Este documento describe la conexión y los cuidados. El programa puente lo
escribe el equipo de E4; aquí no se incluye código.

## 1. Esquema

```text
┌──────────────┐  USB (serial)  ┌──────────────────────────┐  USB→LAN + cable  ┌──────────────┐  cable  ┌──────────────────────────┐
│ Arduino (E4) │ ─────────────▶ │ Notebook puente          │ ────────────────▶ │ Router       │ ──────▶ │ Raspberry Pi 5 (E5)      │
│              │                │ programa serial → HTTP   │                   │ 192.168.0.1  │         │ API 192.168.0.10:8000    │
└──────────────┘                │ IP reservada 192.168.0.14│                   └──────────────┘         └──────────────────────────┘
                                └──────────────────────────┘
```

1. **Arduino → notebook:** el Arduino escribe por el puerto serie USB una línea
   por mandarina con su decisión.
2. **Programa puente (en el notebook):** un programa (por ejemplo en Python)
   lee el puerto serie, arma el JSON del contrato v3 de E4
   ([`docs/formato_datos/E4.json`](../formato_datos/E4.json)) y lo envía con
   `POST http://192.168.0.10:8000/api/v1/ingest/e4`.
3. **Notebook → router:** el notebook se conecta a un puerto LAN del router (o
   del switch) con un **adaptador USB a LAN** y un cable de red.
4. **Router → Pi:** la API de E5 responde `201` si aceptó el mensaje.

El Arduino no necesita Ethernet Shield ni Wi-Fi. Si E4 necesita consultar datos
de otras estaciones (por ejemplo `GET /api/v1/frutas/{id_fruta}`), esa consulta
también la hace el notebook y le pasa al Arduino lo que necesite por el mismo
puerto serie.

## 2. Red del notebook

| Dato | Valor |
|---|---|
| Conexión | Cable, con adaptador USB a LAN, a un puerto LAN del router o del switch |
| IP | `192.168.0.14` (la de E4), reservada en el router por la MAC **del adaptador USB a LAN** |
| Destino | `http://192.168.0.10:8000/api/v1/ingest/e4` |

Para reservar la IP se siguen los pasos de la
[Fase 4 del plan de conexiones](../plan/plan-conexiones.md) (4.3): conectar el
adaptador, buscar su MAC en el router y reservarle `192.168.0.14` con la
descripción `E4`. Ojo: la MAC que sirve es la del adaptador, no la del Wi-Fi
del notebook. Si se cambia el adaptador, cambia la MAC y hay que rehacer la
reserva.

## 3. Cuidados

- **Siempre encendido y sin suspensión.** Durante la línea, el notebook no debe
  suspenderse, hibernar ni apagar la pantalla de forma que corte el USB o la
  red. Dejarlo enchufado a la corriente, desactivar la suspensión y la
  hibernación, y desactivar el ahorro de energía de los puertos USB (en
  Windows: "suspensión selectiva de USB"). Desactivar las actualizaciones
  automáticas que reinician el equipo mientras dure la demo.
- **IP fija por reserva de MAC.** Usar la reserva del router (sección 2). No
  poner una IP manual en el notebook, para no chocar con otra reserva.
- **Desactivar el Wi-Fi si usa cable.** Con Wi-Fi y cable a la vez el notebook
  puede tener dos IP o mandar el tráfico por la red equivocada (por ejemplo la
  de la universidad). Durante la línea, Wi-Fi apagado y solo el cable.
- **Punto único de falla.** Si el notebook se apaga, se suspende, se desconecta
  el USB o el adaptador, o se cierra el programa puente, **E4 deja de informar
  a E5** aunque el Arduino siga funcionando. Recomendado:
  - que el programa puente arranque solo al iniciar sesión y se reinicie si se
    cae;
  - que guarde los mensajes que no pudo enviar y los reintente con el mismo
    JSON, sin cambiar el timestamp (como pide la sección 4.4 del plan);
  - que se reconecte solo si el Arduino se desenchufa y vuelve;
  - revisar en el dashboard o en `GET /api/v1/estaciones/estado` que E4 siga
    enviando.
- **Puerto serie ocupado.** Solo un programa puede abrir el puerto serie a la
  vez. Cerrar el Monitor Serie del IDE de Arduino antes de iniciar el puente.

## 4. Prueba

Desde el notebook puente, con el cable conectado y el Wi-Fi apagado:

1. `ping 192.168.0.10` responde.
2. Enviar el ejemplo del contrato (PowerShell):
   ```powershell
   curl.exe -X POST http://192.168.0.10:8000/api/v1/ingest/e4 -H "Content-Type: application/json" --data-binary "@docs/formato_datos/E4.json"
   ```
   La respuesta debe ser `201`.
3. Con el programa puente corriendo, una decisión del Arduino aparece en E5
   (`docker compose logs -f` en la Pi muestra el mensaje).
4. Desenchufar y volver a enchufar el USB del Arduino: el puente se recupera
   sin reiniciarlo a mano.
