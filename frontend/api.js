/* Capa de datos del dashboard de la Estación 5.
 *
 * Todo acceso a datos pasa por aquí: si cambia un campo o una ruta, se corrige en este archivo.
 * El dashboard usa window.E5Api; no llama a fetch directamente.
 *
 * Modos (se elige con la URL):
 *   (sin parámetros)  API real. Si la página la sirve la propia API usa su dirección;
 *                     si se abre como archivo usa http://localhost:8000.
 *   ?api=http://IP:8000  API real en otra dirección (por ejemplo la Raspberry Pi).
 *   ?mock=1           Lee los ejemplos de frontend/mock/*.json (sirve para desarrollar sin backend).
 *                     Hay que abrir la página desde un servidor, no con doble clic.
 *   ?sim=1            El dashboard usa sus datos simulados internos y no llama a la API (plan B de la demo).
 *
 * Respuestas de la API v3 (una mandarina por lectura; ejemplos en frontend/mock/):
 *   getFrutas     -> { id_lote, total_frutas, frutas:[{ id_fruta, estado, ingreso, salida, calidad_visual, confianza_visual,
 *                      defectos_detectados, diametro_mm, tamano, categoria_final, probabilidad, alertas }] }
 *   getMetricas   -> { id_lote, desde, hasta, frutas_turno, frutas_ultima_hora, rechazadas, porcentaje_rechazo,
 *                      alertas_ultima_hora, por_categoria:{ <categoria>: n } }
 *   getAlertas    -> { alertas:[{ id, severidad, estacion, mensaje, id_fruta, creada_en, resuelta }] }
 *   getEstaciones -> { id_lote, ahora, estaciones:[{ estacion, estado, ultima_lectura, id_fruta, severidad_ultima,
 *                      (solo E6) estado_cinta, falla_mecanica_detectada, lectura_ldr, arduino:{ conexion, salud } }] }
 *   getFruta      -> { id_lote, id_fruta, estado, ingreso, salida, e1:{...}, e2:{...}, e3:{...}, e4:{...}, alertas }
 *   getDiagnosticoE6 -> { conexion, salud, ultimo_latido_en, latidos_perdidos, reinicios, hb:{...latido HB v1}, eventos:[...] }
 *   getHistorialE6   -> { ambiente, margen, resolucion_s, puntos:[{ t, ldr, haz, vcc_mv, estado, salud }] }
 *   getPredicciones  -> { estado, id_lote, frutas_pendientes, mensaje, id_lote_resultado,
 *                         resultado:{ lote_analizado, pronostico_proximo_lote, clasificador }, en_vivo }
 *                       (IA por lote: docs/plan/plan-ia-predictiva.md)
 *
 * Valores cerrados: estado de mandarina = ok | anomalia | rechazo | proceso; severidad = info | alerta | falla;
 * estado de estación = ok | sin_senal | falla; tamano = pequeno | mediano | grande.
 * Las fechas son ISO 8601 con zona (UTC), tal como las envían las estaciones.
 */
