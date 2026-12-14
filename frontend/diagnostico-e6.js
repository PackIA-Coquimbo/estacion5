/* Panel "Estación 6 · Arduino UNO" de Sistema y diagnóstico.
 *
 * Muestra el latido (heartbeat HB v1) que el Arduino de la cinta envía cada 1 s por USB y que el lector
 * de la Pi reenvía a E5 (POST /api/v1/diagnostico/e6). Separado del panel de la Raspberry Pi.
 *
 * Datos (por E5Api):
 *   getDiagnosticoE6()      -> { conexion, salud, ultimo_latido_en, segundos_desde_latido, latidos_perdidos,
 *                                reinicios, hb:{ estado, motor, pwm, buzzer, ldr, ambiente, margen, haz, frutas,
 *                                alarmas, t_estado_s, vcc_mv, ram_libre, salud, uptime_s, seq }, eventos:[...] }
 *   getHistorialE6(minutos) -> { ambiente, margen, resolucion_s, puntos:[{ t, ldr, haz, vcc_mv, estado, salud }] }
 *
 * Consulta cada 2 s mientras la vista #sistema está abierta (E6 pide marcar "Sin conexión" a los 3 s sin latido)
 * y cada 15 s en las demás vistas. En ?sim=1 genera latidos simulados con la misma lógica de la cinta.
 */
(()=>{
"use strict";
const $=id=>document.getElementById(id);
if(!$("e6Diag")||!window.E5Api)return;

const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const num=n=>Number(n).toLocaleString("es-CL");
const hhmmss=d=>new Date(d).toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false});
const duracion=s=>{s=Math.max(0,Math.round(s));const h=Math.floor(s/3600),m=Math.floor(s%3600/60);
  return h?`${h} h ${m} min`:m?`${m} min ${s%60} s`:`${s} s`};
const light=c=>`<span class="light ${c}"></span>`;

const CONEXION={
  conectado:"Conectada",
  sin_heartbeat:"Sin latidos del Arduino",
  puerto_no_encontrado:"Arduino no encontrado por USB",
  puerto_ocupado:"Puerto USB ocupado por otro programa",
  lector_sin_datos:"El lector de la Pi no envía datos",
  sin_datos:"Sin datos todavía"
};
const AYUDA={
  sin_heartbeat:"Revisar el cable USB y que el Arduino esté encendido.",
  puerto_no_encontrado:"Conectar el Arduino al USB de la Pi.",
  puerto_ocupado:"Cerrar el Monitor Serie del IDE de Arduino u otro lector.",
  lector_sin_datos:"Revisar el servicio: sudo systemctl status packia-lector-e6",
  sin_datos:"El lector aún no envía. Revisar que el servicio packia-lector-e6 esté activo."
};
const ESTADO={ESPERANDO_LUZ:"Esperando el haz de luz",AVANZANDO:"Cinta en movimiento",PARADA:"Fruta detectada, pausa de 5 s",
  REANUDANDO:"Reanudando, esperando la luz",ALARMA:"Haz bloqueado, motor detenido"};
const SALUD={OK:["ok","Salud OK"],ALERTA:["alerta","Salud en ALERTA"],FALLA:["falla","Salud en FALLA"]};

