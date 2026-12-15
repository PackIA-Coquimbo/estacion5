/* Pantalla de supervisión de la Estación 5: dibuja las tarjetas de estación, la cinta, el historial,
 * las alertas y los indicadores a partir del estado S.
 *
 * La cinta lleva una mandarina a la vez (contratos v3): cada tarjeta muestra la lectura de la última
 * mandarina que pasó por esa estación y el historial tiene una fila por mandarina.
 *
 * La API de E5 es la fuente por defecto. sim.js queda como modo de demostración explícito (?sim=1).
 */
(()=>{
"use strict";
const $=id=>document.getElementById(id);
const NAMES={E1:"Recepción",E2:"Calidad visual",E3:"Tamaño",E4:"Decisión",E5:"Registro",E6:"Cinta"};
const LONG={E1:"recepción y captura",E2:"calidad visual",E3:"clasificación por tamaño",E4:"decisión comercial"};
const CAT={exportacion:["Exportación","--c-exp"],mercado_nacional:["Mercado nacional","--c-nac"],proceso:["Proceso","--c-pro"],rechazo:["Rechazo","--c-rec"],revision_manual:["Revisión manual","--c-rev"]};
const TXT={aceptada:"Aceptada",repetir:"Repetir captura",revision:"En revisión",alta:"Alta",media:"Media",baja:"Baja",defectos_visibles:"Defectos visibles",grande:"Grande",mediano:"Mediano",pequeno:"Pequeño",normal:"Normal",detenida:"Detenida",falla_mecanica:"Falla mecánica"};
const t=k=>TXT[k]||k;
const DEF={mancha_leve:"mancha leve",color_irregular:"color irregular",golpe:"golpe",podredumbre:"podredumbre",piel_danada:"piel dañada"};
const defs=l=>l.map(x=>DEF[x]||x.replace(/_/g," ")).join(", ");
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const dec=(v,n=1)=>v.toFixed(n).replace(".",",");
const hhmmss=d=>new Date(d).toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false});
const hhmm=d=>new Date(d).toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",hour12:false});
const ago=ms=>{const s=Math.max(0,Math.round(ms/1000));return s<60?`hace ${s} s`:s<3600?`hace ${Math.floor(s/60)} min`:s<86400?`hace ${Math.floor(s/3600)} h`:`hace ${Math.floor(s/86400)} días`};
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const num=n=>n.toLocaleString("es-CL");

const S={running:true,seq:0,hist:[],alerts:[],last:{},e3cut:false,lowconf:false,e6:"normal",msgs:0,shiftStart:Date.now()-58*60e3,freshId:null,conf:[],pi:{temp:51,cpu:17,ram:1.9},
  m:null,ph:null,phT:0,lastReg:null,live:false,liveMetrics:null,liveSystem:null,liveStations:{},liveBelt:null,
  activeLot:null,activeLotTotal:0,apiOnline:false,apiError:""};