(function () {
  "use strict";

  var params = new URLSearchParams(location.search);
  var TIMEOUT_MS = 5000;

  var mode = params.get("sim") === "1" ? "sim" : params.get("mock") === "1" ? "mock" : "api";
  var base = (params.get("api") ||
    (location.protocol === "file:" ? "http://localhost:8000" : location.origin)).replace(/\/+$/, "");

  function getJSON(url) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, TIMEOUT_MS);
    return fetch(url, { signal: ctl.signal, headers: { Accept: "application/json" } })
      .then(function (res) {
        if (!res.ok) throw new Error("La API respondió " + res.status + " en " + url);
        return res.json();
      })
      .catch(function (err) {
        if (err.name === "AbortError") throw new Error("La API no respondió en " + TIMEOUT_MS / 1000 + " s (" + url + ")");
        throw err;
      })
      .finally(function () { clearTimeout(timer); });
  }

  function postJSON(url, body) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, TIMEOUT_MS);
    var options = {
      method: "POST",
      signal: ctl.signal,
      headers: { Accept: "application/json" }
    };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(url, options)
      .then(function (res) {
        return res.json().catch(function () { return null; }).then(function (data) {
          if (!res.ok) {
            throw new Error(data && data.detail ? data.detail : "La API respondió " + res.status + " en " + url);
          }
          if (data === null) throw new Error("La API no devolvió JSON en " + url);
          return data;
        });
      })
      .catch(function (err) {
        if (err.name === "AbortError") throw new Error("La API no respondió en " + TIMEOUT_MS / 1000 + " s (" + url + ")");
        throw err;
      })
      .finally(function () { clearTimeout(timer); });
  }

  /* En modo mock se lee frontend/mock/<archivo>.json; en modo api, la ruta real. */
  function request(mockFile, path, query) {
    if (mode === "sim") return Promise.reject(new Error("Modo ?sim=1: el dashboard usa datos simulados"));
    if (mode === "mock") return getJSON("mock/" + mockFile + ".json");
    var qs = new URLSearchParams();
    Object.keys(query || {}).forEach(function (k) {
      if (query[k] !== undefined && query[k] !== null) qs.set(k, query[k]);
    });
    var s = qs.toString();
    return getJSON(base + path + (s ? "?" + s : ""));
  }

  var enc = encodeURIComponent;

  window.E5Api = {
    mode: mode,
    sim: mode === "sim",
    base: base,

    /* Avisos en vivo (SSE): alCambiar() en cada dato nuevo, alEstado(true|false) al conectar o cortarse.
       El navegador se reconecta solo. */
    escucharCambios: function (alCambiar, alEstado) {
      if (mode !== "api" || !window.EventSource) return null;
      var fuente = new EventSource(base + "/api/v1/eventos");
      fuente.onopen = function () { alEstado(true); };
      fuente.onerror = function () { alEstado(false); };
      fuente.addEventListener("cambio", alCambiar);
      return fuente;
    },
    /* Lotes disponibles, ordenados desde el más reciente por la API. */
    getLotes: function () {
      return request("lotes", "/api/v1/lotes");
    },
    /* Últimas mandarinas de un lote, de la más reciente a la más antigua. */
    getFrutas: function (opts) {
      opts = opts || {};
      return request("frutas", "/api/v1/lotes/" + enc(opts.lote || "") + "/frutas", { limit: opts.limit || 20 });
    },
    /* Indicadores del turno. */
    getMetricas: function (lote) {
      return request("metricas", "/api/v1/metricas", { lote: lote });
    },
    /* Alertas; por defecto solo las activas. */
    getAlertas: function (opts) {
      opts = opts || {};
      return request("alertas", "/api/v1/alertas", { activas: opts.activas === false ? "false" : "true" });
    },
    /* Última lectura y señal de cada estación. */
    getEstaciones: function () {
      return request("estaciones", "/api/v1/estaciones/estado");
    },
    /* Recursos del equipo que hospeda E5. */
    getSistema: function () {
      return request("sistema", "/api/v1/sistema");
    },
    /* Latido del Arduino de E6 (heartbeat HB v1), conexión y eventos recientes. */
    getDiagnosticoE6: function () {
      return request("diagnostico-e6", "/api/v1/diagnostico/e6");
    },
    /* Serie del sensor LDR y la tensión de E6: a 1 s hasta 10 minutos, a 10 s hasta 24 h. */
    getHistorialE6: function (minutos) {
      return request("diagnostico-e6-historial", "/api/v1/diagnostico/e6/historial", { minutos: minutos || 10 });
    },
    /* Análisis de la IA del último lote finalizado: pronóstico del próximo lote y clasificador. */
    getPredicciones: function () {
      return request("predicciones", "/api/v1/predicciones");
    },
    /* Trazabilidad completa de una mandarina. */
    getFruta: function (idFruta) {
      return request("fruta", "/api/v1/frutas/" + enc(idFruta));
    },
    getImagenesE1: function () {
      if (mode !== "api") return Promise.reject(new Error("Las imágenes requieren conexión con la API real"));
      return getJSON(base + "/api/v1/imagenes-e1?limit=50");
    },
    getComunicaciones: function () {
      if (mode !== "api") return Promise.reject(new Error("Los logs requieren conexión con la API real"));
      return getJSON(base + "/api/v1/sistema/comunicaciones?limit=5");
    },
    /* Finaliza el lote y pide su análisis; la IA parte cuando salen sus últimas mandarinas. */
    finalizarLote: function (idLote) {
      if (mode !== "api") return Promise.reject(new Error("La administración de lotes requiere la API real"));
      return postJSON(base + "/api/v1/lotes/" + enc(idLote) + "/finalizar");
    },
    iniciarNuevoLote: function () {
      if (mode !== "api") return Promise.reject(new Error("La administración de lotes requiere la API real"));
      return postJSON(base + "/api/v1/lotes");
    },
    reiniciarProduccion: function () {
      if (mode !== "api") return Promise.reject(new Error("El reinicio requiere la API real"));
      return postJSON(base + "/api/v1/sistema/reiniciar", { confirmacion: "BORRAR" });
    }
  };
})();
