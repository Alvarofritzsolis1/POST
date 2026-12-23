"use strict";
const urls = {
  clave:"https://claveunica.gob.cl/",
  tribut:"https://www2.sii.cl/admin-cntr/noauthz/obtener-clave-tributaria",
  empresa:"https://www.registrodeempresasysociedades.cl/Constituir/Default.aspx",
  firma:"https://www.registrodeempresasysociedades.cl/FirmaElectronicaAvanzadaDetalle.aspx?id=3",
  notario:"https://www.registrodeempresasysociedades.cl/AyudaTarifasNotariasles.aspx",
  estatuto:"https://www.registrodeempresasysociedades.cl/ObtenerCertificadosHome2.aspx",
  domicilio:"https://www.sii.cl/preguntas_frecuentes/rut_inicio_actividades/001_105_0136.htm",
  patente:"https://www.registrodeempresasysociedades.cl/Patentes/",
  utm:"https://www.sii.cl/valores_y_fechas/utm/utm2026.htm",
  sii:"https://www2.sii.cl/inicio-de-actividades/",
  giro:"https://www.sii.cl/ayudas/ayudas_por_servicios/1956-codigos-1959.html",
  inicio:"https://www.sii.cl/servicios_online/1125-4370.html",
  verifica:"https://www.sii.cl/servicios_online/1039-4671.html",
  factura:"https://www.sii.cl/servicios_online/1039-1183.html",
  certificado:"https://www.sii.cl/factura_electronica/certificado_digital.htm",
  precio:"https://www.ecertla.com/",
  achs:"https://www.achs.cl/adhesion-empresa?tipoAdhesion=Empresa",
  achsi:"https://www.achs.cl/adhesion-trabajador-independiente",
  isli:"https://www.isl.gob.cl/independiente-voluntario/",
  islem:"https://www.isl.gob.cl/preguntas-frecuentes/como-me-adhiero-al-instituto-de-seguridad-laboral/",
  tasa:"https://www.isl.gob.cl/cotizaciones/",
  dt:"https://midt.dirtrab.cl/",
  f30:"https://www.dt.gob.cl/portal/1628/w3-article-118004.html",
  f301:"https://www.chileatiende.gob.cl/fichas/1366/1/pdf",
  contrato:"https://www.dt.gob.cl/portal/1626/w3-article-121013.html",
  representante:"https://www.dt.gob.cl/portal/1628/w3-article-116470.html",
  previred:"https://www.previred.com/",
  prevencion:"https://www.isl.gob.cl/decreto-44/",
  matriz:"https://www.isl.gob.cl/wp-content/uploads/2025/01/Art.-7-Matriz-de-Indentificacion-de-Peligros-y-Evaluacion-de-Riesgos.zip",
  programa:"https://www.isl.gob.cl/wp-content/uploads/2025/01/Art.-8-Programa-de-Trabajo-en-Prevencion-de-Riesgos-Laborales.zip",
  reglamento:"https://www.isl.gob.cl/wp-content/uploads/2025/05/Reglamento-Interno-de-Higiene-y-Seguridad-2025.docx",
  registro:"https://www.dt.gob.cl/portal/1626/w3-article-123555.html",
  seremi:"https://saludresponde.minsal.cl/oficinas-de-atencion-a-usuarios-seremi-de-salud/",
  capacitacion:"https://www.isl.gob.cl/beneficios/campus-prevencion-capacitacion-en-linea-gratuita/"
};
const key = "galant-contratista-publico-v1";
const defaults = () => ({person:"personal",team:"solo",address:"unknown",done:{},costs:{},review:""});
let state = defaults(), canSave = true;
const profiles={person:["personal","company","existing"],team:["solo","staff"],address:["unknown","own","rent","loan"]};
const validDate=x=>typeof x==="string" && /^\d{4}-\d{2}-\d{2}$/.test(x) && !Number.isNaN(Date.parse(x)) && new Date(x).toISOString().slice(0,10)===x;
const knownTasks=new Set(["clave","tribut","empresa-company","empresa-existing","domicilio","patente","sii","factura","seguro-solo","seguro-staff","f30-solo","f30-staff","contrato","matriz","reglamento","seguridad-staff","seguridad-solo","acuerdo","carpeta","autorizado"]);
const knownCosts=new Set(["firma","dom","pat","cert","epp","seguro","sueldos","otros"]);
function clean(raw){
 const out=defaults();
 if(!raw || typeof raw!=="object" || Array.isArray(raw))return out;
 for(const [k,values] of Object.entries(profiles))if(values.includes(raw[k]))out[k]=raw[k];
 for(const [k,v] of Object.entries(raw.done||{}))if(knownTasks.has(k)&&v===true)out.done[k]=true;
 for(const [k,v] of Object.entries(raw.costs||{}))if(knownCosts.has(k)&&typeof v==="string"&&/^\d{0,12}$/.test(v))out.costs[k]=v;
 if(validDate(raw.review))out.review=raw.review;
 return out;
}
try {state=clean(JSON.parse(localStorage.getItem(key)||"null"));}catch {canSave=false;}
const $ = id => document.getElementById(id);
const save = () => {
  try {localStorage.setItem(key,JSON.stringify(state));}
  catch {canSave=false;}
  $("storage-note").textContent=canSave?"Tu avance se guarda en este navegador. No se envía a GALANT.":"El navegador no permite guardar tu avance. Imprime la guía antes de cerrar.";
};
const step = (id,title,price,body,links,tasks,index) => ({id,title,price,body,links,tasks,index});
const task = (id,text) => ({id,text});
function route() {
 const company = state.person==="company", existing = state.person==="existing", staff=state.team==="staff";
 const addressText={unknown:"Primero define qué dirección usarás y consulta qué respaldo te corresponde.",own:"Si es propio, prepara escritura o dominio vigente.",rent:"Si arriendas, prepara el contrato y confirma las formalidades que exige el SII.",loan:"Si te lo prestaron, prepara la autorización del propietario y confirma sus formalidades con el SII."}[state.address];
 return [
  step("claves","Prepara tus claves","Gratis",["Necesitas tu cédula y correo. Solicita el código de ClaveÚnica al Registro Civil, por videollamada o en oficina, actívalo en el portal y crea tu clave.","Solicita tu Clave Tributaria en el SII con el RUT que corresponda. Nunca compartas tus contraseñas."],[["Activar ClaveÚnica","clave"],["Obtener Clave Tributaria","tribut"]],[task("clave","Tengo ClaveÚnica activa"),task("tribut","Tengo acceso al SII")],"0"),
  step("empresa",existing?"Reúne los documentos de tu empresa":"Crea tu empresa",company?"Formulario $0 · firma aparte":existing?"Certificados del Registro":"No aplica",company?["Entra a Tu Empresa en un Día. Una EIRL tiene un titular; una SpA admite uno o más accionistas. Elige según tu situación.","Completa nombre, domicilio, actividad, aportes y representante. Revisa y firma con firma electrónica avanzada o en notaría. Al finalizar, descarga el RUT y el Estatuto Actualizado."]:existing?["Si tu empresa ya existe, revisa que sus datos y actividad estén actualizados. Si fue constituida por Tu Empresa en un Día, descarga Estatuto Actualizado y los certificados que te pidan."]:["Con tu propio RUT puedes comenzar como persona natural y también contratar trabajadores. No necesitas crear una sociedad."],company?[["Crear empresa","empresa"],["Comparar firmas","firma"],["Precios de notaría","notario"],["Descargar certificados","estatuto"]]:existing?[["Certificados del Registro","estatuto"]]:[],company||existing?[task("empresa-"+state.person,"Tengo el RUT y los documentos vigentes de la empresa")]:[],"1"),
  step("domicilio","Acredita tu domicilio","Variable",["Reúne dirección completa y rol de avalúo. Si el lugar es ajeno, pide el RUT del propietario y el respaldo de su autorización.",addressText,"Antes de arrendar, pregunta en la municipalidad por uso de suelo y patente. Una vez iniciado el negocio, tramita la patente si corresponde."],[["Requisitos del SII","domicilio"],["Solicitar patente municipal","patente"],["Consultar UTM","utm"]],[task("domicilio","Reuní el respaldo de mi dirección"),task("patente","Confirmé qué patente o permisos me corresponden")],"2"),
  step("sii","Inicia actividades en el SII","Gratis",["Selecciona tu RUT o el de tu empresa, declara la fecha real de inicio, giro (el trabajo que haces), dirección y correo. Adjunta los documentos solicitados.","Para un negocio de construcción, revisa la primera categoría y confirma el régimen aplicable. El plazo general termina al final del segundo mes siguiente al inicio.","Guarda el certificado cuando el trámite esté aceptado."],[["Iniciar actividades","sii"],["Buscar giro","giro"],["Descargar certificado","inicio"]],[task("sii","Tengo el inicio de actividades")],"3"),
  step("factura","Prepara tu primera factura","Sistema SII $0 · certificado aparte",["Si emitirás por primera vez facturas con derecho a crédito fiscal, solicita la verificación de actividad y presenta los respaldos que indique el SII.","Consigue un certificado digital compatible e inscríbete en el sistema. Un ejemplo de trabajo afecto: $100.000 netos + IVA de 19% = $119.000. Confirma el precio y documento de cobro con el cliente."],[["Verificar actividad","verifica"],["Sistema de facturación SII","factura"],["Certificado digital","certificado"]],[task("factura","Confirmé que puedo emitir el documento para cobrar")],"3+"),
  step("seguro","Confirma tu seguro laboral","Cotización mensual según tasa",staff?["Afíliate como empresa a tu organismo administrador. En ACHS, completa la solicitud de empresa; si corresponde ISL, declara y paga seleccionando ISL.","Pide el certificado y tasa de cotización. Si también trabajas en terreno como dueño, verifica tu propia cobertura.","Ejemplo hipotético: con $1.000.000 imponibles y tasa total 2,63%, serían $26.300 mensuales de seguro laboral. El resto de cotizaciones va aparte."]:["Si emites honorarios, confirma si tu última Operación Renta te dio cobertura y hasta cuándo.","Si eres independiente voluntario, verifica requisitos, inscríbete y mantén al día salud, pensión y seguro laboral. Pide tu comprobante y fecha de cobertura."],staff?[["Afiliar empresa ACHS","achs"],["Afiliar empresa ISL","islem"],["Consultar tasas","tasa"]]:[["ACHS independiente","achsi"],["ISL independiente","isli"]],[task("seguro-"+state.team,"Tengo comprobante, tasa y fecha de cobertura")],"4"),
  step("f30","Revisa el F30 y la declaración","En línea $0",staff?["Entra a Mi DT con ClaveÚnica. Elige Empleador y luego Certificados laborales y previsionales. Descarga el F30, que informa multas y deudas previsionales.","Si la obra solicita F30-1, acredita las obligaciones laborales y previsionales del período. Confirma la vigencia y el RUT." ]:["El F30 está dirigido a empleadores. Si trabajas sin personal, consulta a la obra antes de intentar conseguirlo.","Pide el formato de declaración jurada para independientes y confirma si requieren además un F30 u otro respaldo."],staff?[["Abrir Mi DT","dt"],["Cómo obtener F30","f30"],["Ficha F30-1","f301"]]:[["Consultar F30 en DT","f30"]],[task("f30-"+state.team,staff?"Tengo el certificado que exige la obra":"Confirmé qué declaración o certificado debo entregar")],"5"),
  step("contratos","Contrata a tus trabajadores",staff?"Registro online $0":"No aplica",staff?["Firma el contrato y entrega copia a cada persona. Plazo general para escriturar: 15 días desde el ingreso, o 5 días si es por obra, trabajo determinado o menos de 30 días.","Registra cada contrato en Mi DT dentro de los 15 días hábiles siguientes a su celebración. Guarda el comprobante; cada mes paga sueldos y cotizaciones."]:["Si no tienes personal, puedes continuar directamente a la preparación de seguridad."],staff?[["Registrar contrato","contrato"],["Habilitar representante","representante"],["Pagar cotizaciones","previred"]]:[],staff?[task("contrato","Firmé y registré los contratos")]:[],"6"),
  step("seguridad","Prepara tu carpeta de seguridad","Formatos gratuitos",staff?["Pide apoyo a la mutualidad o ISL. Haz la matriz de riesgos y un programa de medidas, responsables y plazos.","Comunica el reglamento interno al personal con 30 días de anticipación a la vigencia. Regístralo en DT y SEREMI; confirma los plazos y estructuras preventivas según el tamaño de tu equipo.","Explica los riesgos y procedimientos antes de trabajar. Entrega los EPP necesarios gratis, enseña su uso, guarda registros y coordina la inducción de la obra."]:["Aunque trabajes solo, revisa los riesgos de tus tareas, equipo de protección, inducción y plan de emergencia. Pregunta qué documentación preventiva exige tu obra."],staff?[["Formatos oficiales ISL","prevencion"],["Matriz de riesgos","matriz"],["Programa preventivo","programa"],["Reglamento (Word)","reglamento"],["Registro DT","registro"],["SEREMI","seremi"],["Capacitación","capacitacion"]]:[["Orientación preventiva ISL","prevencion"],["Capacitación","capacitacion"]],staff?[task("matriz","Preparé la matriz y el programa"),task("reglamento","Preparé y registré el reglamento y los respaldos que corresponden"),task("seguridad-staff","Expliqué riesgos; verifiqué EPP e inducción")]:[task("seguridad-solo","Confirmé riesgos, EPP, inducción y requisitos de la faena")],"7")
 ];
}
const finalTasks=[task("acuerdo","Acordé por escrito el trabajo, precio, materiales y forma de pago."),task("carpeta","Envié la carpeta solicitada y resolví las observaciones."),task("autorizado","El encargado de la obra confirmó que puedo ingresar.")];
function costs(){return [
 {id:"firma",name:"Creación de empresa y firma",hint:"Formulario gratuito; FEA $536–$1.000 por firma. Notaría 0,26 UF por acto ante un mismo notario (aprox. $10.820), más documentos si procede.",estimate:1000,show:state.person==="company"},
 {id:"dom",name:"Domicilio y notaría",hint:"Variable. Dominio vigente en Santiago desde $4.600 si se solicita.",initial:"",show:true},
 {id:"pat",name:"Patente municipal",hint:"Mínimo general 1 UTM anual si aplica ($72.802 en diciembre de 2026).",estimate:72802,show:true},
 {id:"cert",name:"Certificado digital para facturar",hint:"Ejemplo eCert, un año $19.028 con IVA.",estimate:19028,show:true},
 {id:"epp",name:"Equipos, capacitación y asesoría",hint:"Cotiza según tu actividad. Los formatos del ISL son gratuitos.",initial:"",show:true},
 {id:"seguro",name:"Seguro laboral mensual",hint:"Usa tu cobertura y tasa asignada.",initial:"",monthly:true,show:true},
 {id:"sueldos",name:"Sueldos y otras cotizaciones mensuales",hint:"Calcula según los contratos de tu equipo.",initial:"",monthly:true,show:state.team==="staff"},
 {id:"otros",name:"Otros gastos iniciales",hint:"Incluye trámites presenciales si los eliges. F30 y F30-1 en oficina: $2.500 cada uno.",initial:"",show:true}
 ].filter(c=>c.show);}
