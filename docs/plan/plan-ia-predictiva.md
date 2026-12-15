# IA predictiva por lote — Estación 5

**Rama:** `feat/ia-prediccion-lote` · **Estado:** implementado en la rama, pendiente de revisión del equipo · **Fecha:** 15 de diciembre de 2026

> Toca el área de los tres roles: `app/` (Gabriel), `tests/` (Maicol) y `frontend/` (Christian). Hay que revisarlo entre todos antes de fusionar.

## 1. Idea

La IA **no corre mientras la línea trabaja**. Corre cuando un lote termina:

1. El operador finaliza el lote, con el botón **"Finalizar lote y analizar"** o al iniciar uno nuevo.
2. E5 **espera a que todas las mandarinas del lote terminen su recorrido** (que E4 informe su categoría). Mientras tanto, las mandarinas que ya estaban en la cinta siguen guardándose en su lote.
3. Cuando no queda ninguna en proceso, E5 analiza el historial de lotes terminados y produce dos resultados:
   - **Pronóstico del próximo lote:** % de rechazo, mezcla de tamaños y categorías, ritmo, tiempo por 100 mandarinas y defectos más probables, cada uno con su rango.
   - **Clasificador por mandarina:** aprende la relación entre lo que informan E2 y E3 y la categoría final de E4. En los lotes siguientes **predice la categoría de cada mandarina antes de que llegue a E4** y mide cuánto acierta.

## 2. Por qué no servía el pronóstico anterior

- `app/prediccion.py` era una regresión AR(1) que pronosticaba la próxima hora y pedía **24 horas de historial**.
- Se entrenaba a mano (`tools/entrenar_modelo.py`) y se guardaba en `modelo_metricas.json`.
- En la maqueta un lote dura minutos, así que el modelo casi nunca existía y `/api/v1/predicciones` respondía `503`.

**Decisión:** se **reemplaza** por el análisis por lote. Se eliminan `tools/entrenar_modelo.py` y `modelo_metricas.json`.

## 3. Ciclo de un lote

```
activo ──(Finalizar lote / Iniciar nuevo lote)──▶ finalizado
                                                   │
                       prediccion_lote: esperando_frutas  (quedan N mandarinas en proceso)
                                                   │  la última sale por E4, o lleva 60 s sin lecturas
                                                   ▼
                                               analizando
                                                   │
                         lista ◀───────────────────┴──────────────▶ datos_insuficientes / error
```

- **El estado del lote no cambia:** sigue siendo `activo | finalizado | pausado`, para no tocar la restricción de la tabla `lote` en la base que ya existe en la Pi. El "cierre" se representa con la fila de `prediccion_lote` en `esperando_frutas`.
- **Mandarinas que ya estaban en la línea:** si llega E2, E3 o E4 de una mandarina cuyo lote está en `esperando_frutas`, el mensaje se guarda **en el lote de esa mandarina**, aunque ya exista otro lote activo.
- **Mensajes de E6 sin lote activo:** si no hay lote activo pero hay uno en cierre, E6 se guarda en ese lote, porque la cinta sigue llevando las últimas mandarinas.
- **Mandarinas detenidas:** si una mandarina lleva `SEGUNDOS_FRUTA_DETENIDA` (60 s) sin lecturas nuevas, se deja de esperarla. Se informa como **incompleta** y no entra al análisis.
- **Quién dispara el análisis:**
  - la ruta que finaliza el lote, en segundo plano, para responder al tiempo;
  - el monitor que ya revisa las señales cada 5 s.

  Un candado impide que los dos analicen el mismo lote a la vez.
- Si la API se reinicia a mitad del análisis, el monitor lo retoma: también busca los que quedaron en `analizando`.

## 4. Modelos

Están en **Python puro, sin dependencias nuevas**: en la línea no hay internet para reconstruir la imagen con scikit-learn, y con decenas de mandarinas por lote un modelo pesado no aporta. El código está en `app/prediccion.py` y no toca la base: recibe datos y devuelve diccionarios JSON.

### 4.1 Pronóstico del próximo lote: suavizado exponencial simple