/* ---------- datos simulados (?sim=1) ---------- */
function crearSimulador(){
  const inicio=Date.now(),serie=[],eventos=[{tipo:"reconexion",nivel:"info",mensaje:"Arduino de E6 conectado (simulación)",creado_en:new Date().toISOString()}];
  let seq=0,estado="AVANZANDO",tEstado=Date.now(),frutas=0,alarmas=0,ultimoSalud="OK";
  const ambiente=310,margen=237;
  function paso(){
    const ahora=Date.now(),enEstado=(ahora-tEstado)/1000;
    // La falla de la demostración ("Simular falla de cinta") deja el haz bloqueado
    const fallaDemo=$("bFail")&&$("bFail").textContent.includes("Reanudar");
    let nuevo=estado;
    if(fallaDemo)nuevo="ALARMA";
    else if(estado==="ALARMA")nuevo="AVANZANDO";
    else if(estado==="AVANZANDO"&&enEstado>8+Math.random()*4)nuevo="PARADA";
    else if(estado==="PARADA"&&enEstado>=5)nuevo="REANUDANDO";
    else if(estado==="REANUDANDO"&&enEstado>=.6)nuevo="AVANZANDO";
    if(nuevo!==estado){estado=nuevo;tEstado=ahora;if(estado==="PARADA")frutas++;if(estado==="ALARMA")alarmas++}
    const haz=estado==="AVANZANDO";
    const ldr=Math.round(haz?620+Math.random()*25:ambiente+40+Math.random()*30);
    const vcc=Math.round(4990+Math.random()*40),ram=1480;
    const salud=estado==="ALARMA"?"FALLA":"OK";
    if(salud!==ultimoSalud){
      eventos.unshift({tipo:"salud",nivel:salud==="FALLA"?"falla":"info",
        mensaje:salud==="FALLA"?"Salud de E6 en FALLA: haz bloqueado, motor detenido y buzzer activo":"Salud de E6 normal",
        creado_en:new Date().toISOString()});
      eventos.length=Math.min(eventos.length,10);ultimoSalud=salud;
    }
    seq++;
    const hb={version:1,seq,uptime_s:Math.round((ahora-inicio)/1000)+3600,estado,motor:estado==="AVANZANDO"||estado==="REANUDANDO",
      pwm:estado==="AVANZANDO"||estado==="REANUDANDO"?200:0,buzzer:estado==="ALARMA",ldr,ambiente,margen,haz,frutas,alarmas,
      t_estado_s:Math.floor((ahora-tEstado)/1000),vcc_mv:vcc,ram_libre:ram,salud};
    serie.push({t:new Date(ahora).toISOString(),ldr,haz,vcc_mv:vcc,estado,salud});
    if(serie.length>600)serie.shift();
    return hb;
  }
  let hb=paso();setInterval(()=>{hb=paso()},1000);
  return{
    estado:()=>Promise.resolve({conexion:"conectado",salud:hb.salud,ultimo_latido_en:new Date().toISOString(),
      segundos_desde_latido:0.4,latidos_perdidos:0,reinicios:0,hb,eventos:eventos.slice()}),
    historial:()=>Promise.resolve({ambiente,margen,resolucion_s:1,puntos:serie.slice()})
  };
}

const fuente=E5Api.sim?crearSimulador():{estado:()=>E5Api.getDiagnosticoE6(),historial:()=>E5Api.getHistorialE6(10)};

/* ---------- dibujo ---------- */
function pintarEstado(d){
  const hb=d.hb,conectado=d.conexion==="conectado";
  const [clase,textoSalud]=conectado&&hb?SALUD[hb.salud]||["off",hb.salud]:["off","Sin conexión"];
  const panel=$("e6Diag");
  panel.dataset.salud=conectado?clase:"sinconexion";
  panel.classList.toggle("stale",!conectado);
  $("e6DiagLatido").textContent=d.ultimo_latido_en
    ?`Último latido ${hhmmss(d.ultimo_latido_en)}${d.segundos_desde_latido!=null?` · hace ${Math.round(d.segundos_desde_latido)} s`:""}`
    :"Sin latidos recibidos";
  $("e6DiagStatus").innerHTML=
    `<div class="e6d-main">${light(clase)}<b>${esc(conectado?textoSalud:CONEXION[d.conexion]||d.conexion)}</b></div>`+
    `<div class="e6d-sub">${conectado
      ?esc(`${CONEXION.conectado} por USB · ${hb?ESTADO[hb.estado]||hb.estado:""}`)
      :esc(AYUDA[d.conexion]||"")+(hb?" Los valores de abajo son los últimos conocidos.":"")}</div>`;

  if(!hb){
    $("e6DiagComp").innerHTML="<div><span>Componentes</span><b>Esperando el primer latido</b></div>";
    $("e6DiagCounts").innerHTML="";
    return;
  }
  const vccOk=hb.vcc_mv>=4500&&hb.vcc_mv<=5500,ramOk=hb.ram_libre>=200;
  const pwm=Math.round(hb.pwm/255*100);
  const filas=[
    ["Estado",`${esc(ESTADO[hb.estado]||hb.estado)} · ${duracion(hb.t_estado_s)}`,hb.estado==="ALARMA"?"falla":"ok"],
    ["Motor (orden)",hb.motor?`En marcha · ${pwm} %`:"Detenido",hb.motor?"ok":"off"],
    ["Sensor LDR",`${num(hb.ldr)} / 1023 · haz ${hb.haz?"libre":"cortado"}`,hb.estado==="ALARMA"?"falla":hb.haz?"ok":"off"],
    ["Buzzer",hb.buzzer?"Sonando":"En silencio",hb.buzzer?"falla":"ok"],
    ["Alimentación",`${(hb.vcc_mv/1000).toFixed(2).replace(".",",")} V`,vccOk?"ok":"alerta"],
    ["Memoria",`${num(hb.ram_libre)} B libres`,ramOk?"ok":"alerta"],
    ["Enlace USB",`${num(d.latidos_perdidos||0)} perdidos · ${num(d.reinicios||0)} reinicios`,conectado?"ok":"falla"],
    ["Encendido hace",duracion(hb.uptime_s),"ok"]
  ];
  $("e6DiagComp").innerHTML=filas.map(([k,v,c])=>`<div><span>${k}</span><b>${light(conectado?c:"off")}${v}</b></div>`).join("");
  $("e6DiagCounts").innerHTML=
    `<div><b>${num(hb.frutas)}</b><span>frutas detectadas</span></div>`+
    `<div><b>${num(hb.alarmas)}</b><span>alarmas</span></div>`+
    `<div><b>${num(hb.ambiente)}</b><span>luz ambiente (calibración)</span></div>`+
    `<div><b>±${num(hb.margen)}</b><span>margen del haz</span></div>`;
}