function iniciarDashboardApi(){
  const INTERVALO_MS=5000;
  const params=new URLSearchParams(location.search);
  const modoMock=window.E5Api.mode==="mock";
  const loteFijado=params.get("lote");
  let idLote=loteFijado,actualizando=false,cache={};
  const estado= $("apiStatus"), panelSim=$("simulationPanel");
  const estaciones=["E1","E2","E3","E4"];
  const fmtFecha=(value,format)=>value?format(new Date(value)):"—";
  const unidadFruta=cantidad=>cantidad===1?"mandarina":"mandarinas";
  const timestamp=value=>fmtFecha(value,hhmmss);
  const categoria=value=>CAT[value]?`<span class="chip" style="--c:var(${CAT[value][1]})">${CAT[value][0]}</span>`:`<span style="color:var(--faint)">—</span>`;
  const status=(message,state)=>{
    estado.textContent=message;
    estado.dataset.state=state||"ok";
  };
  const detallePara=(idFruta)=>{
    if(!idFruta)return Promise.resolve(null);
    if(cache[idFruta])return Promise.resolve(cache[idFruta]);
    return window.E5Api.getFruta(idFruta).then(detalle=>{
      cache[idFruta]=detalle;
      const ids=Object.keys(cache);
      if(ids.length>24)delete cache[ids[0]];
      return detalle;
    });
  };
  const htmlSeguro=value=>esc(value==null?"":value);
  const estadoPill=(valor,estacion)=>{
    if(valor==="falla")return["falla","Falla"];
    if(valor==="sin_senal")return["sinsenal","Sin señal"];
    if(valor==="detenida")return["detenida","Detenida"];
    if(valor==="ok")return["espera",estacion==="E6"?"En línea":"Conectada"];
    return["espera","Sin datos"];
  };
  const actualizarTarjetas=(lista,detalles,metricas,frutas)=>{
    const porEstacion={};
    lista.forEach(item=>{porEstacion[item.estacion]=item});
    estaciones.forEach(estacion=>{
      const entrada=porEstacion[estacion]||{};
      const fruta=entrada.id_fruta&&detalles[entrada.id_fruta];
      const lectura=fruta&&fruta[estacion.toLowerCase()];
      let clase,pill,body="";
      [clase,pill]=estadoPill(entrada.estado,estacion);
      if(entrada.severidad_ultima==="falla"){
        clase="falla";
        if(!lectura)pill="Falla";
      }else if(entrada.severidad_ultima==="alerta"){
        if(clase==="espera")clase="alerta";
        if(!lectura)pill="Alerta";
      }
      if(lectura){
        const d=lectura;
        if(estacion==="E1")body=`<div class="kv"><span>Imagen</span><b class="${d.validez_imagen?"":"x"}">${d.validez_imagen?"Válida":"No válida"}</b><span>Captura</span><b>${htmlSeguro(t(d.estado_captura))}</b><span>Posición</span><b>${d.posicion_correcta?"Correcta":"Incorrecta"}</b></div>`;
        if(estacion==="E2")body=`<div class="kv"><span>Calidad</span><b>${htmlSeguro(t(d.calidad_visual))}</b><span>Confianza</span><b>${dec(d.confianza_visual,2)}</b><span>Defectos</span><b>${d.defectos_detectados&&d.defectos_detectados.length?htmlSeguro(defs(d.defectos_detectados)):"Ninguno"}</b></div>`;
        if(estacion==="E3")body=`<div class="kv"><span>Diámetro</span><b>${d.diametro_mm} mm</b><span>Tamaño</span><b>${htmlSeguro(t(d.tamano))}</b></div>`;
        if(estacion==="E4")body=`<div class="kv"><span>Categoría</span><b>${categoria(d.categoria_final)}</b><span>Probabilidad</span><b>${dec(d.probabilidad,2)}</b><span>Revisión manual</span><b>${d.requiere_revision_manual?"Sí":"No"}</b></div>`;
        pill=`Resultado de ${htmlSeguro(entrada.id_fruta)}`;
      }else if(entrada.id_fruta){
        body=`<div class="kv"><span>Mandarina</span><b>${htmlSeguro(entrada.id_fruta)}</b><span>Lectura</span><b>Sin detalle disponible</b></div>`;
      }else{
        body=`<div class="kv"><span>Lectura</span><b class="w">Sin datos</b></div>`;
      }
      const tarjeta=$("c-"+estacion);
      tarjeta.dataset.s=clase;
      tarjeta.querySelector(".pill").textContent=pill;
      tarjeta.querySelector(".bd").innerHTML=body;
      const fecha=lectura&&lectura.timestamp||entrada.ultima_lectura;
      tarjeta.querySelector(".a").textContent=entrada.id_fruta
        ?`Última: ${entrada.id_fruta}, ${timestamp(fecha)}`
        :"Sin datos";
      tarjeta.querySelector(".ft .light").className="light "+(entrada.estado==="falla"||entrada.estado==="sin_senal"||entrada.severidad_ultima==="falla"?"falla":entrada.severidad_ultima==="alerta"?"alerta":entrada.estado==="ok"?"ok":"");
    });

    const cinta=porEstacion.E6||{};
    const estadoCinta=cinta.estado_cinta||"sin_datos";
    const averia=cinta.estado==="falla"||estadoCinta==="falla_mecanica"||cinta.falla_mecanica_detectada===true;
    const detenida=averia||estadoCinta==="detenida";
    const sinSenal=!detenida&&(cinta.estado==="sin_senal"||estadoCinta==="sin_datos");
    const tarjeta6=$("c-E6");
    const nombreCinta=estadoCinta==="sin_datos"?"Sin datos":t(estadoCinta);
    const textoFalla=cinta.falla_mecanica_detectada==null?"Sin datos":cinta.falla_mecanica_detectada?"Sí":"No";
    tarjeta6.dataset.s=averia?"falla":detenida?"detenida":sinSenal?"sinsenal":"ok";
    tarjeta6.querySelector(".pill").textContent=sinSenal?"Sin señal":nombreCinta;
    tarjeta6.querySelector(".bd").innerHTML=`<div class="kv"><span>Estado</span><b class="${detenida?"x":""}">${htmlSeguro(nombreCinta)}</b><span>Mandarina en cinta</span><b>${htmlSeguro(cinta.id_fruta||"—")}</b><span>Falla mecánica</span><b>${textoFalla}</b></div>`;
    tarjeta6.querySelector(".a").textContent=cinta.ultima_lectura?`Última señal: ${timestamp(cinta.ultima_lectura)}`:"Sin señal";
    tarjeta6.querySelector(".ft .light").className="light "+(averia||sinSenal?"falla":detenida?"alerta":"ok");
    const belt=$("beltState");
    belt.classList.toggle("stop",detenida);
    belt.classList.toggle("unknown",sinSenal);
    belt.querySelector("span").textContent=detenida?"Cinta detenida":sinSenal?"Sin señal de E6":"Cinta en marcha";
    $("stopbar").hidden=!detenida;
    $("resumeBtn").hidden=true;
    $("stopmsg").textContent=averia?"E6 informa una falla mecánica.":"E6 informa que la cinta está detenida.";
    $("beacon").classList.toggle("on",averia);
    $("beacon").querySelector("span").textContent=averia?"Falla mecánica informada por E6":sinSenal?"Sin señal de E6":"Estado de cinta informado por E6";
    $("c-E5").dataset.s="ok";
    $("c-E5").querySelector(".pill").textContent="API conectada";
    $("c-E5").querySelector(".bd").innerHTML=`<div class="kv"><span>Mandarinas del turno</span><b>${num(metricas.frutas_turno||0)}</b><span>Mandarinas en el lote</span><b>${num(frutas.total_frutas||0)}</b><span>Base de datos</span><b>En línea</b></div>`;
    $("c-E5").querySelector(".a").textContent=`Lote ${htmlSeguro(idLote)}`;
    $("c-E5").querySelector(".ft .light").className="light ok";
  };
  const actualizarHistorial=(frutas,idActual)=>{
    const filas=frutas.frutas||[];
    $("hist").innerHTML=filas.slice(0,12).map(fruta=>{
      const salida=fruta.salida?timestamp(fruta.salida):"En proceso";
      const estadoFruta=fruta.estado||"proceso";
      const estadoTexto={ok:"Aprobada",anomalia:"Con anomalía",rechazo:"Rechazada",proceso:"En proceso"}[estadoFruta]||"En proceso";
      const luz={ok:"ok",anomalia:"alerta",rechazo:"falla",proceso:""}[estadoFruta]||"";
      return `<tr class="${fruta.id_fruta===idActual?"fresh":""}"><td class="id">${htmlSeguro(fruta.id_fruta)}</td><td>${salida}</td><td class="r">${fruta.diametro_mm==null?"—":htmlSeguro(fruta.diametro_mm)+" mm"}</td><td>${categoria(fruta.categoria_final)}</td><td><span class="est"><span class="light ${luz}"></span>${estadoTexto}</span></td></tr>`;
    }).join("");
    const total=frutas.total_frutas||0;
    $("histCount").textContent=`${num(total)} ${unidadFruta(total)} en el lote`;
  };
  const actualizarAlertas=alertas=>{
    const lista=alertas.alertas||[];
    $("alerts").innerHTML=lista.slice(0,8).map(alerta=>{
      const severidad=alerta.severidad==="falla"?"falla":alerta.severidad==="info"?"info":"alerta";
      const mensaje=alerta.mensaje||"Alerta";
      const estacion=alerta.estacion||"E5";
      return `<li class="${severidad}"><span class="when">${fmtFecha(alerta.creada_en,hhmm)}</span><span class="msg">${htmlSeguro(mensaje.charAt(0).toUpperCase()+mensaje.slice(1))}</span><span class="who">${htmlSeguro(estacion)} (${htmlSeguro((NAMES[estacion]||estacion).toLowerCase())})${alerta.id_fruta?", "+htmlSeguro(alerta.id_fruta):""}</span></li>`;
    }).join("");
    $("alCount").textContent=lista.filter(alerta=>alerta.severidad!=="info"&&Date.now()-new Date(alerta.creada_en).getTime()<=3600000).length+" en la última hora";
    return lista;
  };
  const actualizarMetricas=(metricas,alertas)=>{
    const cantidad=metricas.frutas_ultima_hora||0;
    const categorias=metricas.por_categoria||{};
    const categoriasTotal=Object.keys(categorias).reduce((s,k)=>s+(categorias[k]||0),0);
    $("kFph").innerHTML=`${num(cantidad)}<small>${unidadFruta(cantidad)}</small>`;
    $("kFphS").textContent=cantidad>1?`Una cada ${Math.round(3600/cantidad)} s en promedio`:"En los últimos 60 min";
    const horas=metricas.frutas_por_hora||[];
    const maximo=Math.max(1,...horas.map(x=>x.cantidad||0));
    const puntos=horas.slice(-12).map((x,i)=>[i*240/Math.max(1,Math.min(11,horas.length-1)),48-(x.cantidad||0)/maximo*42]);
    if(puntos.length){
      const linea=puntos.map((p,i)=>(i?"L":"M")+p[0].toFixed(1)+","+p[1].toFixed(1)).join("");
      $("spark").innerHTML=`<line x1="0" x2="240" y1="48" y2="48" stroke="var(--rule)" stroke-width="1"/><path d="${linea}L240,52L0,52Z" fill="var(--ok)" fill-opacity=".14"/><path d="${linea}" fill="none" stroke="var(--ok)" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    }else $("spark").replaceChildren();
    $("kRej").innerHTML=`${dec(metricas.porcentaje_rechazo||0)}<small>%</small>`;
    $("kRejS").textContent=textoRechazo(metricas,categoriasTotal);
    $("mix").innerHTML=Object.keys(CAT).map(key=>categorias[key]?`<i style="--c:var(${CAT[key][1]});flex:${categorias[key]}" title="${CAT[key][0]}: ${categorias[key]}"></i>`:"").join("");
    $("legend").innerHTML=Object.keys(CAT).map(key=>`<span class="chip" style="--c:var(${CAT[key][1]})">${CAT[key][0]}<b>${categoriasTotal?Math.round((categorias[key]||0)/categoriasTotal*100):0}%</b></span>`).join("");
    const conteo={E1:0,E2:0,E3:0,E4:0,E6:0};
    alertas.forEach(alerta=>{if(conteo[alerta.estacion]!==undefined&&alerta.severidad!=="info")conteo[alerta.estacion]++});
    const maxAlertas=Math.max(1,...Object.values(conteo));
    $("bars").innerHTML=Object.keys(conteo).map(key=>`<span>${key} ${NAMES[key].toLowerCase()}</span><span class="bar"><i style="width:${conteo[key]/maxAlertas*100}%"></i></span><b>${conteo[key]}</b>`).join("");
    $("kAno").textContent=`${num(alertas.filter(a=>a.severidad!=="info").length)} alertas activas`;
    $("seq").innerHTML="";
    $("seqS").textContent="El API no entrega duración por estación.";
  };
  const actualizarSistema=sistema=>{
    if(!sistema){
      $("health").innerHTML="<div><span>Equipo</span><b>Datos no disponibles en modo mock</b></div>";
      $("uptime").textContent="";
      return;
    }
    const gb=value=>value==null?"—":dec(value/1073741824,1);
    const temp=sistema.temperatura_c==null?"No disponible":dec(sistema.temperatura_c,0)+" °C";
    $("health").innerHTML=[
      ["Servidor :8000","En línea"],["Temperatura",temp],["CPU",`${dec(sistema.cpu_porcentaje||0,0)} %`],
      ["Memoria",`${gb(sistema.ram_usada_bytes)}/${gb(sistema.ram_total_bytes)} GB`],
      ["Disco",`${dec(sistema.almacenamiento_porcentaje||0,0)} %`],
      ["Almacenamiento",sistema.almacenamiento_alerta?"Revisar espacio":"Normal"]
    ].map(([label,value])=>`<div><span>${label}</span><b>${htmlSeguro(value)}</b></div>`).join("");
    $("uptime").textContent="Métricas reales del equipo";
  };
  const actualizarMandarinaActual=(frutas,lista,detalles)=>{
    const frutaCinta=lista.find(item=>item.estacion==="E6");
    const idActual=frutaCinta&&frutaCinta.id_fruta||(frutas.frutas||[]).find(item=>!item.salida)?.id_fruta||(frutas.frutas||[])[0]?.id_fruta;
    const fruta=detalles[idActual]||(frutas.frutas||[]).find(item=>item.id_fruta===idActual);
    $("gid").textContent=idActual||"Sin mandarina";
    if(!fruta){
      $("gwhere").textContent="Sin datos de mandarinas";
      $("gfacts").textContent="";
      return idActual;
    }
    const cinta=frutaCinta&&frutaCinta.estado_cinta;
    const siguientes=estaciones.find(estacion=>{
      const dato=fruta[estacion.toLowerCase()];
      return !dato;
    });
    $("gwhere").textContent=cinta==="detenida"||cinta==="falla_mecanica"
      ?"Detenida en la cinta"
      :siguientes?`En recorrido: próxima lectura ${siguientes}`:fruta.salida?"Recorrido completado":"En tránsito por la línea";
    const e3=fruta.e3;
    $("gfacts").innerHTML=`<span>Ingreso <b>${timestamp(fruta.ingreso)}</b></span>${fruta.salida?`<span>Salida <b>${timestamp(fruta.salida)}</b></span>`:"<span>En proceso</span>"}${e3&&e3.diametro_mm!=null?`<span><b>${e3.diametro_mm} mm</b> · ${htmlSeguro(t(e3.tamano))}</span>`:""}<span class="verdict">${htmlSeguro(fruta.estado||"proceso")}</span>`;
    return idActual;
  };
  const actualizarVistaVacia=()=>{
    $("hist").innerHTML="";
    $("histCount").textContent="Sin mandarinas registradas";
    $("alerts").innerHTML="";
    $("alCount").textContent="0 en la última hora";
    $("kFph").innerHTML="0<small>mandarinas</small>";
    $("kFphS").textContent="Sin datos";
    $("kRej").innerHTML="0<small>%</small>";
    $("kRejS").textContent="Sin datos";
    $("kAno").textContent="Sin datos";
    $("mix").innerHTML="";
    $("legend").innerHTML="";
    $("bars").innerHTML="";
    $("seq").innerHTML="";
    $("seqS").textContent="Sin datos";
    $("gid").textContent="Sin mandarina";
    $("gwhere").textContent="Sin lote activo";
    $("gfacts").textContent="";
    $("lote").textContent="Sin lotes";
  };
  const cargarLote=()=>{
    if(modoMock){
      if(idLote)return Promise.resolve(idLote);
      return window.E5Api.getFrutas({limit:20}).then(frutas=>idLote=frutas.id_lote||null);
    }
    if(loteFijado)return Promise.resolve(loteFijado);
    return window.E5Api.getLotes().then(lotes=>idLote=lotes.length?lotes[0].id_lote:null);
  };
  const actualizar=()=>{
    if(actualizando)return;
    actualizando=true;
    cache={};
    const sistemaPromise=modoMock?Promise.resolve({value:null}):window.E5Api.getSistema()
      .then(value=>({value:value}),error=>({error:error}));
    cargarLote().then(lote=>{
      if(!lote){
        actualizarVistaVacia();
        return sistemaPromise.then(resultado=>{
          if(resultado.error){
            actualizarSistema(null);
            status(`API conectada sin lotes; métricas del equipo no disponibles: ${resultado.error.message}`,"error");
          }else{
            actualizarSistema(resultado.value);
            status("API conectada · sin lotes registrados","ok");
          }
          return null;
        });
      }
      return Promise.all([
        window.E5Api.getFrutas({lote:lote,limit:20}),
        window.E5Api.getMetricas(lote),
        window.E5Api.getAlertas({activas:true}),
        window.E5Api.getEstaciones()
      ]).then(respuestas=>({lote:lote,frutas:respuestas[0],metricas:respuestas[1],alertas:respuestas[2],estado:respuestas[3]}));
    }).then(datos=>{
      if(!datos)return null;
      const lista=datos.estado.estaciones||[];
      const ids=Array.from(new Set(lista.map(item=>item.id_fruta).filter(Boolean)));
      const actual=lista.find(item=>item.estacion==="E6");
      if(actual&&actual.id_fruta&&!ids.includes(actual.id_fruta))ids.push(actual.id_fruta);
      return Promise.all(ids.map(detallePara)).then(detalles=>{
        const mapa={};
        ids.forEach((id,index)=>mapa[id]=detalles[index]);
        const alertas=actualizarAlertas(datos.alertas);
        actualizarTarjetas(lista,mapa,datos.metricas,datos.frutas);
        actualizarHistorial(datos.frutas,actual&&actual.id_fruta);
        actualizarMetricas(datos.metricas,alertas);
        actualizarMandarinaActual(datos.frutas,lista,mapa);
        $("lote").textContent=datos.lote;
        $("turno").textContent=fmtFecha(datos.metricas.desde,hhmm);
        status(`Datos actualizados ${hhmmss(new Date())} · ${modoMock?"ejemplos":"API real"}`,modoMock?"mock":"ok");
        return sistemaPromise.then(resultado=>{
          if(resultado.error){
            actualizarSistema(null);
            status(`Datos de proceso OK; métricas del equipo no disponibles: ${resultado.error.message}`,"error");
          }else actualizarSistema(resultado.value);
        });
      });
    }).catch(error=>{
      if(!idLote)$("lote").textContent="Sin conexión";
      status(`No se pudo actualizar el dashboard: ${error.message}`,"error");
    }).finally(()=>{
      actualizando=false;
      setTimeout(actualizar,INTERVALO_MS);
    });
  };

  if(panelSim)panelSim.hidden=true;
  $("more").querySelector(":scope > h2").textContent="Estado del equipo";
  $("resumeBtn").hidden=true;
  $("lote").textContent="Cargando…";
  $("gid").textContent="Cargando…";
  $("apiStatus").textContent=modoMock?"Cargando datos de ejemplo…":"Conectando con la API…";
  $("apiStatus").dataset.state=modoMock?"mock":"";
  setInterval(()=>{$("clock").textContent=hhmmss(new Date())},1000);
  actualizar();
}

if(window.E5Api&&!window.E5Api.sim&&document.getElementById("apiStatus")){
  iniciarDashboardApi();
  return;
}

const sim=E5Sim.crear(S,{clamp,dec,defs,t});
const liveMode=E5Api.mode!=="sim";
S.live=liveMode;
if(liveMode)document.body.classList.add("live-mode");
else sim.seed();

/* ---------- recorrido de la mandarina por la cinta ----------
   Optimizado para la Raspberry Pi:
   - La animación (requestAnimationFrame) corre solo mientras la mandarina se mueve. Cuando está detenida
     en una estación, saliendo a registro o con la cinta parada, basta un temporizador hasta el fin de la fase.
   - Las posiciones de las estaciones se miden una vez (al cargar, al cambiar el tamaño o la orientación),
     no en cada cuadro.
   - El color de la mandarina se actualiza solo cuando llega un resultado, no en cada cuadro.
   - La textura de la cinta se desplaza con transform, que la GPU mueve sin repintar.
   La mandarina entra desde fuera de la cinta por la izquierda y, tras E4, se desvanece al llegar al final:
   la fila de la cinta recorta lo que queda fuera, así nunca invade otros paneles. */
const beltrow=$("beltrow"),tex=$("tex");
let fgEl=null,fgW=0,beltShift=0,pos=null,opacidad=1;
let raf=0,timer=0,t0=0,base=0;   // t0 y base: momento y avance (s) con que empezó a correr la fase actual

function medir(){
  const br=beltrow.getBoundingClientRect();
  pos={ancho:br.width};
  for(let k=0;k<4;k++){const c=$("c-E"+(k+1)).getBoundingClientRect();pos[k]=c.left+c.width/2-br.left}
  fgW=fgEl?fgEl.offsetWidth:0}
/* Centro de la mandarina en cada punto del recorrido. Entrada y salida quedan justo fuera de la cinta. */
const lugar=to=>to==="start"?-fgW/2-8:to==="exit"?pos.ancho+fgW/2+8:pos[to];
const ease=x=>x<.5?2*x*x:1-Math.pow(-2*x+2,2)/2;
function dibujar(){
  const m=S.m,p=S.ph;if(!m||!p||!fgEl||!pos)return;
  let x,op=1;
  if(p.t==="move"){
    const a=lugar(m.from),b=lugar(p.to),avance=clamp(S.phT/p.d,0,1);x=a+(b-a)*ease(avance);
    if(p.to==="exit"){
      // Se desvanece desde que deja E4 hasta que su borde derecho toca el final de la cinta
      const borde=pos.ancho-fgW/2;op=borde>a?1-clamp((x-a)/(borde-a),0,1):1-avance}}
  else if(p.t==="gap")x=lugar("start");
  else if(p.t==="reg"){x=lugar("exit");op=0}
  else x=lugar(m.from);
  fgEl.style.transform=`translateX(${(x-fgW/2).toFixed(1)}px)`;
  if(op!==opacidad){opacidad=op;fgEl.style.opacity=op.toFixed(3)}}
function colorFruta(){
  if(!fgEl)return;const a=S.m.an;
  fgEl.querySelector(".fs i").className=a.some(z=>z[0]==="falla")?"bad":a.length?"warn":""}
function marks(){
  medir();beltrow.querySelectorAll(".mark").forEach(m=>m.remove());
  for(let k=0;k<4;k++){const m=document.createElement("div");m.className="mark";m.textContent="E"+(k+1);m.style.left=pos[k]+"px";beltrow.appendChild(m)}
  if(liveMode)cintaViva.recolocar();else dibujar()}

/* ---------- cinta con datos reales ----------
   Cada lectura nueva lleva la mandarina a la estación que la informó. Lo real es el momento de la lectura;
   el traslado entre estaciones es una estimación visual, porque E6 no informa la posición. */
/* ID para rótulos grandes: si es largo (Lote_20261215_082122-N007) se muestra solo el final (N007). */
const idCorto=id=>id.length>12&&id.includes("-")?id.slice(id.lastIndexOf("-")+1)||id:id;
const cintaViva=(()=>{
  const ESPERA_E4=1600,SIN_LECTURAS=60e3,RECIENTE=30e3;
  const frutas=new Map(),vistas=[null,null,null,null];
  let lote,medida,primera=true,orden=0,moviendo=0;
  const textura=()=>{
    const e6=S.liveStations.E6;
    beltrow.classList.toggle("andando",Boolean(e6&&e6.estado!=="sin_senal"?S.running:moviendo))};
  const sitio=f=>{
    if(f.k==="start"||f.k==="exit")return lugar(f.k);
    // Si otra mandarina llega a la misma estación, la anterior se corre hacia la siguiente
    return f.corrida&&f.k<3?(pos[f.k]+pos[f.k+1])/2:pos[f.k]};
  const ubicar=(f,animar)=>{
    if(!pos||!pos.ancho)return;
    fgW=f.el.offsetWidth;
    f.el.classList.toggle("sin-animar",!animar);
    f.el.style.transform=`translateX(${(sitio(f)-fgW/2).toFixed(1)}px)`;
    if(!animar)void f.el.offsetWidth;
    else{moviendo++;textura();setTimeout(()=>{moviendo--;textura()},1000)}};
  const quitar=f=>{clearTimeout(f.timer);f.el.remove();if(frutas.get(f.id)===f)frutas.delete(f.id)};
  const salir=(f,avanza)=>{
    if(f.saliendo)return;
    f.saliendo=true;clearTimeout(f.timer);f.el.style.opacity="0";
    if(avanza){f.k="exit";ubicar(f,true)}
    f.timer=setTimeout(()=>quitar(f),1100)};
  const crear=(id,k)=>{
    const el=document.createElement("div");el.className="fg viva sin-animar";
    el.innerHTML=`<span class="id">${esc(idCorto(id))}</span><span class="fs"><i></i></span>`;
    beltrow.appendChild(el);
    const f={id,el,k:k?k-1:"start",orden:orden++};
    frutas.set(id,f);ubicar(f,false);return f};
  const llegar=(m,k,animar)=>{
    let f=frutas.get(m.id);
    if(f&&f.saliendo){if(k)return;quitar(f);f=null}
    if(f&&typeof f.k==="number"&&k<=f.k)return;
    if(!f)f=crear(m.id,k);
    f.k=k;f.corrida=false;
    f.el.classList.toggle("descartada",k===1&&descartes.vigente(m));
    frutas.forEach(o=>{
      if(o===f||o.saliendo)return;
      if(o.k===k&&!o.corrida){o.corrida=true;if(k<3)ubicar(o,animar);else salir(o,true)}
      // Quedó atrás de una que entró después: se perdió una lectura
      else if(o.orden<f.orden&&o.k<k)salir(o,false)});
    ubicar(f,animar);
    clearTimeout(f.timer);
    f.timer=k===3?setTimeout(()=>salir(f,true),ESPERA_E4):setTimeout(()=>salir(f,false),SIN_LECTURAS)};
  return {
    /* Compara las últimas lecturas con las ya vistas; llamar después de cada consulta a la API. */
    actualizar(ahora){
      if(lote!==S.activeLot){lote=S.activeLot;[...frutas.values()].forEach(quitar)}
      // De E4 a E1: primero avanza la que va adelante y deja libre su estación
      for(let k=3;k>=0;k--){
        const L=S.last["E"+(k+1)];
        if(!L){vistas[k]=null;continue}
        if(!L.m)continue;
        const clave=L.m.id+"|"+L.t;
        if(vistas[k]!==clave){
          vistas[k]=clave;
          // Lectura atrasada de E2 o E3 de una mandarina que ya pasó por E4: no vuelve a la cinta
          const atrasada=(k===1||k===2)&&L.m.d.E4&&!frutas.has(L.m.id);
          if(!atrasada&&(!primera||ahora-L.t<RECIENTE))llegar(L.m,k,!primera)}
        const f=frutas.get(L.m.id);
        if(f)f.el.querySelector(".fs i").className=L.m.an.some(a=>a[0]==="falla")?"bad":L.m.an.some(a=>a[0]!=="info")?"warn":""}
      primera=false;textura()},
    // Solo si cambió la geometría: un refresco de las tarjetas no debe cortar un traslado en curso
    recolocar(){
      const nueva=[pos.ancho,pos[0],pos[1],pos[2],pos[3]].map(Math.round).join();
      if(nueva!==medida){medida=nueva;frutas.forEach(f=>ubicar(f,false))}},
    estacion(id){const f=frutas.get(id);return f&&!f.saliendo&&typeof f.k==="number"?"E"+(f.k+1):null},
    // La descartada por E2 se desvanece sin avanzar; si ya pasó a E3, el descarte no se cumplió
    ocultar(id){const f=frutas.get(id);if(f&&f.k===1)salir(f,false)}
  }})();

/* ---------- mandarinas descartadas por E2 en Línea y estaciones ----------
   La tarjeta de E2, la cinta y la mandarina en curso la muestran marcada unos segundos y luego la
   desvanecen. Solo se retira de esta vista: sigue en Trazabilidad y en el % de rechazo. */
const DESCARTE_VISIBLE_MS=8000,DESCARTE_FADE_MS=600;
const descartes=(()=>{
  const inicio=new Map();
  // Con lectura de E3 o E4 el descarte no se cumplió (E5 avisa): se muestra como cualquier otra
  const vigente=m=>Boolean(m&&m.descE2&&!m.d.E3&&!m.d.E4);
  return{
    vigente,
    /* Registra una descartada; `tLectura` es la hora del servidor de su lectura de E2. */
    ver(m,tLectura){
      if(!vigente(m)||inicio.has(m.id))return;
      const desde=(tLectura||Date.now())+(S.relojOffset||0);
      inicio.set(m.id,desde);
      if(inicio.size>500)inicio.delete(inicio.keys().next().value);
      const resta=desde+DESCARTE_VISIBLE_MS-Date.now();
      if(resta>DESCARTE_FADE_MS)setTimeout(renderLiveCards,resta-DESCARTE_FADE_MS);
      setTimeout(()=>{cintaViva.ocultar(m.id);elegirEnCurso();renderLiveCards();render.gnow()},Math.max(0,resta));
    },
    /* normal | visible | saliendo | oculta */
    fase(m){
      if(!vigente(m)||!inicio.has(m.id))return "normal";
      const t=Date.now()-inicio.get(m.id);
      return t>=DESCARTE_VISIBLE_MS?"oculta":t>=DESCARTE_VISIBLE_MS-DESCARTE_FADE_MS?"saliendo":"visible";
    }
  }})();
/* Mandarina del recuadro «en curso»: la que informa E6, si no la última leída que siga en la cinta. */
function elegirEnCurso(){
  const porId=S.traceById||{};
  const e6Fruit=S.liveBelt&&S.liveBelt.id_fruta&&porId[S.liveBelt.id_fruta];
  const enCinta=["E1","E2","E3","E4"].map(st=>S.last[st])
    .filter(L=>L&&L.m&&cintaViva.estacion(L.m.id)&&descartes.fase(L.m)!=="oculta").sort((a,b)=>b.t-a.t)[0];
  S.m=e6Fruit||enCinta&&enCinta.m||S.hist.find(fruta=>fruta.estado==="proceso")||null;
}

function cancelar(){cancelAnimationFrame(raf);clearTimeout(timer);raf=timer=0}
/* Hace correr la fase actual desde S.phT: animada si es un traslado, con un temporizador si no. */
function programar(){
  cancelar();dibujar();
  if(!S.running||!S.ph)return;
  t0=performance.now();base=S.phT;
  if(S.ph.t==="move")raf=requestAnimationFrame(frame);
  else timer=setTimeout(endPhase,Math.max(0,(S.ph.d-S.phT)*1000))}
/* Congela la fase en el punto en que va (falla de cinta). */
function detener(){
  if(raf||timer)S.phT=Math.min(S.ph.d,base+(performance.now()-t0)/1000);
  cancelar();dibujar()}
function frame(now){
  raf=0;const prev=S.phT;
  S.phT=base+Math.max(0,now-t0)/1000;
  if(S.phT>=S.ph.d){endPhase();return}
  beltShift=(beltShift+(S.phT-prev)*90)%28;tex.style.transform=`translateX(${beltShift.toFixed(1)}px)`;
  dibujar();
  raf=requestAnimationFrame(frame)}

function startFruit(){
  const m=sim.newFruit(Date.now());S.m=m;m.P=sim.plan(m);m.pi=0;S.phT=0;m.from="start";
  if(fgEl)fgEl.remove();
  fgEl=document.createElement("div");fgEl.className="fg";fgEl.innerHTML=`<span class="id">${m.id}</span><span class="fs"><i></i></span>`;
  beltrow.appendChild(fgEl);fgW=fgEl.offsetWidth;opacidad=1;colorFruta();enterPhase();render.all()}
function enterPhase(){
  const m=S.m,p=m.P[m.pi];S.ph=p;S.phT=0;
  if(p.t==="move"){S.moving=true;sim.e6send("normal",false)}else S.moving=false;
  programar()}
function endPhase(){
  cancelar();
  const m=S.m,p=m.P[m.pi],now=Date.now();
  if(p.t==="move")m.from=p.to;
  if(p.t==="proc"){sim.emit(m,p.k,now,true);m.done=p.k+1;colorFruta()}
  if(p.t==="reg"){sim.finish(m,now);S.freshId=m.id;S.lastReg={m,t:now};S.msgs++}
  m.pi++;
  if(m.pi>=m.P.length){startFruit();return}
  enterPhase();render.all()}

/* ---------- render ---------- */
const EST={ok:["ok","Aprobada"],anomalia:["alerta","Con anomalía"],rechazo:["falla","Rechazada"],proceso:["","En proceso"]};
const catChip=k=>k?`<span class="chip" style="--c:var(${CAT[k][1]})">${CAT[k][0]}</span>`:`<span style="color:var(--faint)">—</span>`;
/* E2 saca con el servo las mandarinas malas: no llegan a E4 y cuentan como rechazo */
const chipDescarte=`<span class="chip" style="--c:var(--c-rec)">Descartada en E2</span>`;
function textoRechazo(m,clasificadas){
  const terminadas=m.frutas_terminadas!=null?m.frutas_terminadas:clasificadas,desc=m.descartadas_e2||0;
  return `${num(m.rechazadas||0)} de ${num(terminadas)} ${terminadas===1?"mandarina terminada":"mandarinas terminadas"}`+
    (desc?` · ${num(desc)} ${desc===1?"descartada":"descartadas"} en E2`:"");
}
/* Clase de aviso de un valor según las anomalías que dejó la estación en la mandarina. */
const marca=(m,st)=>{const a=m.an.filter(z=>z[2]===st);return a.some(z=>z[0]==="falla")?"x":a.length?"w":""};

const render={
  cards(){
    if(S.live){renderLiveCards();return}
    const now=Date.now(),ph=S.ph||{},m=S.m;
    const set=(st,state,pill,body,foot,light)=>{const c=$("c-"+st);c.dataset.s=state;c.querySelector(".pill").textContent=pill;if(body!=null)c.querySelector(".bd").innerHTML=body;c.querySelector(".a").textContent=foot;c.querySelector(".ft .light").className="light "+(light||"")};
    ["E1","E2","E3","E4"].forEach((st,k)=>{
      const L=S.last[st],lm=L&&L.m;let state="espera",pill="En espera";
      if(!S.running){state="detenida";pill="Detenida"}
      else if(ph.t==="proc"&&ph.k===k){state="activo";pill="Procesando "+m.id}
      if(st==="E3"&&S.e3cut){state="sinsenal";pill="Sin señal"}
      let body="";
      if(lm){
        const d=lm.d[st],w=marca(lm,st);
        if(!d)body=`<div class="kv"><span>Lectura</span><b class="w">Sin datos</b></div>`;
        else if(st==="E1")body=`<div class="kv"><span>Imagen</span><b class="${d.validez_imagen?"":"x"}">${d.validez_imagen?"Válida":"No válida"}</b><span>Captura</span><b class="${d.estado_captura==="aceptada"?"":"w"}">${t(d.estado_captura)}</b><span>Posición</span><b class="${d.posicion_correcta?"":"w"}">${d.posicion_correcta?"Correcta":"Incorrecta"}</b></div>`;
        else if(st==="E2")body=`<div class="kv"><span>Calidad</span><b class="${/defectos|revision/.test(d.calidad_visual)?"w":""}">${t(d.calidad_visual)}</b><span>Confianza</span><b class="${d.confianza_visual<.7?"w":""}"><span class="bar" style="--v:${d.confianza_visual*100}%"></span>${dec(d.confianza_visual,2)}</b><span>Defectos</span><b class="${d.defectos_detectados.length?w:""}">${d.defectos_detectados.length?esc(defs(d.defectos_detectados)):"Ninguno"}</b></div>`;
        else if(st==="E3")body=`<div class="kv"><span>Diámetro</span><b class="${w}">${d.diametro_mm} mm</b><span>Tamaño</span><b>${t(d.tamano)}</b></div>`;
        else body=`<div class="kv"><span>Categoría</span><b style="color:var(${CAT[d.categoria_final][1]})">${CAT[d.categoria_final][0]}</b><span>Probabilidad</span><b>${dec(d.probabilidad,2)}</b><span>Revisión manual</span><b class="${d.requiere_revision_manual?"w":""}">${d.requiere_revision_manual?"Sí":"No"}</b></div>`;
      }
      let foot=lm?`Último: ${lm.id}, ${ago(now-L.t)}`:"Sin datos";
      if(st==="E3"&&S.e3cut)foot="No llegan datos de E3";
      const light=state==="sinsenal"?"falla":L&&L.flag?(L.flag==="falla"&&st!=="E4"?"falla":"alerta"):"ok";
      set(st,state,pill,body,foot,light)});
    // E5
    const reg=ph.t==="reg",R=S.lastReg;
    set("E5",reg?"activo":"espera",reg?"Registrando "+m.id:"Escuchando",
      `<div class="kv"><span>Mensajes del turno</span><b>${num(S.msgs)}</b><span>Mandarinas registradas</span><b>${num(S.hist.length)}</b><span>Base de datos</span><b>En línea</b></div>`,
      R?`Último registro: ${R.m.id}, ${ago(now-R.t)}`:"—","ok");
    // E6
    let st6="espera",pill6="Detenida en estación",mv="—";
    if(S.e6==="falla_mecanica"){st6="falla";pill6="Falla mecánica";mv="Detenida por falla"}
    else if(ph.t==="move"){st6="activo";pill6="En movimiento";mv=ph.to==="exit"?"Llevando a la salida":"Avanzando a E"+(ph.to+1)}
    else if(ph.t==="proc"){mv="Detenida en E"+(ph.k+1);pill6=mv}
    else if(ph.t==="reg"||ph.t==="gap"){pill6="En espera";mv="Esperando la próxima mandarina"}
    set("E6",st6,pill6,`<div class="kv"><span>Estado</span><b class="${S.e6==="normal"?"":"x"}">${t(S.e6)}</b><span>Movimiento</span><b>${mv}</b><span>Falla mecánica</span><b class="${S.e6==="normal"?"":"x"}">${S.e6==="normal"?"No":"Sí"}</b></div>`,
      "Última señal "+ago(now-S.last.E6.t),S.e6==="normal"?"ok":"falla");
  },
  gnow(){const m=S.m,ph=S.ph;
    if(S.live){
      $("gid").textContent=m?idCorto(m.id):"Sin lectura";
      const enEstacion=m&&cintaViva.estacion(m.id);
      $("gwhere").textContent=m
        ?descartes.vigente(m)?"Descartada por el servo de E2 · sale de la línea"
        :enEstacion?`En ${enEstacion} · según su última lectura`:(S.liveBelt&&S.liveBelt.estado_cinta==="normal"?"En cinta · posición no informada por E6":"Última mandarina recibida")
        :"E6 aún no informa una mandarina en cinta";
      const e3=m&&m.d.E3,e4=m&&m.d.E4;
      $("gfacts").innerHTML=m
        ?`<span>ID <b>${esc(m.id)}</b></span>${e3?`<span><b>${e3.diametro_mm} mm</b></span>`:""}<span class="verdict ${m.estado==="rechazo"?"rechazo":m.estado==="anomalia"?"anomalia":""}">${esc(EST[m.estado]?EST[m.estado][1]:"En proceso")}</span>${e4?catChip(e4.categoria_final):""}`
        :"<span>Sin datos recientes</span>";
      return
    }
    if(!m)return;
    $("gid").innerHTML=`<span>M-</span>${m.id.slice(-4)}`;
    let w;
    if(!S.running)w="Detenida, cinta con falla";
    else if(ph.t==="gap")w="Entrando a la línea";
    else if(ph.t==="move")w=ph.to==="exit"?"Saliendo de la línea":`Avanzando a E${ph.to+1}`;
    else if(ph.t==="proc")w=`En E${ph.k+1}, ${LONG["E"+(ph.k+1)]}`;
    else w="Registrando en E5";
    $("gwhere").textContent=w;
    const fin=m.done<4?"proceso":m.d.E4&&m.d.E4.categoria_final==="rechazo"?"rechazo":m.an.length?"anomalia":"ok";
    const secs=Math.round((Date.now()-m.realT0)/1000);
    $("gfacts").innerHTML=`<span>Entró <b>${hhmmss(m.realT0)}</b></span><span><b>${secs} s</b> en línea</span>${m.d.E3?`<span><b>${m.d.E3.diametro_mm} mm</b></span>`:""}<span class="verdict ${fin==="proceso"?"":fin}">${EST[fin][1]}</span>`},
  hist(){
    $("hist").innerHTML=S.hist.slice(0,100).map(m=>{const e=EST[m.estado],d=m.d;
      return `<tr class="${m.id===S.freshId?"fresh":""}"><td class="id"><button type="button" class="fruit-link" data-fruit-id="${esc(m.id)}">${esc(m.id)}</button></td><td>${m.out?hhmmss(m.out):"En proceso"}</td><td class="r">${d.E3?d.E3.diametro_mm+" mm":"—"}</td><td>${m.descE2&&!d.E4?chipDescarte:catChip(d.E4&&d.E4.categoria_final)}</td><td><span class="est"><span class="light ${e?e[0]:""}"></span>${e?e[1]:"En proceso"}</span></td></tr>`}).join("");
    $("histCount").textContent=S.live
      ?`${num(S.activeLotTotal)} mandarinas en el lote · mostrando ${num(S.hist.length)} recientes`
      :`${num(S.hist.length)} mandarinas en el turno`},
  openFruit(id){
    if(S.live){loadLiveFruit(id);return}
    const m=S.hist.find(f=>f.id===id);if(!m)return;
    const d=m.d,category=d.E4&&CAT[d.E4.categoria_final]?CAT[d.E4.categoria_final][0]:"Sin clasificación";
    const facts=[
      ["Lote", "LOTE-2026-11-A"],["Estado",EST[m.estado][1]],
      ["Ingreso",hhmmss(m.realT0)],["Salida",hhmmss(m.out)],
      ["Imagen E1",d.E1?(d.E1.validez_imagen?"Válida":"No válida"):"Sin dato"],
      ["Captura E1",d.E1?t(d.E1.estado_captura):"Sin dato"],
      ["Posición E1",d.E1?(d.E1.posicion_correcta?"Correcta":"Incorrecta"):"Sin dato"],
      ["Calidad visual",d.E2?t(d.E2.calidad_visual):"Sin dato"],
      ["Confianza visual",d.E2?dec(d.E2.confianza_visual,2):"Sin dato"],
      ["Defectos",d.E2&&d.E2.defectos_detectados.length?defs(d.E2.defectos_detectados):"Ninguno"],
      ["Diámetro",d.E3?`${d.E3.diametro_mm} mm`:"Sin dato"],
      ["Tamaño",d.E3?t(d.E3.tamano):"Sin dato"],
      ["Categoría final",category],
      ["Probabilidad",d.E4?dec(d.E4.probabilidad,2):"Sin dato"],
      ["Revisión manual",d.E4?(d.E4.requiere_revision_manual?"Sí":"No"):"Sin dato"],
      ["Alertas",String(m.an.length)]
    ];
    $("fruitDetail").innerHTML=`<header><h2>Detalle de ${esc(m.id)}</h2><button type="button" class="detail-close" id="closeFruitDetail">Cerrar detalle</button></header><dl class="fruit-facts">${facts.map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl><p class="s" style="margin-top:.75rem">${m.an.length?m.an.map(a=>`${esc(a[2])}: ${esc(a[1])}`).join(" · "):"Sin anomalías registradas"}</p>`;
    $("fruitDetail").hidden=false;
    $("closeFruitDetail").addEventListener("click",()=>{$("fruitDetail").hidden=true});
  },
  alerts(){
    const station=$("alertStation").value,severity=$("alertSeverity").value;
    const rows=S.alerts.filter(a=>(!station||a.st===station)&&(!severity||a.sev===severity));
    $("alerts").innerHTML=rows.map(a=>{const label=a.sev==="falla"?"Falla":a.sev==="info"?"Informativa":"Atención";
      return `<li class="${a.sev}"><span class="when">${hhmm(a.t)}</span><span class="msg"><span class="sev-label">${label}</span>${esc(a.msg.charAt(0).toUpperCase()+a.msg.slice(1))}</span><span class="who">${a.st} (${NAMES[a.st].toLowerCase()})${a.ref?", "+esc(a.ref):""}</span></li>`}).join("");
    if(!rows.length)$("alerts").innerHTML="<li class=\"info\"><span class=\"msg\">No hay alertas para estos filtros.</span></li>";
    const h=Date.now()-3600e3;$("alCount").textContent=S.alerts.filter(a=>a.sev!=="info"&&a.t>h).length+" en la última hora"},
  summary(){
    if(S.live){renderLiveSummary();return}
    const now=Date.now(),recent=S.hist.filter(m=>m.out>now-3600e3);
    const rejected=S.hist.filter(m=>m.d.E4&&m.d.E4.categoria_final==="rechazo").length;
    const total=Math.max(1,S.hist.length);
    const active=S.alerts.filter(a=>a.sev!=="info"&&a.t>now-3600e3).length;
    const critical=S.alerts.filter(a=>a.sev==="falla"&&a.st==="E6"&&a.t>now-3600e3).length;
    $("alertNavCount").textContent=String(active);
    $("alertNavCount").setAttribute("aria-label",`${active} alertas activas`);
    $("alertNavCount").hidden=active===0;
    $("summaryLineValue").textContent=S.running?"Operando normalmente":"Línea detenida";
    $("summaryLineDetail").textContent=S.running?(critical?"Revisar E6":"Todas las estaciones visibles"):"Reanudar desde controles";
    $("summaryLine").className=S.running?(critical?"warning":""): "danger";
    $("summaryThroughputValue").textContent=`${num(recent.length)} mand./h`;
    $("summaryThroughputDetail").textContent=recent.length>1?`Una cada ${Math.round(3600/recent.length)} s en promedio`:"Sin suficiente actividad";
    $("summaryRejectValue").textContent=`${dec(rejected/total*100)} %`;
    $("summaryRejectDetail").textContent=`${rejected} de ${num(S.hist.length)} frutas del turno`;
    $("summaryAlertsValue").textContent=`${active} ${active===1?"alerta":"alertas"}`;
    $("summaryAlertsDetail").textContent=critical?`${critical} falla(s) en E6`:"Última hora";
    $("summaryAlerts").className=critical?"danger":active?"warning":""},
  kpis(){
    if(S.live){renderLiveKpis();return}
    const now=Date.now(),H=S.hist,last=H.filter(m=>m.out>now-3600e3);
    $("kFph").innerHTML=`${num(last.length)}<small>mandarinas</small>`;
    $("kFphS").textContent=last.length>1?`Una cada ${Math.round(3600/last.length)} s en promedio`:"En los últimos 60 min";
    const bk=new Array(12).fill(0);last.forEach(m=>{const i=11-Math.floor((now-m.out)/300e3);if(i>=0&&i<12)bk[i]++});
    const mx=Math.max(1,...bk),pts=bk.map((v,i)=>[i*240/11,48-v/mx*42]);
    const ln=pts.map((p,i)=>(i?"L":"M")+p[0].toFixed(1)+","+p[1].toFixed(1)).join(""),end=pts[11];
    $("spark").innerHTML=`<line x1="0" x2="240" y1="48" y2="48" stroke="var(--rule)" stroke-width="1"/><path d="${ln}L240,52L0,52Z" fill="var(--ok)" fill-opacity=".14"/><path d="${ln}" fill="none" stroke="var(--ok)" stroke-width="2" vector-effect="non-scaling-stroke"/><circle cx="${end[0]-3}" cy="${end[1]}" r="3" fill="var(--ok)"/>`;
    const n=Math.max(1,H.length);
    const rej=H.filter(m=>m.d.E4&&m.d.E4.categoria_final==="rechazo").length,ano=H.filter(m=>m.an.length).length;
    $("kRej").innerHTML=`${dec(rej/n*100)}<small>%</small>`;$("kRejS").textContent=`${rej} de ${num(H.length)} mandarinas del turno`;
    $("kAno").textContent=`${Math.round(ano/n*100)} % de las mandarinas con alguna anomalía`;
    const cats=Object.keys(CAT).map(k=>[k,H.filter(m=>m.d.E4&&m.d.E4.categoria_final===k).length]);
    $("mix").innerHTML=cats.map(([k,v])=>v?`<i style="--c:var(${CAT[k][1]});flex:${v}" title="${CAT[k][0]}: ${v}"></i>`:"").join("");
    $("legend").innerHTML=cats.map(([k,v])=>`<span class="chip" style="--c:var(${CAT[k][1]})">${CAT[k][0]}<b>${Math.round(v/n*100)}%</b></span>`).join("");
    const cnt={E1:0,E2:0,E3:0,E4:0,E6:0};H.forEach(m=>m.an.forEach(a=>cnt[a[2]]++));S.alerts.forEach(a=>{if(a.st==="E6"&&a.sev!=="info")cnt.E6++});
    const m2=Math.max(1,...Object.values(cnt));
    $("bars").innerHTML=Object.entries(cnt).map(([k,v])=>`<span>${k} ${NAMES[k].toLowerCase()}</span><span class="bar"><i style="width:${v/m2*100}%"></i></span><b>${v}</b>`).join("");
    const avg=[0,1,2,3].map(i=>H.reduce((s,m)=>s+m.dur[i],0)/n),tot=avg.reduce((a,b)=>a+b,0);
    $("seq").innerHTML=avg.map((v,i)=>`<div style="flex:${v}"><b>${dec(v)} s</b><span>E${i+1}</span></div>`).join("");
    $("seqS").textContent=`Proceso promedio por mandarina: ${dec(tot)} s, sin contar el traslado en la cinta`},
  health(){
    if(S.live){renderLiveHealth();return}
    const p=S.pi;
    const conn=S.e3cut?4:5,L=c=>`<span class="light ${c}"></span>`;
    $("health").innerHTML=[
      ["Estaciones",`${L(conn===5?"ok":"alerta")}${conn} de 5`],["Servidor :8000",`${L("ok")}En línea`],
      ["Base de datos",`${L("ok")}${num(S.msgs)}`],["Internet",`${L("ok")}No requerido`],
      ["Temperatura",`${L(p.temp>70?"alerta":"ok")}${p.temp.toFixed(0)} °C`],["CPU",`${p.cpu.toFixed(0)} %`],
      ["Memoria",`${dec(p.ram)}/4 GB`],["Disco","14 %"]
    ].map(([k,v])=>`<div><span>${k}</span><b>${v}</b></div>`).join("");
    const up=Date.now()-S.shiftStart;$("uptime").textContent=`Encendida hace ${Math.floor(up/3600e3)} h ${Math.floor(up%3600e3/60e3)} min`},
  prediction(){
    if(!window.E5Api||E5Api.mode==="sim")return;
    S.predAt=Date.now();
    E5Api.getPredicciones().then(renderPrediction).catch(error=>{
      $("predCard").dataset.estado="error";
      $("kPredEstado").textContent="No se pudo consultar la IA";
      $("kPred").innerHTML="<small>Sin datos</small>";
      $("kPredS").textContent=error.message;
      $("kPredFacts").innerHTML="";$("kPredFuente").textContent="";
    })},
  top(){
    $("clock").textContent=hhmmss(Date.now());$("turno").textContent=hhmm(S.shiftStart);
    if(S.live){
      $("lote").textContent=S.activeLot||"Sin lotes";
      const belt=S.liveBelt;
      const state=belt?belt.estado_cinta:null;
      const status=$("connectionStatus");
      status.dataset.state=S.apiOnline?"online":"offline";
      status.textContent=S.apiOnline
        ?(S.apiError?"E5 en línea · datos parciales":S.enVivo?"En vivo":"E5 conectado")
        :"Sin conexión con E5";
      const bs=$("beltState");
      bs.classList.toggle("stop",state==="detenida"||state==="falla_mecanica");
      bs.querySelector("span").textContent=!belt?"Sin señal de cinta":
        state==="normal"?"Cinta en marcha":state==="detenida"?"Cinta detenida":"Falla mecánica";
      const bc=$("beacon");
      const failed=state==="falla_mecanica"||Boolean(belt&&belt.falla_mecanica_detectada);
      bc.classList.toggle("on",failed);
      bc.querySelector("span").textContent=failed?"Baliza y sirena activas":"Baliza apagada";
      $("stopbar").hidden=!failed;
      $("stopmsg").textContent=failed?"E6 informa una falla mecánica.":"";
      return
    }
    const connection=$("connectionStatus");
    connection.dataset.state="loading";
    connection.textContent="Modo demostración";
    const bs=$("beltState");bs.classList.toggle("stop",!S.running);bs.querySelector("span").textContent=S.running?"Cinta en marcha":"Cinta detenida";
    const bc=$("beacon");bc.classList.toggle("on",S.e6==="falla_mecanica");bc.querySelector("span").textContent=S.e6==="falla_mecanica"?"Baliza y sirena activas":"Baliza apagada";
    const was=$("stopbar").hidden;$("stopbar").hidden=S.running;if(was!==S.running){requestAnimationFrame(marks)}},
  all(){render.cards();render.gnow();render.hist();render.alerts();render.kpis();render.summary();render.top()}
};

/* ---------- IA predictiva por lote (docs/plan/plan-ia-predictiva.md) ---------- */
const catName=c=>CAT[c]?CAT[c][0]:c;
const pct=(v,n=0)=>v==null?"Sin dato":`${dec(v*100,n)} %`;
const ESTADO_IA={
  sin_lotes_finalizados:()=>"Finaliza un lote para que la IA lo analice.",
  esperando_frutas:p=>p.frutas_pendientes
    ?`Esperando ${num(p.frutas_pendientes)} mandarina(s) en proceso de ${p.id_lote} para analizarlo.`
    :`Revisando las mandarinas de ${p.id_lote} antes de analizarlo…`,
  analizando:p=>`Analizando ${p.id_lote}…`,
  lista:p=>`Último análisis: ${p.id_lote}.`,
  datos_insuficientes:p=>`Análisis de ${p.id_lote}: datos insuficientes.`,
  error:p=>p.mensaje||`El análisis de ${p.id_lote} falló.`
};
function conRango(ind,unidad,n=1){
  if(!ind)return "Sin dato";
  return `${dec(ind.valor,n)}${unidad}`+(ind.error_medio!=null&&ind.min!==ind.max?` (${dec(ind.min,n)}–${dec(ind.max,n)})`:"");
}
function renderPrediction(p){
  const estado=ESTADO_IA[p.estado];
  $("predCard").dataset.estado=p.estado;
  $("kPredEstado").textContent=estado?estado(p):p.estado;
  const r=p.resultado,pr=r&&r.pronostico_proximo_lote,cl=r&&r.clasificador;
  if(pr&&pr.disponible){
    const rej=pr.porcentaje_rechazo;
    $("kPred").innerHTML=`${dec(rej.valor)}<small>% de rechazo esperado</small>`;
    $("kPredS").textContent=rej.error_medio!=null
      ?`Rango ${dec(rej.min)}–${dec(rej.max)} %, según el error del método en los lotes anteriores.`
      :"Sin rango todavía.";
    const tam=pr.mezcla_tamanos?Object.entries(pr.mezcla_tamanos).map(([k,v])=>`${t(k)} ${dec(v,0)} %`).join(" · "):"Sin dato";
    const def=pr.defectos_probables.length?pr.defectos_probables.map(d=>`${defs([d.defecto])} ${dec(d.porcentaje,0)} %`).join(" · "):"Ninguno";
    const m100=pr.minutos_por_100_frutas;
    const facts=[
      ["Ritmo",conRango(pr.frutas_por_minuto," mandarinas/min")],
      ["Cada 100 mandarinas",m100?`${dec(m100.valor,0)} min`+(m100.min!=null&&m100.max!=null&&m100.min!==m100.max?` (${dec(m100.min,0)}–${dec(m100.max,0)})`:""):"Sin dato"],
      ["Tiempo en la línea",conRango(pr.segundos_en_linea," s",0)],
      ["Tamaños",tam],["Defectos probables",def]
    ];
    $("kPredFacts").innerHTML=facts.map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
    $("kPredFuente").textContent=`Suavizado exponencial con ${num(pr.lotes_usados)} lotes y ${num(pr.frutas_usadas)} mandarinas.`;
  }else{
    $("kPred").innerHTML=`<small>${r?"Datos insuficientes":"Sin análisis"}</small>`;
    $("kPredS").textContent=pr&&pr.motivo||"La IA analiza cada lote cuando todas sus mandarinas salen de la línea.";
    $("kPredFacts").innerHTML="";$("kPredFuente").textContent="";
  }
  if(cl&&cl.disponible){
    const v=cl.validacion;
    $("kIa").innerHTML=v&&v.exactitud!=null?`${dec(v.exactitud*100,0)}<small>% de acierto</small>`:"<small>Entrenado</small>";
    $("kIaS").textContent=v&&v.exactitud!=null
      ?`Validado con ${v.id_lote}: ${num(v.aciertos)} de ${num(v.evaluadas)}. Decir siempre "${catName(v.clase_mayoritaria)}" acertaría ${pct(v.exactitud_clase_mayoritaria)}.`
      :`Naive Bayes con ${num(cl.frutas_entrenamiento)} mandarinas; falta un lote anterior para validarlo.`;
    const vivo=p.en_vivo;
    $("kIaVivo").textContent=vivo&&vivo.evaluadas
      ?`En vivo: acertó ${num(vivo.aciertos)} de ${num(vivo.evaluadas)} mandarinas nuevas (${pct(vivo.exactitud)}).`
      :"Predice la categoría de cada mandarina nueva con E2 y E3, antes de E4.";
  }else{
    $("kIa").innerHTML="<small>Sin modelo</small>";
    $("kIaS").textContent=cl&&cl.motivo||"Se entrena al finalizar un lote.";
    $("kIaVivo").textContent="";
  }
}

function dateMs(value){
  const parsed=Date.parse(value||"");
  return Number.isFinite(parsed)?parsed:0
}
function traceToModel(trace){
  const details={E1:trace.e1,E2:trace.e2,E3:trace.e3,E4:trace.e4};
  const alerts=(trace.alertas||[]).map(a=>[a.severidad,a.mensaje,a.estacion]);
  return {id:trace.id_fruta,id_lote:trace.id_lote,realT0:dateMs(trace.ingreso),out:dateMs(trace.salida),
    d:details,an:alerts,estado:trace.estado,alertCount:alerts.length,descE2:Boolean(trace.e2&&trace.e2.descartada)}
}
function summaryToModel(fruta,idLote){
  const d={
    E1:null,
    E2:fruta.calidad_visual?{calidad_visual:fruta.calidad_visual,confianza_visual:fruta.confianza_visual,defectos_detectados:fruta.defectos_detectados||[]}:null,
    E3:fruta.diametro_mm==null?null:{diametro_mm:fruta.diametro_mm,tamano:fruta.tamano},
    E4:fruta.categoria_final?{categoria_final:fruta.categoria_final,probabilidad:fruta.probabilidad,requiere_revision_manual:null}:null
  };
  return {id:fruta.id_fruta,id_lote:idLote,realT0:dateMs(fruta.ingreso),out:dateMs(fruta.salida),
    d:d,an:[],estado:fruta.estado,alertCount:fruta.alertas||0,descE2:Boolean(fruta.descartada_e2)}
}
function setLiveMessage(message,isError){
  const box=$("liveError");
  box.textContent=message||"";
  box.dataset.state=isError?"error":"warning"
}
function renderLiveCards(){
  const now=Date.now();
  const set=(station,state,pill,body,foot,light)=>{
    const card=$("c-"+station);
    card.dataset.s=state;
    card.querySelector(".pill").textContent=pill;
    card.querySelector(".bd").innerHTML=body;
    card.querySelector(".a").textContent=foot;
    card.querySelector(".ft .light").className="light "+light
  };
  ["E1","E2","E3","E4"].forEach(st=>{
    const signal=S.liveStations[st],last=S.last[st],fruit=last&&last.m,d=fruit&&fruit.d[st];
    const state=!signal||signal.estado==="sin_senal"?"sinsenal":signal.estado==="falla"?"falla":"ok";
    let body="<div class=\"kv\"><span>Lectura</span><b>Esperando el primer envío</b></div>";
    if(d){
      if(st==="E1")body=`<div class="kv"><span>Imagen</span><b>${d.validez_imagen?"Válida":"No válida"}</b><span>Captura</span><b>${esc(t(d.estado_captura))}</b><span>Posición</span><b>${d.posicion_correcta?"Correcta":"Incorrecta"}</b></div>`;
      else if(st==="E2")body=`<div class="kv"><span>Calidad</span><b>${esc(t(d.calidad_visual))}</b><span>Confianza</span><b>${dec(d.confianza_visual,2)}</b><span>Defectos</span><b>${d.defectos_detectados&&d.defectos_detectados.length?esc(defs(d.defectos_detectados)):"Ninguno"}</b><span>Servo</span><b class="${d.descartada?"descarte":""}">${d.descartada?"Descartada: sale de la línea":"Sigue en la línea"}</b></div>`;
      else if(st==="E3")body=`<div class="kv"><span>Diámetro</span><b>${num(d.diametro_mm)} mm</b><span>Tamaño</span><b>${esc(t(d.tamano))}</b></div>`;
      else body=`<div class="kv"><span>Categoría</span><b>${esc(CAT[d.categoria_final]?CAT[d.categoria_final][0]:d.categoria_final||"Sin clasificar")}</b><span>Probabilidad</span><b>${d.probabilidad==null?"—":dec(d.probabilidad,2)}</b><span>Revisión manual</span><b>${d.requiere_revision_manual==null?"—":d.requiere_revision_manual?"Sí":"No"}</b></div>`
    }else if(signal&&signal.id_fruta){
      body=`<div class="kv"><span>Último ID</span><b>${esc(signal.id_fruta)}</b><span>Detalle</span><b>No disponible</b></div>`
    }
    let foot=signal&&signal.ultima_lectura
      ?`Último: ${signal.id_fruta||"—"} · ${ago(now-dateMs(signal.ultima_lectura))}`
      :"Sin lectura recibida";
    // Descartada por E2: se ve unos segundos y se retira de la tarjeta
    const fase=st==="E2"?descartes.fase(fruit):"normal";
    if(fase==="oculta"){
      body="<div class=\"kv\"><span>Lectura</span><b>Esperando la siguiente mandarina</b></div>";
      foot=signal&&signal.ultima_lectura?`Última lectura ${ago(now-dateMs(signal.ultima_lectura))}`:foot;
    }
    set(st,state,state==="ok"?"Conectada":state==="falla"?"Con falla":"Sin lectura",body,foot,
      state==="ok"?"ok":state==="falla"?"falla":"falla");
    if(st==="E2")$("c-E2").querySelector(".bd").classList.toggle("desvanece",fase==="saliendo")
  });
  const metricas=S.liveMetrics||{},total=S.activeLotTotal||0;
  set("E5",S.apiOnline?"ok":"falla",S.apiOnline?"API disponible":"Sin conexión",
    `<div class="kv"><span>Lote reciente</span><b>${esc(S.activeLot||"Sin lotes")}</b><span>Frutas del lote</span><b>${num(total)}</b><span>Procesadas hoy</span><b>${num(metricas.frutas_turno||0)}</b></div>`,
    S.apiOnline?"Base de datos disponible":"API no disponible",S.apiOnline?"ok":"falla");

  const belt=S.liveBelt,signal=S.liveStations.E6;
  const state=!signal||signal.estado==="sin_senal"?"sinsenal":
    signal.estado==="falla"||belt&&belt.falla_mecanica_detectada?"falla":"ok";
  const beltText=belt&&belt.estado_cinta?t(belt.estado_cinta):"Sin lectura";
  const ldrText=belt&&belt.lectura_ldr!=null?`${num(belt.lectura_ldr)} / 1023`:"Sin dato";
  // Salud del Arduino según su latido (detalle en Sistema y diagnóstico)
  const arduino=belt&&belt.arduino;
  const arduinoText=!arduino||arduino.conexion==="sin_datos"?"Sin latido":
    arduino.conexion!=="conectado"?"Sin conexión":{OK:"Salud OK",ALERTA:"En alerta",FALLA:"En falla"}[arduino.salud]||arduino.salud;
  const body=belt
    ?`<div class="kv"><span>Estado</span><b>${esc(beltText)}</b><span>Sensor LDR</span><b>${ldrText}</b><span>Falla mecánica</span><b>${belt.falla_mecanica_detectada?"Sí":"No"}</b><span>Mandarina</span><b>${esc(belt.id_fruta||"No identificada")}</b><span>Arduino</span><b><a href="#sistema">${esc(arduinoText)}</a></b></div>`
    :"<div class=\"kv\"><span>Estado</span><b>Esperando el primer heartbeat</b></div>";
  const foot=signal&&signal.ultima_lectura
    ?`Último heartbeat · ${ago(now-dateMs(signal.ultima_lectura))}`
    :"Sin señal de E6";
  set("E6",state,state==="ok"?"Conectada":state==="falla"?"Falla mecánica":"Sin lectura",body,foot,
    state==="ok"?"ok":state==="falla"?"falla":"falla")
}
function renderLiveSummary(){
  const metrics=S.liveMetrics||{},alerts=S.alerts;
  const classified=Object.values(metrics.por_categoria||{}).reduce((sum,value)=>sum+value,0);
  const active=alerts.filter(a=>a.sev!=="info").length;
  const critical=alerts.filter(a=>a.sev==="falla"&&a.st==="E6").length+
    (S.liveBelt&&(S.liveBelt.estado_cinta==="falla_mecanica"||S.liveBelt.falla_mecanica_detectada)?1:0);
  const missing=["E1","E2","E3","E4","E6"].filter(st=>!S.liveStations[st]||S.liveStations[st].estado==="sin_senal");
  const stopped=S.liveBelt&&S.liveBelt.estado_cinta==="detenida";
  $("alertNavCount").textContent=String(active);
  $("alertNavCount").setAttribute("aria-label",`${active} alertas activas`);
  $("alertNavCount").hidden=active===0;
  $("summaryLineValue").textContent=critical?"Falla en cinta":stopped?"Cinta detenida":missing.length?"Esperando estaciones":"Operando";
  $("summaryLineDetail").textContent=critical?"E6 informa una falla mecánica":stopped?"E6 informa que la cinta está detenida":
    missing.length?`${missing.length} estación(es) sin lecturas`:"Señal recibida de todas las estaciones";
  $("summaryLine").className=critical?"danger":stopped||missing.length?"warning":"";
  $("summaryThroughputValue").textContent=`${num(metrics.frutas_ultima_hora||0)} mand./h`;
  $("summaryThroughputDetail").textContent="Lecturas cerradas en los últimos 60 min";
  $("summaryRejectValue").textContent=`${dec(metrics.porcentaje_rechazo||0)} %`;
  $("summaryRejectDetail").textContent=`${num(metrics.rechazadas||0)} de ${num(classified)} clasificadas`;
  $("summaryAlertsValue").textContent=`${active} ${active===1?"alerta":"alertas"}`;
  $("summaryAlertsDetail").textContent=critical?`${critical} falla(s) en E6`:"Alertas activas recibidas por E5";
  $("summaryAlerts").className=critical?"danger":active?"warning":""
}
function renderLiveKpis(){
  const metrics=S.liveMetrics||{},categories=metrics.por_categoria||{},series=metrics.frutas_por_hora||[];
  const hourly=metrics.frutas_ultima_hora||0;
  $("kFph").innerHTML=`${num(hourly)}<small>mandarinas</small>`;
  $("kFphS").textContent="Clasificadas en los últimos 60 min";
  const buckets=new Array(12).fill(0),now=Date.now();
  series.forEach(item=>{
    const age=now-dateMs(item.hora),index=11-Math.floor(age/3600e3);
    if(index>=0&&index<buckets.length)buckets[index]=item.cantidad
  });
  const max=Math.max(1,...buckets),points=buckets.map((value,index)=>[index*240/11,48-value/max*42]);
  const line=points.map((point,index)=>(index?"L":"M")+point[0].toFixed(1)+","+point[1].toFixed(1)).join("");
  $("spark").innerHTML=`<line x1="0" x2="240" y1="48" y2="48" stroke="var(--rule)" stroke-width="1"/><path d="${line}L240,52L0,52Z" fill="var(--ok)" fill-opacity=".12"/><path d="${line}" fill="none" stroke="var(--ok)" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
  const total=Object.values(categories).reduce((sum,value)=>sum+value,0);
  $("kRej").innerHTML=`${dec(metrics.porcentaje_rechazo||0)}<small>%</small>`;
  $("kRejS").textContent=textoRechazo(metrics,total);
  const anomalies={E1:0,E2:0,E3:0,E4:0,E6:0};
  S.alerts.forEach(alert=>{if(alert.sev!=="info"&&Object.hasOwn(anomalies,alert.st))anomalies[alert.st]++});
  $("kAno").textContent=`${S.alerts.filter(alert=>alert.sev!=="info").length} alertas activas`;
  $("mix").innerHTML=Object.entries(categories).filter(([,count])=>count>0)
    .map(([category,count])=>`<i style="--c:var(${CAT[category]?CAT[category][1]:"--off"});flex:${count}" title="${esc(CAT[category]?CAT[category][0]:category)}: ${count}"></i>`).join("");
  $("legend").innerHTML=Object.entries(categories).map(([category,count])=>
    `<span class="chip" style="--c:var(${CAT[category]?CAT[category][1]:"--off"})">${esc(CAT[category]?CAT[category][0]:category)}<b>${total?Math.round(count/total*100):0}%</b></span>`).join("");
  const maxAlerts=Math.max(1,...Object.values(anomalies));
  $("bars").innerHTML=Object.entries(anomalies).map(([station,count])=>
    `<span>${station} ${NAMES[station].toLowerCase()}</span><span class="bar"><i style="width:${count/maxAlerts*100}%"></i></span><b>${count}</b>`).join("");
  $("seq").textContent="Tiempo por etapa no disponible en las lecturas recibidas";
  $("seqS").textContent="E5 no estima duraciones que las estaciones no informan"
}
function renderLiveHealth(){
  const system=S.liveSystem||{},stations=Object.values(S.liveStations);
  const connected=stations.filter(station=>station.estado==="ok"||station.estado==="falla").length;
  const display=(value,suffix)=>value==null?"No disponible":`${num(Math.round(value*10)/10)}${suffix}`;
  const light=state=>`<span class="light ${state}"></span>`;
  $("health").innerHTML=[
    ["Estaciones",`${light(connected===5?"ok":"alerta")}${connected} de 5 con lectura`],
    ["Servidor E5",`${light(S.apiOnline?"ok":"falla")}${S.apiOnline?"En línea":"Sin conexión"}`],
    ["Temperatura",display(system.temperatura_c," °C")],
    ["CPU",display(system.cpu_porcentaje," %")],
    ["Memoria",display(system.ram_porcentaje," %")],
    ["Almacenamiento",display(system.almacenamiento_porcentaje," %")],
    ["Internet","No requerido"],
    ["Base de datos",S.apiOnline?"Conectada":"No disponible"]
  ].map(([label,value])=>`<div><span>${label}</span><b>${value}</b></div>`).join("");
  $("uptime").textContent=S.apiOnline?`Última actualización ${hhmmss(Date.now())}`:"Sin conexión con E5"
}
async function loadLiveFruit(id){
  const detail=$("fruitDetail");
  detail.hidden=false;
  detail.innerHTML=`<p role="status">Consultando trazabilidad de ${esc(id)}…</p>`;
  try{
    const fruit=await E5Api.getFruta(id),model=traceToModel(fruit),d=model.d;
    const category=d.E4&&CAT[d.E4.categoria_final]?CAT[d.E4.categoria_final][0]:model.descE2?"Rechazo (descartada en E2)":"Sin clasificación";
    const facts=[
      ["Lote",fruit.id_lote],["Estado",EST[fruit.estado]?EST[fruit.estado][1]:fruit.estado],
      ["Ingreso",fruit.ingreso?hhmmss(dateMs(fruit.ingreso)):"Sin dato"],["Salida",fruit.salida?hhmmss(dateMs(fruit.salida)):"En proceso"],
      ["Imagen E1",d.E1?(d.E1.validez_imagen?"Válida":"No válida"):"Sin dato"],
      ["Captura E1",d.E1?t(d.E1.estado_captura):"Sin dato"],
      ["Posición E1",d.E1?(d.E1.posicion_correcta?"Correcta":"Incorrecta"):"Sin dato"],
      ["Calidad visual",d.E2?t(d.E2.calidad_visual):"Sin dato"],
      ["Confianza visual",d.E2?dec(d.E2.confianza_visual,2):"Sin dato"],
      ["Defectos",d.E2&&d.E2.defectos_detectados.length?defs(d.E2.defectos_detectados):"Ninguno"],
      ["Descarte en E2",d.E2?(d.E2.descartada?"Sí: el servo la sacó de la línea":"No"):"Sin dato"],
      ["Diámetro",d.E3?`${d.E3.diametro_mm} mm`:"Sin dato"],["Tamaño",d.E3?t(d.E3.tamano):"Sin dato"],
      ["Categoría final",category],["Probabilidad",d.E4?dec(d.E4.probabilidad,2):"Sin dato"],
      ["Revisión manual",d.E4?(d.E4.requiere_revision_manual?"Sí":"No"):"Sin dato"],["Alertas",String(model.an.length)],
      ["Predicción IA",fruit.prediccion_ia
        ?`${catName(fruit.prediccion_ia.categoria)} · ${pct(fruit.prediccion_ia.probabilidad)}`+
          (fruit.prediccion_ia.acierto===true?" · acertó":fruit.prediccion_ia.acierto===false?" · no acertó":" · antes de E4")
        :"Sin predicción"]
    ];
    detail.innerHTML=`<header><h2>Detalle de ${esc(id)}</h2><button type="button" class="detail-close" id="closeFruitDetail">Cerrar detalle</button></header><dl class="fruit-facts">${facts.map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value==null?"Sin dato":value)}</dd></div>`).join("")}</dl><p class="s" style="margin-top:.75rem">${model.an.length?model.an.map(a=>`${esc(a[2])}: ${esc(a[1])}`).join(" · "):"Sin anomalías registradas"}</p>`;
    $("closeFruitDetail").addEventListener("click",()=>{detail.hidden=true})
  }catch(error){
    detail.innerHTML=`<p role="alert">No se pudo consultar la trazabilidad de ${esc(id)}: ${esc(error.message)}</p><button type="button" class="detail-close" id="closeFruitDetail">Cerrar</button>`;
    $("closeFruitDetail").addEventListener("click",()=>{detail.hidden=true})
  }
}
let liveRefreshTimer=0,liveRefreshInProgress=false,liveRefreshPending=false;
/* Aviso de dato nuevo: refresca ya; si hay una consulta en curso, repite al terminar. */
function avisoCambio(){
  if(liveRefreshInProgress){liveRefreshPending=true;return}
  clearTimeout(liveRefreshTimer);
  liveRefreshTimer=setTimeout(refreshLiveData,100)
}
async function refreshLiveData(){
  if(liveRefreshInProgress)return;
  liveRefreshInProgress=true;
  liveRefreshPending=false;
  try{
    const [lotes,stationData,alertData,system]=await Promise.all([
      E5Api.getLotes(),E5Api.getEstaciones(),E5Api.getAlertas(),E5Api.getSistema()
    ]);
    if(!Array.isArray(lotes))throw new Error("La respuesta de lotes no tiene el formato esperado");
    const lote=lotes[0]||null;
    const loteActivo=lotes.find(item=>item.estado==="activo")||null;
    $("activeLotId").textContent=loteActivo?loteActivo.id_lote:"Sin lote activo";
    S.openLot=loteActivo?loteActivo.id_lote:null;
    $("finishLotBtn").disabled=!S.openLot;
    const [metrics,fruitData]=lote
      ?await Promise.all([E5Api.getMetricas(lote.id_lote),E5Api.getFrutas({lote:lote.id_lote,limit:100})])
      :await Promise.all([E5Api.getMetricas(),Promise.resolve({frutas:[],total_frutas:0})]);
    const stations=stationData.estaciones||[];
    const traceIds=[...new Set(stations.map(station=>station.id_fruta).filter(Boolean))];
    const traces=await Promise.allSettled(traceIds.map(id=>E5Api.getFruta(id)));
    const traceById={};
    const traceErrors=[];
    traces.forEach((result,index)=>{
      if(result.status==="fulfilled")traceById[traceIds[index]]=traceToModel(result.value);
      else traceErrors.push(`${traceIds[index]}: ${result.reason.message}`)
    });
    S.activeLot=lote?lote.id_lote:null;
    S.activeLotTotal=lote?lote.total_frutas||0:0;
    S.liveMetrics=metrics;
    S.liveSystem=system;
    S.liveStations=Object.fromEntries(stations.map(station=>[station.estacion,station]));
    S.liveBelt=S.liveStations.E6||null;
    S.e6=S.liveBelt&&S.liveBelt.estado_cinta||"sin_senal";
    S.running=S.liveBelt&&S.liveBelt.estado_cinta==="normal"&&!S.liveBelt.falla_mecanica_detectada;
    S.alerts=(alertData.alertas||[]).map(alert=>({
      id:alert.id,sev:alert.severidad,st:alert.estacion,msg:alert.mensaje,ref:alert.id_fruta,t:dateMs(alert.creada_en)
    }));
    S.hist=(fruitData.frutas||[]).map(fruta=>summaryToModel(fruta,S.activeLot));
    S.last={};
    stations.forEach(station=>{
      if(station.estacion==="E6"||!station.ultima_lectura)return;
      const fruit=traceById[station.id_fruta];
      S.last[station.estacion]={t:dateMs(station.ultima_lectura),m:fruit||null,flag:station.severidad_ultima||null}
    });
    // Diferencia entre el reloj del navegador y el de E5, para medir cuánto lleva una descartada
    if(dateMs(stationData.ahora))S.relojOffset=Date.now()-dateMs(stationData.ahora);
    S.traceById=traceById;
    if(S.last.E2&&S.last.E2.m)descartes.ver(S.last.E2.m,S.last.E2.t);
    cintaViva.actualizar(dateMs(stationData.ahora)||Date.now());
    elegirEnCurso();
    S.lastReg=S.hist.find(fruta=>fruta.out)||null;
    S.freshId=S.hist.length?S.hist[0].id:null;
    S.shiftStart=dateMs(metrics.desde)||S.shiftStart;
    S.apiOnline=true;
    S.apiError=traceErrors.join("; ");
    setLiveMessage(S.apiError?`No se pudieron cargar algunos detalles de fruta: ${S.apiError}`:"",Boolean(S.apiError));
    render.all();render.health();render.top();feedCheck();
    // El aviso en vivo llega al terminar el análisis: se consulta la IA, como máximo cada 4 s
    if(Date.now()-(S.predAt||0)>=4000)render.prediction()
  }catch(error){
    S.apiOnline=false;
    S.apiError=error.message;
    setLiveMessage(`No se pudo actualizar el dashboard desde E5: ${error.message}`,true);
    render.top();render.health()
  }finally{
    liveRefreshInProgress=false;
    clearTimeout(liveRefreshTimer);
    /* Sin avisos se sigue consultando cada 5 s: es el respaldo si se corta el canal en vivo. */
    liveRefreshTimer=setTimeout(refreshLiveData,liveRefreshPending?300:5000)
  }
}

/* ---------- navegación y vistas de detalle ---------- */
function fechaComunicacion(value){
  const date=new Date(value);
  return Number.isNaN(date.getTime())?"Fecha no disponible":date.toLocaleString("es-CL");
}
function loadE1Images(){
  const status=$("e1ImagesStatus"),gallery=$("e1ImageGallery");
  status.textContent="Actualizando galería…";
  return E5Api.getImagenesE1().then(data=>{
    gallery.replaceChildren();
    data.imagenes.forEach(item=>{
      const card=document.createElement("article");
      card.className="image-card";
      const image=document.createElement("img");
      image.src=E5Api.base+"/api/v1/imagenes-e1/"+encodeURIComponent(item.id_imagen);
      image.alt=`Imagen real de ${item.id_fruta}, recibida desde E1`;
      image.loading="lazy";
      const info=document.createElement("p");
      info.textContent=`${item.id_fruta} · ${fechaComunicacion(item.recibida_en)} · ${num(item.size_bytes)} bytes`;
      card.append(image,info);
      gallery.append(card);
    });
    status.textContent=data.total
      ?`Se muestran ${data.imagenes.length} de ${data.total} imágenes conservadas.`
      :"No hay imágenes reales de E1 almacenadas todavía.";
  }).catch(error=>{
    status.textContent=`No se pudieron cargar las imágenes: ${error.message}`;
  });
}
function loadCommunicationLogs(){
  const status=$("communicationStatus"),list=$("communicationEvents");
  status.textContent="Actualizando logs…";
  return E5Api.getComunicaciones().then(data=>{
    list.replaceChildren();
    data.eventos.forEach(event=>{
      const row=document.createElement("li");
      row.className="communication-event";
      const header=document.createElement("header");
      header.textContent=`${fechaComunicacion(event.timestamp)} · ${event.station} · ${event.method} ${event.path} · HTTP ${event.status}`;
      const meta=document.createElement("p");
      meta.textContent=`${event.duration_ms} ms · ${event.content_type||"sin tipo"} · ${num(event.body_bytes)} bytes${event.body_truncated?" · payload omitido por superar 64 KiB":""}`;
      const details=document.createElement("details");
      const summary=document.createElement("summary");
      summary.textContent="Ver payload JSON";
      const payload=document.createElement("pre");
      payload.textContent=event.payload===null
        ?"Payload JSON no disponible; la carga puede ser multipart o no ser JSON válido."
        :JSON.stringify(event.payload,null,2);
      details.append(summary,payload);
      row.append(header,meta,details);
      list.append(row);
    });
    status.textContent=data.eventos.length
      ?`Mostrando ${data.eventos.length} de hasta ${data.limite} requests recientes.`
      :"Aún no se han recibido requests de ingesta desde que inició la API.";
  }).catch(error=>{
    status.textContent=`No se pudieron cargar los logs: ${error.message}`;
  });
}
async function finishLot(){
  const id=S.openLot;
  if(!id)return;
  if(!window.confirm(`Se finalizará ${id}. Las mandarinas que ya están en la línea terminan su recorrido; las nuevas se rechazarán hasta iniciar otro lote. ¿Continuar?`))return;
  const button=$("finishLotBtn");
  button.disabled=true;
  $("lotAdminStatus").textContent="Finalizando lote…";
  try{
    await E5Api.finalizarLote(id);
    await refreshLiveData();
    render.prediction();
    $("lotAdminStatus").textContent=`Lote ${id} finalizado. La IA lo analizará cuando todas sus mandarinas salgan de la línea; el avance se ve en Producción.`;
  }catch(error){
    $("lotAdminStatus").textContent=`No se pudo finalizar el lote: ${error.message}`;
  }finally{
    button.disabled=!S.openLot;
  }
}
async function startNewLot(){
  if(!window.confirm("Se finalizará el lote activo (la IA lo analizará cuando salgan sus mandarinas) y se creará otro. ¿Continuar?"))return;
  const button=$("startLotBtn");
  button.disabled=true;
  $("lotAdminStatus").textContent="Iniciando nuevo lote…";
  try{
    const lote=await E5Api.iniciarNuevoLote();
    await refreshLiveData();
    render.prediction();
    $("lotAdminStatus").textContent=`Nuevo lote activo: ${lote.id_lote}.`;
  }catch(error){
    $("lotAdminStatus").textContent=`No se pudo iniciar el lote: ${error.message}`;
  }finally{
    button.disabled=false;
  }
}
async function resetProduction(){
  if(!window.confirm("Se eliminarán los registros de todos los lotes y los archivos de fotos. Esta acción no se puede deshacer. ¿Continuar?"))return;
  if(window.prompt("Para confirmar, escribe BORRAR:")!=="BORRAR")return;
  const button=$("resetProductionBtn");
  button.disabled=true;
  $("lotAdminStatus").textContent="Borrando registros y fotos…";
  try{
    const resultado=await E5Api.reiniciarProduccion();
    await refreshLiveData();
    render.prediction();
    const conteos=resultado.registros_eliminados;
    $("lotAdminStatus").textContent=`Reinicio completado: ${conteos.lote} lotes, ${conteos.fruta} mandarinas, ${conteos.lectura} lecturas y ${resultado.archivos_imagen_eliminados} archivos de imagen eliminados. Los análisis de la IA también se borraron.`;
  }catch(error){
    $("lotAdminStatus").textContent=`No se pudo completar el reinicio: ${error.message}`;
  }finally{
    button.disabled=false;
  }
}
const viewNames=["resumen","linea","produccion","calidad","trazabilidad","imagenes-e1","comunicaciones","alertas","sistema"];
function showView(focusHeading){
  const requested=location.hash.slice(1);
  const name=viewNames.includes(requested)?requested:"resumen";
  viewNames.forEach(view=>{
    const active=view===name;
    $("view-"+view).hidden=!active;
    const link=document.querySelector(`.primary-nav a[data-view="${view}"]`);
    if(active)link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  });
  document.title=`${name==="resumen"?"Resumen ejecutivo":$("title-"+name).textContent} · Estación 5`;
  if(name==="linea")requestAnimationFrame(marks);
  if(name==="trazabilidad")render.hist();
  if(name==="imagenes-e1")loadE1Images();
  if(name==="comunicaciones")loadCommunicationLogs();
  if(name==="alertas")render.alerts();
  if(focusHeading)$("title-"+name).focus();
}
addEventListener("hashchange",()=>showView(true));
if(!viewNames.includes(location.hash.slice(1)))history.replaceState(null,"","#resumen");
showView(false);
$("navToggle").addEventListener("click",()=>{
  const collapsed=$("appShell").classList.toggle("sidebar-collapsed");
  $("navToggle").setAttribute("aria-expanded",String(!collapsed));
  $("navToggle").setAttribute("aria-label",collapsed?"Expandir menú":"Contraer menú");
});
$("hist").addEventListener("click",event=>{
  const button=event.target.closest("[data-fruit-id]");
  if(button)render.openFruit(button.dataset.fruitId);
});
["alertStation","alertSeverity"].forEach(id=>$(id).addEventListener("change",()=>render.alerts()));
$("refreshE1Images").addEventListener("click",loadE1Images);
$("refreshCommunicationLogs").addEventListener("click",loadCommunicationLogs);
if(E5Api.mode==="api"){
  $("finishLotBtn").addEventListener("click",finishLot);
  $("startLotBtn").addEventListener("click",startNewLot);
  $("resetProductionBtn").addEventListener("click",resetProduction);
}else{
  $("lotManagement").hidden=true;
}

/* ---------- avisos en tiempo real (Línea y estaciones) ----------
   Cada alerta nueva entra arriba, queda unos segundos (las críticas, más) y se desvanece. Al abrir el
   dashboard solo se muestran las que llegaron hace menos de lo que dura un aviso, para no inundar la
   pantalla con las antiguas. Funciona igual en vivo (S.alerts viene de la API) y en ?sim=1. */
const FEED_MS={info:12000,alerta:20000,falla:40000};
const FEED_MAX=6,FEED_FADE_MS=600;
const feed={seen:null};
const feedKey=a=>a.id!=null?`id:${a.id}`:`${a.t}|${a.st}|${a.msg}|${a.ref||""}`;
function feedEmpty(){$("feedEmpty").hidden=Boolean($("liveFeed").querySelector(".feed-item:not(.saliendo)"))}
function feedHide(item){
  if(item.classList.contains("saliendo"))return;
  clearTimeout(item.feedTimer);
  item.classList.add("saliendo");
  setTimeout(()=>{item.remove();feedEmpty()},FEED_FADE_MS);
}
function feedShow(a){
  const label=a.sev==="falla"?"Falla":a.sev==="info"?"Informativa":"Atención";
  const dur=FEED_MS[a.sev]||FEED_MS.alerta;
  const item=document.createElement("li");
  item.className=`feed-item ${a.sev}`;
  item.style.setProperty("--dur",`${dur}ms`);
  item.innerHTML=`<span class="msg"><span class="sev-label">${label}</span>${esc(a.msg.charAt(0).toUpperCase()+a.msg.slice(1))}</span>`+
    `<span class="who">${esc(a.st)} (${esc((NAMES[a.st]||"").toLowerCase())})${a.ref?" · "+esc(a.ref):""} · ${hhmmss(a.t)}</span>`;
  $("liveFeed").prepend(item);
  item.feedTimer=setTimeout(()=>feedHide(item),dur);
  [...$("liveFeed").querySelectorAll(".feed-item:not(.saliendo)")].slice(FEED_MAX).forEach(feedHide);
  feedEmpty();
}
function feedCheck(){
  const now=Date.now(),actuales=new Set(),nuevos=[];
  S.alerts.forEach(a=>{
    const key=feedKey(a);actuales.add(key);
    if(feed.seen?!feed.seen.has(key):now-a.t<(FEED_MS[a.sev]||FEED_MS.alerta))nuevos.push(a);
  });
  // Solo se recuerdan las alertas que siguen en la lista: el conjunto no crece sin límite
  feed.seen=actuales;
  nuevos.sort((a,b)=>a.t-b.t).forEach(feedShow);
}
setInterval(feedCheck,1000);

/* ---------- controles de simulación ---------- */
function failBelt(){if(!S.running)return;const ph=S.ph;const at=ph.t==="proc"?"E"+(ph.k+1):ph.t==="move"&&ph.to!=="exit"?"E"+(ph.to+1):"E4";
  detener();sim.e6send("falla_mecanica",true);S.running=false;
  sim.addAlert("falla","E6",`Falla mecánica en el tramo de ${at}. Cinta detenida`,S.m&&S.m.id);
  $("stopmsg").textContent=`E6 detectó una falla mecánica en el tramo de ${at}. Revise la cinta y luego reanude.`;
  $("bFail").textContent="Reanudar cinta";render.all();$("resumeBtn").focus()}
function resume(){if(S.running)return;sim.e6send("normal",false);S.running=true;
  sim.addAlert("info","E6","Cinta reanudada");$("bFail").textContent="Simular falla de cinta";render.all();programar()}

/* ---------- arranque ---------- */
if(liveMode){
  S.running=false;
  $("bFail").disabled=true;
  $("resumeBtn").hidden=true;
  render.gnow();render.cards();render.summary();render.top();render.health();
  refreshLiveData();
  E5Api.escucharCambios(avisoCambio,activo=>{S.enVivo=activo;render.top()})
}else{
  $("bFail").onclick=()=>S.running?failBelt():resume();
  $("resumeBtn").onclick=resume;
  $("bE3").onclick=e=>{S.e3cut=!S.e3cut;e.target.setAttribute("aria-pressed",S.e3cut);e.target.textContent=S.e3cut?"Restablecer señal de E3":"Cortar señal de E3";render.all()};
  $("bLow").onclick=e=>{S.lowconf=!S.lowconf;e.target.setAttribute("aria-pressed",S.lowconf);e.target.textContent=S.lowconf?"Normalizar confianza de E2":"Bajar confianza de E2"};
  setInterval(()=>{if(S.running&&!S.moving&&Date.now()-S.last.E6.t>20e3)sim.e6send("normal",false)},1000);
  setInterval(()=>{render.cards();render.gnow();render.top();render.summary();sim.pasoPi();render.health()},1000);
  setInterval(()=>render.kpis(),5000);
  sim.pasoPi();render.all();render.health();marks();startFruit()
}
setInterval(()=>{
  if(location.hash==="#imagenes-e1")loadE1Images();
  if(location.hash==="#comunicaciones")loadCommunicationLogs();
},15000);
addEventListener("resize",marks);
addEventListener("orientacion",()=>{render.hist();requestAnimationFrame(marks)});
/* Si cambia el tamaño de la fila de la cinta o de una tarjeta por otra causa, se vuelve a medir. */
if(window.ResizeObserver){const ro=new ResizeObserver(()=>marks());ro.observe(beltrow);for(let k=1;k<=4;k++)ro.observe($("c-E"+k))}
render.prediction();
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(marks);
try{navigator.wakeLock&&navigator.wakeLock.request("screen").catch(()=>{})}catch(e){}
})();