- Cada lote terminado se resume en indicadores:
  - % de rechazo;
  - mezcla de categorías (E4) y de tamaños (E3);
  - mandarinas por minuto (de la primera entrada a la última salida);
  - segundos promedio en la línea;
  - % de mandarinas con cada defecto (E2).
- Para cada indicador, el pronóstico es `nivel = α·valor + (1−α)·nivel` recorriendo los lotes del más antiguo al más reciente, con `α = 0,5`. Los lotes recientes pesan más.
- **Rango:** el mismo método pronostica cada lote anterior con los que vinieron antes, que es una validación cronológica. El error absoluto medio de esos pronósticos da el rango `valor ± error`.
- **Mínimo:** `MIN_LOTES_PRONOSTICO` (2) lotes con al menos `MIN_FRUTAS_LOTE_PRONOSTICO` (5) mandarinas clasificadas. Si no se cumple, se informa "Datos insuficientes" con el motivo.

### 4.2 Clasificador por mandarina: Naive Bayes categórico

- **Rasgos:**

  | Rasgo | Origen | Valores |
  |---|---|---|
  | Calidad visual | E2 | `alta \| media \| baja \| defectos_visibles \| revision` |
  | Banda de confianza | E2 | baja < 0,70 ≤ media < 0,85 ≤ alta |
  | Defectos | E2 | con o sin defectos |
  | Tamaño | E3 | `pequeno \| mediano \| grande` |

- **Clase:** `categoria_final` de E4.
- **Cálculo:** cuenta cuántas veces aparece cada valor por categoría, con suavizado de Laplace (α = 1). Un rasgo que falta (por ejemplo, si E3 no informó) simplemente no se usa.
- **Entrenamiento:** usa todas las mandarinas terminadas de los lotes finalizados.
- **Validación:** el lote recién analizado se predice con un modelo entrenado **solo con los lotes anteriores**. Se informa:
  - la exactitud;
  - la de la **clase mayoritaria** como punto de comparación (si la IA no la supera, no está aportando).
- **Uso en vivo:** a las mandarinas de lotes que **no** se usaron para entrenar se les agrega `prediccion_ia` (categoría y probabilidad). Cuando llega E4, se compara y se acumula la exactitud en vivo.
- **Mínimo:** `MIN_FRUTAS_CLASIFICADOR` (30) mandarinas terminadas.

**Umbrales:** están en `app/config.py`: `SEGUNDOS_FRUTA_DETENIDA`, `MIN_LOTES_PRONOSTICO`, `MIN_FRUTAS_LOTE_PRONOSTICO`, `MIN_FRUTAS_CLASIFICADOR` y `ALFA_SUAVIZADO`.

## 5. Base de datos

Tabla nueva `prediccion_lote` (también en `app/script.sql`). SQLAlchemy la crea al iniciar, así que no hace falta migración en la Pi.

| Columna | Contenido |
|---|---|
| `id_lote` | Lote analizado (único; se borra con el lote) |
| `estado` | `esperando_frutas \| analizando \| lista \| datos_insuficientes \| error` |
| `frutas_pendientes` | Mandarinas que aún se esperan |
| `solicitado_en`, `actualizado_en`, `generado_en` | Momentos del ciclo |
| `mensaje` | Explicación para el operador (espera, error) |
| `resultado` | JSON con el resumen del lote, el pronóstico y el clasificador |

"Reiniciar producción" **borra también las predicciones**, igual que los lotes.

## 6. API

| Método | Ruta | Qué hace |
|---|---|---|
| POST | `/api/v1/lotes/{id_lote}/finalizar` | Finaliza el lote y pide el análisis (`202`). Si ya estaba finalizado, devuelve el estado sin repetirlo; a un lote antiguo sin análisis se lo crea |
| POST | `/api/v1/lotes` | Igual que antes, y además pide el análisis del lote que finaliza |
| GET | `/api/v1/lotes` | Agrega `prediccion` (estado del análisis o `null`) a cada lote |
| GET | `/api/v1/lotes/{id_lote}/prediccion` | Estado y resultado del análisis de ese lote |
| GET | `/api/v1/predicciones` | Último análisis pedido (estado, pendientes), último resultado disponible y exactitud en vivo del clasificador. Ya no responde `503` |
| GET | `/api/v1/lotes/{id}/frutas` y `/api/v1/frutas/{id}` | Agregan `prediccion_ia` cuando hay un clasificador vigente |