function el(tag,cls,text){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;}
const opened = new Set();
function openStep(id,focus = false){
 opened.add(id);const root=$("step-"+id);if(!root)return;
 const b=root.querySelector("button");const body=root.querySelector(".step-body");b.setAttribute("aria-expanded","true");body.hidden=false;root.querySelector(".chevron").textContent="−";
 if(focus){root.scrollIntoView({block:"start"});b.focus({preventScroll:true});}
}
function checkbox(t){
 const l=el("label","task"), i=document.createElement("input");i.type="checkbox";i.checked=Boolean(state.done[t.id]);i.dataset.task=t.id;i.addEventListener("change",()=>{state.done[t.id]=i.checked; if(!i.checked&&!["autorizado"].includes(t.id)){delete state.done.autorizado; const auth=document.querySelector('[data-task="autorizado"]');if(auth)auth.checked=false;}save();progress();});l.append(i,el("span","",t.text));return l;
}
function render(){
 $("steps").replaceChildren();
 route().forEach(s=>{
  const root=el("article","step");root.id="step-"+s.id;const h=el("button","step-head");h.type="button";h.setAttribute("aria-expanded","false");h.setAttribute("aria-controls","body-"+s.id);
  const index=el("span","step-index",s.index),label=el("span","label");label.append(el("strong","",s.title),el("span","",s.price));label.lastChild.style.cssText="display:block;color:#53647a;font-size:13px;margin-top:2px";
  const status=el("span","status"), ch=el("span","chevron","+");ch.setAttribute("aria-hidden","true");h.append(index,label,status,ch);
  const body=el("div","step-body");body.id="body-"+s.id;body.hidden=true;
  s.body.forEach((p,i)=>body.append(el("p","",(s.body.length>1?(i+1)+". ":"")+p)));
  if(s.links.length){const links=el("div","links");s.links.forEach(([t,k],i)=>{const a=el("a","button "+(i===0?"primary":"secondary"),t);a.href=urls[k];a.target="_blank";a.rel="noopener noreferrer";a.setAttribute("aria-label",t+" (abre otra pestaña)");links.append(a);});body.append(links);}
  s.tasks.forEach(t=>body.append(checkbox(t)));
  h.addEventListener("click",()=>{if(body.hidden)openStep(s.id);else{opened.delete(s.id);body.hidden=true;h.setAttribute("aria-expanded","false");ch.textContent="+";}});
  root.append(h,body);$("steps").append(root);if(opened.has(s.id))openStep(s.id);
 });
 $("checklist").replaceChildren(...finalTasks.map(checkbox));
 $("cost-rows").replaceChildren();
 costs().forEach(c=>{
  const row=el("div","cost-row");const info=el("span");info.append(el("strong","",c.name),el("small","",c.hint));
  const input=document.createElement("input");input.type="text";input.inputMode="numeric";input.maxLength=12;input.placeholder="Sin definir";input.setAttribute("aria-label",c.name+" en pesos");input.value=state.costs[c.id]||"";
  input.addEventListener("input",()=>{input.value=input.value.replace(/[^0-9]/g,"").slice(0,12);state.costs[c.id]=input.value;save();total();});const controls=el("div","cost-controls");controls.append(input);
  if(c.estimate!==undefined){const use=el("button","text-button",(c.id==="firma"?"Ejemplo una firma: ":c.id==="pat"?"Usar mínimo anual: ":"Usar referencia: ")+money(c.estimate));use.type="button";use.addEventListener("click",()=>{input.value=String(c.estimate);input.dispatchEvent(new Event("input"));});controls.append(use);}
  row.append(info,controls);$("cost-rows").append(row);
 });
 total();progress();
}
function progress(){
 const steps=route(), tasks=steps.flatMap(s=>s.tasks), all=[...tasks,...finalTasks];const done=all.filter(t=>state.done[t.id]).length;const pct=Math.round(100*done/all.length);
 $("percent").textContent=pct+"%";$("progress").value=pct;$("progress-count").textContent=done+" de "+all.length;
 steps.forEach(s=>{const root=$("step-"+s.id);if(!root)return;const complete=s.tasks.length>0&&s.tasks.every(t=>state.done[t.id]);const status=root.querySelector(".status");status.textContent=!s.tasks.length?"No aplica":complete?"Listo":"Pendiente";status.className="status"+(!s.tasks.length?" skip":complete?" complete":"");root.querySelector(".step-index").classList.toggle("done",complete);});
 let next=steps.find(s=>s.tasks.some(t=>!state.done[t.id]));
 $("progress-note").textContent=next?"Te falta: "+next.title:done===all.length?"Marcaste todas las tareas.": "Revisa la lista final de ingreso.";
 $("resume").textContent=next?"Continuar mi ruta":"Ir a mi lista final";
 const nextTask=next?next.tasks.find(t=>!state.done[t.id]):finalTasks.find(t=>!state.done[t.id]);
 $("next-title").textContent=next?next.title:nextTask?"Prepara tu ingreso a obra":"¡Completaste tu lista!";
 $("next-task").textContent=nextTask?nextTask.text:"Guarda tus comprobantes. La obra confirma la autorización real.";
 const link=$("next-link");
 const byTask={clave:"clave",tribut:"tribut",patente:"patente",domicilio:"domicilio",sii:"sii",factura:"factura","f30-staff":"dt",matriz:"prevencion",reglamento:"reglamento","seguridad-staff":"capacitacion"};
 const target=nextTask&&byTask[nextTask.id]||next?.links[0]?.[1];
 link.hidden=!target;if(target){link.href=urls[target];link.textContent=next?.links.find(([,k])=>k===target)?.[0]||"Abrir trámite oficial";}else link.removeAttribute("href");
 $("next-detail").textContent=next?"Ver cómo hacerlo":"Ver lista de ingreso";
 const clear=done===all.length;
 $("ready-note").textContent=clear?"Marcaste todo el recorrido, incluida tu confirmación de ingreso. Conserva los comprobantes y sigue las instrucciones de la obra.":"Aún tienes tareas pendientes. El avance es tu registro personal; solo el encargado puede autorizar la entrada.";
 $("ready-note").classList.toggle("complete",clear);
 $("start").textContent=done?"Continuar mi ruta":"Empezar mi ruta";
}
const money=x=>new Intl.NumberFormat("es-CL",{style:"currency",currency:"CLP",maximumFractionDigits:0}).format(x);
function total(){let a=0,b=0,pending=0;costs().forEach(c=>{const v=state.costs[c.id];if(v===undefined||v==="")pending++;const n=Number(v||0);if(c.monthly)b+=n;else a+=n;});$("initial").textContent=money(a);$("monthly").textContent=money(b);$("cost-pending").textContent=pending?pending+" costos sin definir. El total es parcial; completa los montos o escribe 0 si no aplican.":"Presupuesto completado según los montos que ingresaste.";}
function syncControls(){document.querySelectorAll("input[type=radio]").forEach(i=>{i.checked=state[i.name]===i.value;});$("review-date").value=state.review;$("calendar").disabled=!validDate(state.review);}
function goNext(){const s=route().find(x=>x.tasks.some(t=>!state.done[t.id]));if(s)openStep(s.id,true);else $("ingreso").scrollIntoView({block:"start"});}
for(const i of document.querySelectorAll("input[type=radio]")){
 i.addEventListener("change",()=>{if(i.checked&&state[i.name]!==i.value){
 const invalid=i.name==="person"?["tribut","empresa-company","empresa-existing","domicilio","patente","sii","factura","seguro-solo","seguro-staff","f30-solo","f30-staff","contrato","matriz","reglamento","seguridad-staff","seguridad-solo","acuerdo","carpeta","autorizado"]:i.name==="team"?["seguro-solo","seguro-staff","f30-solo","f30-staff","contrato","matriz","reglamento","seguridad-staff","seguridad-solo","acuerdo","carpeta","autorizado"]:["domicilio","patente","carpeta","autorizado"];
 if(invalid.some(k=>state.done[k])&&!confirm("Cambiar estas respuestas requiere volver a revisar algunas tareas. ¿Continuar?")){syncControls();return;}
 invalid.forEach(k=>delete state.done[k]);state[i.name]=i.value;save();render();
 }});
}
$("resume").addEventListener("click",goNext);$("next-detail").addEventListener("click",goNext);
$("reset").addEventListener("click",()=>{if(!confirm("¿Borrar tus tareas y montos guardados en este navegador?"))return;state=defaults();opened.clear();syncControls();save();render();});
$("print").addEventListener("click",()=>window.print());
function download(name,body,type){const url=URL.createObjectURL(new Blob([body],{type}));const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$("download-list").addEventListener("click",()=>{
 const lines=["GALILEA · Mi lista de contratista","Registro personal, no acredita autorización.",""];
 for(const s of route().filter(s=>s.tasks.length)){lines.push(s.title,...s.tasks.map(t=>(state.done[t.id]?"[X] ":"[ ] ")+t.text),...s.links.map(([t,k])=>t+": "+urls[k]),"");}
 lines.push("Ingreso a obra",...finalTasks.map(t=>(state.done[t.id]?"[X] ":"[ ] ")+t.text),"","Presupuesto conocido: "+$("initial").textContent+" inicial / "+$("monthly").textContent+" mensual",$("cost-pending").textContent);
 download("mi-lista-contratista.txt",lines.join("\n"),"text/plain;charset=utf-8");
});
$("backup").addEventListener("click",()=>{download("mi-avance-galant.json",JSON.stringify({format:"galant-contratista-v1",state},null,2),"application/json");$("backup-note").textContent="Conserva este archivo para recuperar tu avance en otro dispositivo.";});
$("restore").addEventListener("click",()=>$("restore-file").click());
$("restore-file").addEventListener("change",async e=>{const f=e.target.files?.[0];e.target.value="";if(!f)return;try{if(f.size>65536)throw Error();const raw=JSON.parse(await f.text());if(raw.format!=="galant-contratista-v1"||!raw.state||typeof raw.state!=="object"||Array.isArray(raw.state)||!profiles.person.includes(raw.state.person)||!profiles.team.includes(raw.state.team))throw Error();if(!confirm("¿Reemplazar el avance de este dispositivo por el archivo?"))return;state=clean(raw.state);opened.clear();syncControls();save();render();$("backup-note").textContent="Recuperaste tu avance.";}catch{$("backup-note").textContent="No se pudo leer la copia. Selecciona un archivo exportado por esta guía.";}} );
$("review-date").addEventListener("change",e=>{state.review=validDate(e.target.value)?e.target.value:"";$("calendar").disabled=!state.review;save();});
$("calendar").addEventListener("click",()=>{if(!validDate(state.review))return;const date=state.review.replaceAll("-","");const stamp=new Date().toISOString().replace(/[-:]/g,"").replace(/\.\d{3}Z$/,"Z");download("revisar-carpeta-galant.ics",["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//GALANT//Contratista//ES","BEGIN:VEVENT","UID:revision-"+date+"@galant.lat","DTSTAMP:"+stamp,"DTSTART;VALUE=DATE:"+date,"SUMMARY:Revisar carpeta de contratista","DESCRIPTION:Revisa tus pendientes en https://galant.lat/contratista","END:VEVENT","END:VCALENDAR",""].join("\r\n"),"text/calendar;charset=utf-8");});
syncControls();render();save();
const next=route().find(x=>x.tasks.some(t=>!state.done[t.id]));if(next)openStep(next.id);