function pintarEventos(eventos){
  const lista=$("e6DiagEvents");
  lista.innerHTML=eventos&&eventos.length
    ?eventos.map(e=>`<li class="${e.nivel==="falla"?"falla":e.nivel==="info"?"info":""}"><span class="sev-label">${hhmmss(e.creado_en)}</span><span>${esc(e.mensaje)}</span></li>`).join("")
    :`<li class="info"><span class="sev-label">—</span><span>Sin eventos registrados</span></li>`;
}

function pintarGrafico(h){
  const svg=$("e6DiagChart"),W=600,H=150,P=4;
  const puntos=(h&&h.puntos||[]).filter(p=>p.ldr!=null);
  // En ?mock=1 los ejemplos tienen fecha fija: la ventana termina en el último punto
  const fin=E5Api.mode==="mock"&&puntos.length?new Date(puntos[puntos.length-1].t).getTime():Date.now(),ini=fin-10*60e3;
  const x=t=>P+(W-2*P)*Math.min(1,Math.max(0,(t-ini)/(fin-ini)));
  const y=v=>H-P-(H-2*P)*v/1023;
  let banda="",ambiente="";
  if(h&&h.ambiente!=null&&h.margen!=null){
    const a=Math.max(0,h.ambiente-h.margen),b=Math.min(1023,h.ambiente+h.margen);
    banda=`<rect class="e6d-band" x="${P}" y="${y(b)}" width="${W-2*P}" height="${y(a)-y(b)}"><title>Sin haz: luz dentro de ambiente ± margen</title></rect>`;
    ambiente=`<line class="e6d-amb" x1="${P}" x2="${W-P}" y1="${y(h.ambiente)}" y2="${y(h.ambiente)}"/>`;
  }
  // Se corta la línea donde faltan latidos (más de 2,5 s entre puntos)
  let path="",prev=0;
  puntos.forEach(p=>{const t=new Date(p.t).getTime();if(t<ini)return;
    path+=`${!prev||t-prev>2500?"M":"L"}${x(t).toFixed(1)},${y(p.ldr).toFixed(1)}`;prev=t});
  svg.innerHTML=`${banda}${ambiente}<path class="e6d-ldr" d="${path}"/>`;
  const ultimo=puntos[puntos.length-1];
  $("e6DiagChartNote").textContent=puntos.length
    ?`Sensor LDR, últimos 10 minutos. Banda gris: sin haz (luz ambiente ± margen). Último valor ${num(ultimo.ldr)}.`
    :"Sin lecturas del sensor en los últimos 10 minutos.";
}

function pintarError(error){
  $("e6Diag").dataset.salud="sinconexion";
  $("e6DiagLatido").textContent="Sin respuesta de E5";
  $("e6DiagStatus").innerHTML=`<div class="e6d-main">${light("off")}<b>No se pudo consultar el diagnóstico</b></div><div class="e6d-sub">${esc(error.message)}</div>`;
}

/* ---------- ciclo de consulta ---------- */
let timer=0,ocupado=false,ultimoHistorial=0;
async function actualizar(){
  if(ocupado)return;ocupado=true;
  const visible=location.hash==="#sistema";
  try{
    const d=await fuente.estado();
    pintarEstado(d);pintarEventos(d.eventos);
    if(visible&&Date.now()-ultimoHistorial>=4000){
      ultimoHistorial=Date.now();
      pintarGrafico(await fuente.historial());
    }
  }catch(error){pintarError(error)}
  finally{
    ocupado=false;clearTimeout(timer);
    timer=setTimeout(actualizar,location.hash==="#sistema"?2000:15000);
  }
}
addEventListener("hashchange",()=>{if(location.hash==="#sistema"){ultimoHistorial=0;actualizar()}});
actualizar();
})();