Ejemplo de `GET /api/v1/predicciones` (resumido):

```json
{
  "estado": "lista",
  "id_lote": "LOTE-20261215-143000Z-1A2B3C4D",
  "frutas_pendientes": 0,
  "mensaje": null,
  "resultado": {
    "version": 2,
    "id_lote": "LOTE-20261215-143000Z-1A2B3C4D",
    "generado_en": "2026-12-15T14:52:10+00:00",
    "lote_analizado": { "frutas": 42, "incompletas": 1, "porcentaje_rechazo": 9.5, "...": "..." },
    "pronostico_proximo_lote": {
      "disponible": true,
      "algoritmo": "suavizado_exponencial_simple",
      "lotes_usados": 3,
      "porcentaje_rechazo": { "valor": 11.2, "min": 7.9, "max": 14.5, "error_medio": 3.3 },
      "frutas_por_minuto": { "valor": 4.1, "min": 3.6, "max": 4.6, "error_medio": 0.5 },
      "mezcla_tamanos": { "pequeno": 21.0, "mediano": 55.4, "grande": 23.6 },
      "defectos_probables": [{ "defecto": "mancha_leve", "porcentaje": 8.3 }]
    },
    "clasificador": {
      "disponible": true,
      "algoritmo": "naive_bayes_categorico",
      "frutas_entrenamiento": 118,
      "validacion": { "evaluadas": 41, "aciertos": 35, "exactitud": 0.854, "exactitud_clase_mayoritaria": 0.61 }
    }
  },
  "en_vivo": { "evaluadas": 12, "aciertos": 10, "exactitud": 0.833 }
}
```

## 7. Dashboard

- **Producción:**
  - "Pronóstico de la próxima hora" pasa a **"Pronóstico del próximo lote"**: rechazo esperado con rango, ritmo, tiempo por 100 mandarinas, mezcla de tamaños, defectos probables y con cuántos lotes y mandarinas se calculó.
  - Nueva tarjeta **"Clasificador IA"**: exactitud de la validación frente a la clase mayoritaria, y exactitud en vivo.
- **Progreso del análisis:** "Esperando 3 mandarinas en proceso…" → "Analizando…" → resultado. El aviso en vivo (SSE) refresca la vista al terminar.
- **Administración de producción:** botón **"Finalizar lote y analizar"**. Los textos del reinicio ya no dicen que el modelo se conserva.
- **Detalle de una mandarina:** "Predicción IA" frente a la categoría real de E4.
- `?mock=1` usa `frontend/mock/predicciones.json`.

## 8. Límites honestos

- Con pocos lotes el pronóstico es débil. Por eso se muestran el rango y la cantidad de lotes usados, y bajo el mínimo no se muestra ningún número.
- **Con datos del simulador, el resultado no dice nada de la línea real.** El simulador decide la categoría de E4 solo con la calidad visual de E2 (`CATEGORIA_POR_CALIDAD` en `tools/simulador.py`).
  - Con suficientes mandarinas, el clasificador lo aprenderá casi sin error.
  - Con pocas, acierta menos: en la prueba local, con 28 mandarinas de entrenamiento acertó 71 %, frente a 43 % de la clase mayoritaria.
  - El simulador también comprime las marcas de tiempo, así que el ritmo que calcula no es realista.
- No se ha probado en la Raspberry Pi ni con las estaciones reales.

## 9. Pendiente para el equipo

- Revisar el cambio de ruteo de la ingesta (sección 3) con Gabriel: una mandarina de un lote en cierre ya no recibe `409` hasta que termina el análisis.
- Ajustar los umbrales de `app/config.py` cuando haya datos reales.
- Actualizar la guía de montaje si se decide entrenar algo fuera de la Pi.
