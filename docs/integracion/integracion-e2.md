# E2 — Informar a E5 las naranjas que descarta el servo

Guía para el equipo de la Estación 2 (calidad visual). Basada en la revisión del
repo [`estacion2`](https://github.com/PackIA-Coquimbo/estacion2) del 15 de
diciembre de 2026 (`main`, commit `b2e4a11`). E5 no modifica código de E2: esta
guía dice **qué** enviar; cómo integrarlo lo decide el equipo de E2.

## 1. El problema

E2 envía a E5 todas las naranjas que califica (`src/e5_client.py`), también las
`mal_estado`, que llegan como `calidad_visual: "baja"`. Pero el servo
(`src/servo_deflector.py`) **saca esas naranjas de la cinta** y el mensaje a E5
no lo dice. Como nunca llegan a E3 ni a E4, en E5:

- quedan **en proceso para siempre**, sin salida;
- **no cuentan como rechazo**: el % de rechazo del dashboard queda en 0 aunque
  E2 haya descartado naranjas;
- al cerrar el lote, la IA las cuenta como incompletas.

## 2. Qué cambia en el mensaje

Un campo nuevo, **opcional**, dentro de `datos`: `descartada`. Contrato en
[`docs/formato_datos/E2.json`](../formato_datos/E2.json) y la sección E2 de
[`docs/formato_datos/README.md`](../formato_datos/README.md#e2).

```json
{
  "id_lote": "LOTE-2026-11-A",
  "id_fruta": "M-0001",
  "estacion": "E2",
  "timestamp": "2026-11-25T10:15:36Z",
  "datos": {
    "calidad_visual": "baja",
    "confianza_visual": 0.93,
    "defectos_detectados": ["defecto_visible"],
    "descartada": true
  }
}
```

- `true` = el servo de E2 **decidió sacar esta naranja** de la cinta.
- `false`, o no enviar el campo = la naranja sigue hacia E3. Los mensajes que
  E2 envía hoy siguen siendo válidos.
- Debe ser un booleano JSON (`true`/`false`). `"true"`, `1` o `null`
  responden `422`.

## 3. Cuándo poner `descartada: true`

El resultado del servo ya está en el `payload` justo antes de enviar a E5: las
tres vías de calificación de `src/station_listener.py`
(`process_pending_oranges`, `process_e5_oranges` y `process_pending_event`)
llaman a `_evaluate_servo` y guardan el resultado en
`payload["servo_action"]` **antes** de `_send_to_e5`.

`descartada` debe ser `true` solo si se cumplen las tres condiciones:

| Condición | Por qué |
|---|---|
| `servo_action["triggered"]` es `True` | El servo decidió descartarla |
| `servo_action["action"]` es `reject`, `waiting_sensor`, `scheduled_hit` o `scheduled_barrier` | `closed` (servo apagándose), `accept` e `ignored_low_conf` no sacan la naranja |
| `servo_action["simulated"]` es `False` | En modo simulado no hay servo: la naranja sigue en la cinta |

Sin servo (`servo_action` ausente) → `false`.

Con sensor o con retardo (`waiting_sensor`, `scheduled_*`), el golpe ocurre
después de enviar el mensaje. Igual se informa `true`: si el golpe falla y la
naranja sigue, E5 lo detecta (sección 5).

## 4. Cambio sugerido en su código

En `src/e5_client.py`, que `build_e2_payload` reciba el dato y lo agregue a
`datos`:

```python
ACCIONES_DE_DESCARTE = {"reject", "waiting_sensor", "scheduled_hit", "scheduled_barrier"}


def fue_descartada(servo_action):
    """True si el servo de E2 saca la naranja de la cinta."""
    if not servo_action:
        return False
    return (
        servo_action.get("triggered") is True
        and servo_action.get("action") in ACCIONES_DE_DESCARTE
        and not servo_action.get("simulated", False)
    )


def build_e2_payload(id_lote, id_fruta, predicted_class, confidence=None,
                     confidence_percent=None, defects=None, timestamp=None,
                     descartada=False):
    ...
    datos = map_prediction_to_e2_datos(...)
    datos["descartada"] = bool(descartada)
    return {..., "datos": datos}
```

Y en `src/station_listener.py`, `_send_to_e5`:

```python
e5_payload = build_e2_payload(
    id_lote=id_lote,
    id_fruta=id_fruta,
    predicted_class=predicted_class,
    confidence=confidence,
    timestamp=payload.get("timestamp_iso"),
    descartada=fue_descartada(payload.get("servo_action")),
)
```

No hace falta nada más: el envío, la cola asíncrona y los reintentos siguen
igual. Como el campo forma parte del JSON, un reintento con el mismo mensaje
sigue sin duplicarse en E5.

## 5. Qué hace E5 con el dato

| Situación | E5 |
|---|---|
| Llega `descartada: true` | Cierra la mandarina como **rechazo**, con salida a la hora del mensaje de E2. El dashboard la muestra como «Descartada en E2» y la cuenta en el % de rechazo |
| Después llega E3 o E4 de esa mandarina | El descarte no se cumplió: alerta «E2 descartó … pero siguió en la línea». Si llega E4, la mandarina queda con la categoría de E4 |
| `descartada: false` o sin el campo | Como hoy: la mandarina sigue en proceso hasta E4 |

En `GET /api/v1/metricas`: `rechazadas` = `rechazadas_e4` + `descartadas_e2`,
sobre `frutas_terminadas` (clasificadas por E4 más descartadas por E2).

## 6. Pruebas

### 6.1 Sin la línea

1. Levantar E5 localmente desde su repo: `docker compose up --build`.
2. Abrir `http://localhost:8000` e iniciar un lote (**Sistema y diagnóstico ›
   Administración de producción**).
3. Enviar E1 y luego E2 con `descartada: true` para la misma `id_fruta`
   (ejemplo de la sección 2, con `base_url = http://localhost:8000`).
4. En **Trazabilidad** la mandarina aparece «Rechazada» con la categoría
   «Descartada en E2»; en **Calidad**, el rechazo la incluye.

### 6.2 En la línea

| # | Prueba | Resultado esperado |
|---|---|---|
| 1 | Pasar una naranja buena | Sigue en proceso hasta E4; E2 con «Servo: Sigue en la línea» |
| 2 | Pasar una naranja mala con el servo activo | El servo la saca; en E5, «Descartada en E2» y el % de rechazo sube |
| 3 | Pasar una mala con `SERVO_MIN_CONF` alto (confianza baja, no se descarta) | Llega `descartada: false`; sigue hasta E4 |
| 4 | Una mala que el servo no logra sacar (por ejemplo, golpe a destiempo) | Al llegar E3, alerta «E2 descartó … pero siguió en la línea» |
| 5 | Servo en modo simulado | `descartada: false` en todas |

Anotar los resultados en
[`docs/avance/registro-conexiones.md`](../avance/registro-conexiones.md).

## 7. Otros puntos del cliente de E2 (recomendaciones)

No bloquean este cambio, pero hacen que E5 pierda naranjas:

- **Naranjas sin fotos legibles:** si ninguna foto se puede leer, hoy no se
  envía nada a E5. Pueden informarlo como error (hoy E5 tiene ruta de errores
  solo para E1; si lo necesitan, se agrega una para E2).
- **Errores 4xx no se reintentan.** Es correcto para `422`, pero un `409`
  significa «no hay lote activo»: si se reintenta después de unos segundos, la
  lectura no se pierde mientras el operador inicia el lote.
- **Cola llena (1000 mensajes):** si E5 está caída mucho tiempo, se descartan
  lecturas. Un aviso visible en E2 ayudaría a notarlo.
