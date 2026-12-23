"use strict";
const urls = {
  dominio:"https://www.conservador.cl/tramites-en-linea/propiedad-hipotecas-prohibiciones/copia-con-vigencia-propiedad",
  certificadosAchs:"https://www.achs.cl/centro-de-noticias/noticia/2023/achs-virtual-revisa-el-paso-a-paso-para-obtener-los-certificados-de-tu-organizacion",
  certificadosIsl:"https://www.isl.gob.cl/tramite/certificados-de-gestion-de-adheridos-de-isl/",
  plazos:"https://www.dt.gob.cl/portal/1628/w3-article-60780.html",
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
let state = defaults(), canSave = true, configured = false;
const profiles={person:["personal","company","existing"],team:["solo","staff"],address:["unknown","own","rent","loan","usufruct"]};
const validDate=x=>typeof x==="string" && /^\d{4}-\d{2}-\d{2}$/.test(x) && !Number.isNaN(Date.parse(x)) && new Date(x).toISOString().slice(0,10)===x;
const knownTasks=new Set(["induccion","equipo","clave","tribut","empresa-company","empresa-existing","domicilio","patente","sii","factura","seguro-solo","seguro-staff","f30-solo","f30-staff","contrato","matriz","reglamento","seguridad-staff","seguridad-solo","acuerdo","carpeta","autorizado"]);
const knownCosts=new Set(["firma","dom","pat","cert","epp","seguro","sueldos","otros","qcount","qwage","qcontrib","qmonths","qperiod","qexpense"]);
function clean(raw){
 const out=defaults();
 if(!raw || typeof raw!=="object" || Array.isArray(raw))return out;
 for(const [k,values] of Object.entries(profiles))if(values.includes(raw[k]))out[k]=raw[k];
 for(const [k,v] of Object.entries(raw.done||{}))if(knownTasks.has(k)&&v===true)out.done[k]=true;
 for(const [k,v] of Object.entries(raw.costs||{}))if(knownCosts.has(k)&&typeof v==="string"&&/^\d{0,12}$/.test(v))out.costs[k]=v;
 if(validDate(raw.review))out.review=raw.review;
 return out;
}
try {const stored=JSON.parse(localStorage.getItem(key)||"null"); state=clean(stored); configured=stored?.configured===true || (stored?.configured===undefined && profiles.person.includes(stored?.person));}catch {canSave=false;}
const $ = id => document.getElementById(id);
const save = () => {
  try {localStorage.setItem(key,JSON.stringify({...state,configured}));}
  catch {canSave=false;}
  storageNote();
};
function storageNote(){
  $("storage-note").textContent=canSave?"Tu avance se guarda en este navegador.":"El navegador no permite guardar tu avance. Imprime la guía antes de cerrar.";
};

const step = (id,title,index,body,links,tasks) => ({id,title,index,body,links,tasks});
const task = (id,text) => ({id,text});
const questions = [
  ["person","¿Con qué RUT vas a cobrar?","No escribas tu número. Solo elige una opción.",[
    ["personal","Con mi propio RUT","Trabajaré a mi nombre. También puedo contratar personas."],
    ["company","Quiero crear una empresa","Necesito un RUT para el negocio."],
    ["existing","Ya tengo empresa","Usaré el RUT de mi empresa."]
  ]],
  ["team","¿Tendrás trabajadores?","Esta respuesta nos ayuda a mostrarte qué hacer con los contratos y el seguro.",[
    ["solo","Trabajaré por mi cuenta","No tendré personal contratado."],
    ["staff","Contrataré personas","Seré su empleador."]
  ]],
  ["address","¿Qué lugar usarás para tu negocio?","Piensa en la dirección que declararás al SII, aunque trabajes en distintas obras.",[
    ["own","Es mío"],["rent","Lo arriendo"],["loan","Me lo prestan"],
    ["usufruct","Tengo usufructo","Tengo un derecho formal para usar una propiedad ajena."],
    ["unknown","Todavía no lo sé"]
  ]]
];
function route(){
  const company=state.person==="company", existing=state.person==="existing", staff=state.team==="staff";
  const addressText={
    own:"Prepara la escritura o un certificado de dominio vigente. Si la empresa tiene otro RUT, respalda su permiso para usar el lugar.",
    rent:"Si arriendas, prepara el contrato. Revisa que permita tu actividad y pregunta si debes firmarlo ante notario.",
    loan:"Pide un permiso al dueño que indique los nombres, la dirección y para qué podrás usar el lugar.",
    usufruct:"Prepara la escritura de usufructo y el respaldo de su inscripción.",
    unknown:"Antes de elegir un lugar, consulta al SII qué respaldo necesitas. Puede ser tu escritura, un contrato de arriendo o el permiso del dueño."
  }[state.address];
  return [
    step("claves","Prepara tus dos claves","Antes de empezar",[
      "Ten tu cédula y un correo a mano. Pide el código de ClaveÚnica en el Registro Civil, por videollamada o en oficina. En el portal, elige «Activa».",
      "Solicita tu Clave Tributaria con tu RUT en el Servicio de Impuestos Internos (SII). Nunca compartas tus claves.",
      "Pregunta en la obra qué papeles piden antes de dar un precio. Acuerda quién compra los materiales y cuándo te pagarán."
    ],[["Activar ClaveÚnica","clave"],["Obtener Clave Tributaria","tribut"]],[task("clave","Tengo ClaveÚnica activa"),task("tribut","Puedo entrar al SII")]),
    step("empresa",existing?"Revisa los papeles de tu empresa":"Crea tu empresa","Paso 1 de 5",existing?[
      "Revisa el RUT, los datos y la actividad de tu empresa.",
      "Si usaste Tu Empresa en un Día, descarga el Estatuto Actualizado, el documento que explica cómo funciona la empresa."
    ]:[
      "Entra a Tu Empresa en un Día con ClaveÚnica. Elige «Constituir». Una EIRL tiene un solo dueño. Una SpA admite uno o más accionistas.",
      "Completa el nombre, domicilio, trabajo que hará la empresa, aportes y quién podrá firmar. El formulario es gratis.",
      "Revisa y firma con firma electrónica avanzada o lleva tu número de atención a una notaría. Guarda el RUT y descarga el Estatuto Actualizado."
    ],existing?[["Descargar certificados","estatuto"]]:[["Crear mi empresa","empresa"],["Ver firmas","firma"],["Precios de notaría","notario"],["Descargar estatuto","estatuto"]],
    company||existing?[task("empresa-"+state.person,"Tengo el RUT y los papeles vigentes de la empresa")]:[]),
    step("domicilio","Demuestra dónde funciona tu negocio","Paso 2 de 5",[
      "Anota la dirección y el rol de avalúo, el número que identifica la propiedad. Si es ajena, pide también el RUT del dueño.",
      addressText,
      "Antes de arrendar, consulta en la municipalidad si puedes trabajar allí. Después de iniciar actividades, pide la patente si corresponde. Si tu comuna no aparece en el portal, consulta en Rentas y Patentes."
    ],[["Requisitos del SII","domicilio"],["Patente municipal","patente"],["Dominio vigente en Santiago","dominio"]],
    [task("domicilio","Reuní el respaldo de mi dirección"),task("patente","Revisé qué patente o permisos necesito")]),
    step("sii","Inicia actividades en el SII","Paso 3 de 5",[
      "En «Iniciar actividades», elige "+(state.person==="personal"?"tu RUT personal.":"el RUT de tu empresa."),
      "Indica cuándo empezaste y tu giro, es decir, el trabajo que haces. Para construcción, revisa la primera categoría con el SII.",
      "Ingresa domicilio y correo. Adjunta los respaldos, revisa y envía. Corrige las observaciones y guarda el certificado.",
      "El trámite es gratis. El plazo general llega hasta el final del segundo mes siguiente al inicio. Si empiezas el 10 de marzo, tienes hasta el 31 de mayo."
    ],[["Iniciar actividades","sii"],["Buscar mi giro","giro"],["Obtener certificado","inicio"]],[task("sii","Guardé mi inicio de actividades")]),
    step("factura","Confirma cómo vas a cobrar","Paso 3 de 5 · Facturación",[
      "Pregunta al cliente qué documento necesita y si el precio incluye IVA. Por ejemplo, $100.000 más 19 % de IVA son $119.000 en total.",
      "Si emitirás por primera vez facturas que dan derecho a crédito fiscal, pide la verificación de actividad en el SII.",
      "Para facturar con el sistema gratuito del SII, consigue un certificado digital compatible e inscríbete. El certificado se paga aparte."
    ],[["Verificar actividad","verifica"],["Inscribirme para facturar","factura"],["Certificado digital","certificado"]],[task("factura","Confirmé qué documento usaré para cobrar")]),
    step("seguro",staff?"Confirma el seguro de tu equipo":"Revisa tu seguro de accidentes","Paso 4 de 5",staff?[
      "Consulta en tu mutualidad o en el Instituto de Seguridad Laboral (ISL). En la ACHS, elige «Empresa» y completa la solicitud. Si corresponde el ISL, selecciónalo al declarar y pagar las cotizaciones.",
      "Pide el certificado de afiliación y la tasa que te corresponde. Si también trabajas en terreno, confirma tu propia cobertura.",
      "Ejemplo de seguro mensual con una tasa de 2,63 % y un sueldo imponible de $1.000.000. Reservarías $26.300, sin contar otras cotizaciones."
    ]:[
      "Si emites boletas de honorarios, consulta si tu declaración de renta te dio cobertura y hasta cuándo.",
      "Si eres independiente voluntario, revisa los requisitos de inscripción y mantén al día salud, pensión y seguro laboral.",
      "Si tienes empresa, confirma que tú también estés cubierto. Guarda el comprobante y revisa la fecha de inicio."
    ],staff?[["Empresa ACHS","achs"],["Empresa ISL","islem"],["Consultar tasas","tasa"],["Certificados ACHS","certificadosAchs"],["Certificados ISL","certificadosIsl"]]:[["Independiente ACHS","achsi"],["Independiente ISL","isli"]],
    [task("seguro-"+state.team,"Confirmé la cobertura y guardé el comprobante")]),
    step("f30",staff?"Pide el certificado de la obra":"Pregunta qué documento aceptan","Paso 5 de 5",staff?[
      "Entra en Mi DT con ClaveÚnica. Elige «Empleador» y revisa el RUT. En «Denuncias y solicitudes», busca «Certificados laborales y previsionales».",
      "Descarga el F30. Muestra multas y deudas previsionales. Si hay una deuda, aclárala con la institución que la informa y vuelve a pedir el certificado.",
      "Si te piden F30-1, confirma la obra y el período. Este documento acredita el cumplimiento de tus obligaciones laborales y previsionales."
    ]:[
      "El F30 informa multas y deudas previsionales de empleadores. Como trabajas sin personal, pregunta primero qué te aceptan.",
      "Pide la declaración jurada para independientes antes de pagar por ayuda. Puedes copiar el mensaje de abajo."
    ],staff?[["Abrir Mi DT","dt"],["Guía del F30","f30"],["Guía del F30-1","f301"]]:[["Consultar F30 en la Dirección del Trabajo","f30"]],
    [task("f30-"+state.team,staff?"Tengo el certificado que exige la obra":"Confirmé qué declaración o certificado debo entregar")]),
    step("contratos","Firma y registra cada contrato","Si contratas personal",[
      "Escribe la tarea, lugar, fecha de inicio, horario y sueldo. Firmen dos copias y guarden una cada uno.",
      "El plazo general para firmar es de 15 días desde el ingreso. Son 5 días por obra, trabajo determinado o si dura menos de 30 días.",
      "Registra el contrato dentro de los 15 días hábiles siguientes a su celebración. En Mi DT elige «Empleador», «Registro Electrónico Laboral» y «Registro de contrato de trabajo».",
      "Guarda el comprobante. Paga sueldos y cotizaciones cada mes."
    ],[["Registrar en Mi DT","dt"],["Plazos de firma","plazos"],["Guía de registro","contrato"],["No aparece mi empresa","representante"],["PREVIRED","previred"]],
    staff?[task("contrato","Firmé y registré los contratos")]:[]),
    step("seguridad","Prepárate para trabajar sin accidentes","Seguridad en obra",[
      "Asiste a la inducción, la charla de seguridad de la obra. Ubica las salidas, el punto de encuentro y a quién llamar en una emergencia.",
      ...staff?[
        "Pide apoyo a tu mutualidad o al ISL. Anota los peligros y cómo controlarlos en la matriz de riesgos. En el programa indica quién lo hará y cuándo.",
        "Comunica el reglamento 30 días antes de que rija. Entrega copias gratis y revisa el registro ante la Dirección del Trabajo y la SEREMI de Salud.",
        "Explica el trabajo seguro. Entrega los equipos de protección gratis, enseña a usarlos y registra la entrega y la capacitación."
      ]:["Consulta los riesgos de tu tarea, la protección necesaria y los documentos de seguridad que te piden."]
    ],staff?[["Formatos del ISL","prevencion"],["Matriz (ZIP)","matriz"],["Programa (ZIP)","programa"],["Reglamento (Word)","reglamento"],["Registro DT","registro"],["SEREMI","seremi"],["Capacitación","capacitacion"]]:[["Orientación del ISL","prevencion"],["Capacitación","capacitacion"]],[
      ...staff?[task("matriz","Preparé la matriz y el programa"),task("reglamento","Preparé el reglamento y los registros que me piden")]:[],
      task("seguridad-"+state.team,"Revisé los riesgos y la forma segura de trabajar"),
      task("equipo","Verifiqué los equipos de protección personal"),task("induccion","Completé la inducción de la obra")
    ])
  ];
}
const activeSteps=()=>route().filter(s=>s.tasks.length);
const finalTasks=[task("acuerdo","Acordé por escrito el trabajo, precio, materiales y forma de pago."),task("carpeta","Envié la carpeta solicitada y resolví las observaciones."),task("autorizado","El encargado de la obra confirmó que puedo ingresar.")];
function costs(){return [
 {id:"firma",name:"Creación de empresa y firma",hint:"Formulario gratuito. Firma electrónica avanzada de $536–$1.000 por firma. Notaría 0,26 UF por acto ante un mismo notario (aprox. $10.820), más documentos si procede.",estimate:1000,show:state.person==="company"},
 {id:"dom",name:"Domicilio y notaría",hint:"Variable. Dominio vigente en Santiago desde $4.600 si se solicita.",initial:"",show:true},
 {id:"pat",name:"Patente municipal",hint:"Mínimo general 1 UTM anual si aplica ($72.802 en diciembre de 2026).",estimate:72802,show:true},
 {id:"cert",name:"Certificado digital para facturar",hint:"Ejemplo eCert, un año $19.028 con IVA.",estimate:19028,show:true},
 {id:"epp",name:"Equipos, capacitación y asesoría",hint:"Cotiza según tu actividad. Los formatos del ISL son gratuitos.",initial:"",show:true},
 {id:"seguro",name:"Seguro laboral mensual",hint:"Usa tu cobertura y tasa asignada.",initial:"",monthly:true,show:true},
 {id:"sueldos",name:"Sueldos y otras cotizaciones mensuales",hint:"Calcula según los contratos de tu equipo.",initial:"",monthly:true,show:state.team==="staff"},
 {id:"otros",name:"Otros gastos iniciales",hint:"Incluye trámites presenciales si los eliges. En Mi DT, el registro y los certificados son gratuitos. Referencia del manual por certificado presencial, $2.500 cada uno.",initial:"",show:true}
 ].filter(c=>c.show);}
function el(tag,cls,text){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;}

const allTasks=()=>[...activeSteps().flatMap(s=>s.tasks),...finalTasks];
const pending=()=>activeSteps().find(s=>s.tasks.some(t=>!state.done[t.id]))?.id || (finalTasks.some(t=>!state.done[t.id])?"ingreso":"lista");
const profileLabel=()=>questions.slice(0,2).map(([name,,,choices])=>choices.find(([value])=>value===state[name])[1]).join(" · ");
function invalidated(changes){
  const affected=new Set();
  if(changes.person!==state.person) for(const id of knownTasks)if(id!=="clave")affected.add(id);
  if(changes.team!==state.team){
    for(const id of ["seguro-solo","seguro-staff","f30-solo","f30-staff","contrato","matriz","reglamento","seguridad-staff","seguridad-solo","equipo","induccion","acuerdo","carpeta","autorizado"])affected.add(id);
  }
  if(changes.address!==state.address)for(const id of ["domicilio","patente","sii","factura","carpeta","autorizado"])affected.add(id);
  return [...affected].filter(id=>state.done[id]);
}
const stageDefinitions=[
 {id:"negocio",title:"Prepara tu negocio",description:"Claves, empresa y SII.",steps:["claves","empresa","domicilio","sii","factura"]},
 {id:"obra",title:"Prepárate para trabajar",description:"Seguro, documentos e ingreso a obra.",steps:["seguro","f30","contratos","seguridad","ingreso"]},
 {id:"dinero",title:"Administra tu dinero",description:"Calcula cuánto cuestan tus trabajadores y cuánto necesitas para cubrir gastos.",steps:[]}
];
const stageItems=stage=>[...activeSteps(),{id:"ingreso",title:"Confirma tu ingreso",tasks:finalTasks}].filter(s=>stage.steps.includes(s.id));
const stageFor=id=>stageDefinitions.find(s=>s.steps.includes(id));
const nextStageItem=stage=>stageItems(stage).find(s=>s.tasks.some(t=>!state.done[t.id]));
// Whole CLP amounts accept clearly formatted Chilean thousands separators only.
function parseWhole(raw,formatted=true){
 if(typeof raw!=="string")return null;
 const value=raw.trim();
 if(value==="")return "";
 if(/^\d{1,12}$/.test(value))return value;
 if(formatted&&/^\d{1,3}(?:\.\d{3}){1,3}$/.test(value))return value.replaceAll(".","");
 return null;
}
function contributionEstimate(imponible,contract,additional){
 // Referencia exclusiva a remuneraciones de diciembre 2026: PREVIRED, SP, AFC y SUSESO.
 if(!Number.isSafeInteger(imponible)||imponible<=0||!["fixed","indefinite"].includes(contract)||!Number.isFinite(additional)||additional<0||additional>100)return null;
 const capped=Math.min(imponible,3751065),afcBase=Math.min(imponible,5634933);
 const pension=Math.round(capped*0.035);
 const afc=Math.round(afcBase*(contract==="fixed"?0.03:0.024));
 const accident=Math.round(capped*(0.009+additional/100));
 const sanna=Math.round(capped*0.0003);
 return {pension,afc,accident,sanna,total:pension+afc+accident+sanna};
}
function coverage(values){
 const keys=["qcount","qwage","qcontrib","qmonths","qexpense"];
 const v={};
 for(const k of keys){
   const parsed=parseWhole(values[k],!["qcount","qmonths"].includes(k));
   if(parsed===null||parsed==="")return {error:"Completa los datos. Si no tienes otros gastos, escribe 0."};
   v[k]=Number(parsed);
 }
 if(v.qcount<1||v.qmonths<1||v.qwage<1)return {error:"Indica al menos un trabajador, un período y su sueldo."};
 const worker=v.qwage+v.qcontrib, wages=v.qwage*v.qcount, contributions=v.qcontrib*v.qcount;
 const labor=wages+contributions, periodCost=labor+v.qexpense, total=periodCost*v.qmonths;
 if(![worker,wages,contributions,labor,periodCost,total].every(Number.isSafeInteger))return {error:"Revisa los números ingresados: son demasiado altos."};
 return {worker,wages,contributions,labor,periodCost,total};
}
function currentQuote(){return coverage(state.costs);}
function saveProfile(next){
 const affected=invalidated(next);
 if(affected.length&&!confirm("Al cambiar tus respuestas tendrás que revisar algunas tareas ya marcadas. ¿Continuar?"))return false;
 for(const id of affected)delete state.done[id];
 Object.assign(state,next);configured=true;save();return true;
}
function syncControls(){
  $("review-date").value=state.review;
  $("calendar").disabled=!validDate(state.review);
  storageNote();
}
function link(text,id,cls=""){
  const a=el("a",cls,text);
  a.href="#"+id;
  return a;
}
function button(text,cls,action){
  const b=el("button",cls,text);
  b.type="button";
  b.addEventListener("click",action);
  return b;
}
function links(items){
  const box=el("div","links");
  for(const [text,id] of items){
    const a=el("a","",text+" ↗");
    a.href=urls[id];
    a.target="_blank";
    a.rel="noopener noreferrer";
    a.setAttribute("aria-label",text+" (abre otra pestaña)");
    box.append(a);
  }
  return box;
}
function message(independent=false){
  const box=el("div","message");
  const p=el("p","",independent?
    "Trabajo sin personal contratado. ¿Me envían la declaración jurada para independientes y me confirman si también necesito un F30 o qué documento aceptan?":
    "Hola, voy a realizar [trabajo] con [número] personas. ¿Qué documentos debo llevar y quién autoriza la entrada a la obra?");
  const copy=button("Copiar mensaje","",async()=>{
    try{
      await navigator.clipboard.writeText(p.textContent);
      copy.textContent="Mensaje copiado";
    }catch{
      const selection=window.getSelection();
      selection.selectAllChildren(p);
      copy.textContent="Usa la opción Copiar de tu dispositivo";
    }
  });
  box.append(p,copy);
  return box;
}
let draft;
function question(n){
  if(n===0 || !draft)draft={person:state.person,team:state.team,address:state.address};
  const [name,title,hint,options]=questions[n];
  $("back").href=n===2?"#domicilio":n?"#pregunta-1":"#"+startPage;
  $("question-count").textContent=n===2?"Dirección del negocio":"Pregunta "+(n+1)+" de 2";
  $("question").textContent=title;
  $("hint").textContent=hint;
  $("options").replaceChildren();
  for(const [value,label,detail] of options){
    const b=button("","option",()=>{
      draft[name]=value;
      if(n===0){location.hash="pregunta-2";return;}
      if(n===2){
        if(!saveProfile({...state,address:value}))return;
        location.hash="domicilio";return;
      }
      if(!saveProfile(draft))return;
      location.hash=["costos","lista","negocio","obra"].includes(startPage)?startPage:"pasos";
    });
    const text=el("span");
    text.append(el("strong","",label));
    if(detail)text.append(el("small","",detail));
    b.append(text);
    if(configured && value===draft[name])b.classList.add("selected");
    $("options").append(b);
  }
}
function checkbox(t){
  const label=el("label","task"), input=el("input");
  input.type="checkbox";
  input.checked=Boolean(state.done[t.id]);
  input.dataset.task=t.id;
  input.addEventListener("change",()=>{
    if(input.checked)state.done[t.id]=true;
    else{
      delete state.done[t.id];
      delete state.done.autorizado;
      const auth=document.querySelector('[data-task="autorizado"]');
      if(auth)auth.checked=false;
    }
    save();
    progress();
  });
  label.append(input,el("span","",t.text));
  return label;
}
function progress(){
  const tasks=allTasks(), done=tasks.filter(t=>state.done[t.id]).length;
  const pct=Math.round(100*done/tasks.length);
  $("percent").textContent=pct+"%";
  $("progress").value=pct;
  $("progress-count").textContent=done===tasks.length?"Lista personal completa":"Avance de tu preparación";
  $("profile-label").textContent=configured?profileLabel():"Personaliza tu guía";
  $("resume").href="#"+(!configured?"pregunta-1":pending()==="lista"?"lista":stageFor(pending()).id);
  $("resume").textContent=!configured?"Empezar":pending()==="lista"?"Ver mi lista":"Continuar donde quedé";
  $("resume").hidden=pending()===location.hash.slice(1);
  const currentId=location.hash.slice(1), currentStage=stageFor(currentId), action=document.querySelector("[data-lesson-next]");
  if(currentStage&&action){
    const next=nextStageItem(currentStage);
    const current=stageItems(currentStage).find(x=>x.id===currentId);
    const done=current?.tasks.every(t=>state.done[t.id]);
    action.href="#"+(done?(next?.id||(currentStage.id==="negocio"?"obra":"costos")):currentStage.id);
    action.textContent=done?"Siguiente trámite":"Volver sin marcar";
  }
  const status=$("ready-note");
  if(status)status.textContent=done===tasks.length?
    "Completaste tu lista personal. Conserva tus comprobantes. Solo el encargado de la obra puede autorizar tu ingreso.":
    "Completa lo que corresponda. Solo la obra puede autorizar el ingreso.";
  $("start").textContent=configured||done?"Continuar mi guía":"Empezar la guía";
  $("start").href=configured||done?"#pasos":"#pregunta-1";
  $("start-note").textContent=configured||done?(canSave?"Tu avance está guardado aquí.":"No se pudo guardar el avance."):"2 preguntas. Sin registro.";
}
function heading(title){const h=el("h1","",title);h.tabIndex=-1;return h;}
function watch(id){
  const b=el("button","watch","Ver explicación");
  b.dataset.video=id;
  return b;
}
function stageCard(stage){
 const card=el("article","stage-card"), items=stageItems(stage);
 const done=items.length>0&&items.every(s=>s.tasks.every(t=>state.done[t.id]));
 const icon=el("span","stage-icon",stage.id==="negocio"?"1":stage.id==="obra"?"2":"3");
 const content=el("div","stage-copy");
 content.append(el("h2","",stage.title),el("p","",stage.description));
 if(done)content.append(el("small","complete","✓ Preparación marcada"));
 const next=nextStageItem(stage);
 if(next)content.append(el("small","","Siguiente: "+next.title));
 const action=link(stage.id==="dinero"?"Calcular":done?"Revisar":"Hacer ahora",stage.id==="dinero"?"costos":next?.id||stage.id,"primary arrow");
 card.append(icon,content,action);
 return card;
}
function lesson(id){
 const box=$("lesson"), steps=activeSteps(), index=steps.findIndex(s=>s.id===id);
 const stage=stageFor(id)||stageDefinitions.find(s=>s.id===id);
 box.replaceChildren();
 $("return").href=id==="pasos"?"#inicio":stage&&stage.id!==id?"#"+stage.id:"#pasos";
 $("return").textContent=id==="pasos"?"Inicio":stage&&stage.id!==id?stage.title:"Mi guía";
 if(id==="pasos"){
   box.append(heading("Tu guía"),el("p","muted",configured?profileLabel():"Personaliza la guía para ver solo lo que necesitas."));
   if(!configured){box.append(link("Personalizar mi guía","pregunta-1","primary"));return;}
   box.append(...stageDefinitions.map(s=>stageCard(s)));
   return;
 }
 if(id==="lista"){
   box.append(heading("Mi lista de ingreso"));
   profileSummary(box);
   if(!configured){box.append(link("Personalizar mi lista","pregunta-1","primary"));return;}
   for(const stage of stageDefinitions.filter(s=>s.steps.length)){
     const group=el("details","stage-checklist");
     const items=stageItems(stage);
     group.append(el("summary","",stage.title));
     for(const s of items){
       group.append(link(s.title,s.id,"group-link arrow"),...s.tasks.map(checkbox));
     }
     box.append(group);
   }
   const note=el("p","notice");note.id="ready-note";note.setAttribute("role","status");box.append(note);
   return;
 }
 if(stage&&stage.id===id){
   const next=nextStageItem(stage);
   box.append(heading(stage.title),el("p","muted",stage.description));
   if(!configured){box.append(link("Responder 2 preguntas","pregunta-1","primary"));return;}
   if(next){
     const nextCard=el("div","next-card");
     nextCard.append(el("small","","Lo siguiente"),el("h2","",next.title),link("Hacer ahora",next.id,"primary arrow"));
     box.append(nextCard);
   }else{
     box.append(el("p","notice","Marcaste todas las tareas de esta etapa. Conserva tus comprobantes."));
     box.append(link(stage.id==="negocio"?"Preparar mi ingreso":"Calcular cuánto necesito",stage.id==="negocio"?"obra":"costos","primary arrow"));
   }
   const details=el("details","stage-checklist");
   details.append(el("summary","","Ver otros trámites de esta etapa"));
   for(const s of stageItems(stage)){
     const a=link(s.title,s.id,"option");
     if(s.tasks.every(t=>state.done[t.id]))a.append(el("small","complete","✓ Listo"));
     details.append(a);
   }
   box.append(details);
   return;
 }
 if(id==="ingreso"){
   box.append(heading("Confirma tu ingreso"),el("p","","Acuerda el trabajo y el pago, entrega la carpeta y espera la autorización del encargado. Esta lista solo registra lo que tú declaras: GALANT no verifica ni autoriza el ingreso."),...finalTasks.map(checkbox),message(),link("Volver a mi guía","pasos","primary"));
   return;
 }
 if(index<0){box.append(heading("Mi guía"),link("Ver mi guía","pasos","primary"));return;}
 const s=steps[index];
 box.append(heading(s.title));
 const essentials={
   claves:"Necesitas entrar a ClaveÚnica y al SII. Si ya puedes ingresar, no tienes que repetir el trámite.",
   empresa:state.person==="existing"?"Revisa los papeles vigentes de tu empresa. No necesitas crear otra.":"Crea tu empresa solo si necesitas un RUT distinto del tuyo. Revisa el tipo de empresa antes de firmar.",
   domicilio:"Necesitas respaldar la dirección donde funciona tu negocio. Elige tu situación para saber qué presentar.",
   sii:"Avisa al SII qué trabajo haces, con qué RUT y en qué dirección. Guarda el certificado cuando esté disponible.",
   factura:"Antes de dar un precio, confirma qué documento debes emitir y si el monto incluye IVA cuando corresponda.",
   seguro:"Confirma tu cobertura de accidentes laborales antes de ir a la obra. Si tienes personal, revisa también la cobertura de tu equipo.",
   f30:state.team==="staff"?"Pregunta a la obra si necesita F30 o F30-1, para qué obra y período. No son el mismo certificado.":"Si no tienes trabajadores, pregunta qué declaración o documento acepta la obra antes de solicitar certificados.",
   contratos:"Firma el contrato de cada trabajador y regístralo según el plazo que corresponda. Guarda el comprobante.",
   seguridad:"Antes de trabajar, confirma los riesgos, la protección y la inducción que pide la obra. Si tienes personal, revisa además tus obligaciones con prevención."
 };
 box.append(el("p","lesson-lead",essentials[id]||s.body[0]));
 if(id==="domicilio"){
   const current=questions[2][3].find(([value])=>value===state.address)[1];
   const address=el("div","next-card");
   address.append(el("small","","Tu dirección: "+current),el("p","",s.body[1]),link("Elegir o cambiar dirección","pregunta-3","primary arrow"));
   box.append(address);
 }
 if(id==="f30")box.append(el("p","muted",state.team==="staff"?"F30: antecedentes laborales y previsionales. F30-1: cumplimiento por obra, faena o servicio y período.":"No marques un certificado como obtenido si solo te indicaron qué papel debes entregar."));

 const visibleLinks=id==="claves"||id==="f30"&&state.team==="staff"?s.links.length:1;
 box.append(links(s.links.slice(0,visibleLinks)),el("h3","task-heading","Marca solo lo que ya hiciste"),...s.tasks.map(checkbox));
 const details=el("details","lesson-details");
 details.append(el("summary","","Necesito ayuda con este trámite"));
 const instructions=el("ol","instructions");
 for(const text of s.body)instructions.append(el("li","",text));
 details.append(instructions,links(s.links.slice(visibleLinks)),watch(s.id));
 if(id==="claves"||(id==="f30"&&state.team==="solo"))details.append(message(id==="f30"));
 box.append(details);
 const actions=el("div","actions");
 const nextAction=link("Volver sin marcar",stage.id,"primary arrow");nextAction.dataset.lessonNext="true";
 actions.append(nextAction);
 box.append(actions);
}
function profileSummary(container){
  const summary=el("div","profile-summary");
  summary.append(el("span","",configured?profileLabel():"Ejemplo para quien trabaja solo con su RUT."),link(configured?"Cambiar respuestas":"Responder 2 preguntas","pregunta-1"));
  container.append(summary);
}
function renderQuote(){
 const box=$("quote-fields"), extras=$("quote-extras");box.replaceChildren();extras.replaceChildren();
 const daily=state.costs.qperiod==="1";
 $("quote-period").value=daily?"day":"month";
 $("estimate-toggle").hidden=daily;
 $("estimate-details").hidden=daily;
 if(daily)$("estimate-details").open=false;
 const fields=[
 ["qcount","¿Cuántos trabajadores tendrás?","1"],
 ["qwage",daily?"Pago bruto por trabajador cada día ($)":"Total de haberes por trabajador al mes ($)","",daily?"Antes de descuentos.":"Antes de descuentos; incluye haberes imponibles y no imponibles."],
 ["qcontrib",daily?"Aportes del empleador por trabajador al día ($)":"Aportes del empleador por trabajador al mes ($)","","No sumes los descuentos previsionales del trabajador otra vez."],
 ["qmonths",daily?"¿Cuántos días durará el trabajo?":"¿Cuántos meses quieres calcular?","1"],
 ["qexpense",daily?"Otros gastos de todo el equipo por día ($)":"Otros gastos de todo el equipo al mes ($)","0","Por ejemplo, herramientas, EPP y transporte; no repitas montos ya incluidos."]
 ];
 for(const [id,name,defaultValue,hint] of fields){
   if(state.costs[id]===undefined&&defaultValue!=="")state.costs[id]=defaultValue;
   const label=el("label","quote-field"), info=el("span","quote-label",name),input=el("input");
   if(hint)info.append(el("small","",hint));
   input.type="text";input.inputMode="numeric";input.placeholder="Sin definir";input.value=state.costs[id]||"";input.dataset.cost=id;
   const formatted=!["qcount","qmonths"].includes(id);
   const error=el("small","input-error");error.hidden=true;
   input.addEventListener("input",()=>{
     const value=parseWhole(input.value,formatted);
     input.setAttribute("aria-invalid",String(value===null));
     error.hidden=value!==null;error.textContent=value===null?"Ingresa un número entero, sin signos ni decimales.":"";
     state.costs[id]=value===null?"":value;
     if(["qwage","qcontrib"].includes(id)){$("estimate-note").textContent="Si cambiaste los datos, vuelve a calcular o confirma los aportes ingresados.";$("estimate-breakdown").textContent="";}
     save();quoteTotal();
   });
   label.append(info,input,error);(["qmonths","qexpense"].includes(id)?extras:box).append(label);
 }
 quoteTotal();
}
function quoteTotal(){
 const daily=state.costs.qperiod==="1";
 const result=currentQuote();
 $("quote-status").textContent=result.error||"Monto referencial para cubrir solo los gastos ingresados. No incluye utilidad ni IVA."+ (daily?" El cálculo diario sirve para presupuestar, no para liquidar cotizaciones.":"");
 for(const k of ["worker","wages","contributions","labor","periodCost","total"])$("quote-"+k).textContent=result.error?"—":money(result[k]);
 $("quote-worker-label").textContent=daily?"Costo por trabajador al día":"Costo por trabajador al mes";
 $("quote-team-label").textContent=daily?"Costo del equipo al día":"Costo del equipo al mes";
 $("quote-period-label-text").textContent=daily?"Gastos totales por día":"Gastos totales por mes";
}
$("quote-period").addEventListener("change",e=>{
 const value=e.target.value==="day"?"1":"0";
 if(value===(state.costs.qperiod||"0"))return;
 if(["qwage","qcontrib","qmonths","qexpense"].some(k=>state.costs[k]&&state.costs[k]!=="0")&&!confirm("Al cambiar de día a mes, o al revés, se limpiarán los montos y la duración. ¿Continuar?")){
   e.target.value=state.costs.qperiod==="1"?"day":"month";return;
 }
 for(const k of ["qwage","qcontrib","qmonths","qexpense"])delete state.costs[k];
 state.costs.qperiod=value;save();renderQuote();
});
for(const id of ["estimate-base","estimate-risk","estimate-contract"])$(id).addEventListener("input",()=>{$("estimate-breakdown").textContent="";$("estimate-note").textContent="Vuelve a pulsar Estimar para aplicar los datos nuevos.";});
$("estimate-apply").addEventListener("click",()=>{
 const base=parseWhole($("estimate-base").value), risk=$("estimate-risk").value.trim().replace(",",".");
 const contract=$("estimate-contract").value, gross=parseWhole(state.costs.qwage);
 const result=base&&gross&&Number(base)<=Number(gross)&&/^\d{1,3}(?:\.\d{1,2})?$/.test(risk)?contributionEstimate(Number(base),contract,Number(risk)):null;
 if(!result){$("estimate-note").textContent="Revisa el sueldo, la base imponible, el tipo de contrato y la tasa adicional confirmada con tu mutualidad.";return;}
 $("estimate-breakdown").textContent="Pensión y seguro social "+money(result.pension)+" · Cesantía "+money(result.afc)+" · Accidentes "+money(result.accident)+" · SANNA "+money(result.sanna);
 state.costs.qcontrib=String(result.total);
 const input=$("quote-fields").querySelector('[data-cost="qcontrib"]');
 if(input){input.value=String(result.total);input.setAttribute("aria-invalid","false");const error=input.parentElement.querySelector(".input-error");if(error)error.hidden=true;}
 $("estimate-note").textContent="Aportes estimados de diciembre de 2026: "+money(result.total)+" por trabajador. Confirma el período y las tasas con PREVIRED.";
 save();quoteTotal();
});
function renderCosts(){
 renderQuote();
 $("cost-profile").replaceChildren();
 profileSummary($("cost-profile"));
 $("cost-rows").replaceChildren();
 costs().forEach(c=>{
  const row=el("div","cost-row");const info=el("span");info.append(el("strong","",c.name),el("small","",c.hint));
  const input=document.createElement("input");input.type="text";input.inputMode="numeric";input.placeholder="Sin definir";input.setAttribute("aria-label",c.name+" en pesos");input.value=state.costs[c.id]||"";
  const error=el("small","input-error");error.hidden=true;input.addEventListener("input",()=>{const value=parseWhole(input.value);input.setAttribute("aria-invalid",String(value===null));error.hidden=value!==null;error.textContent=value===null?"Ingresa pesos enteros, sin signos ni decimales.":"";if(value===null)delete state.costs[c.id];else state.costs[c.id]=value;save();total();});const controls=el("div","cost-controls");controls.append(input,error);
  if(c.estimate!==undefined){const use=el("button","text-button",(c.id==="firma"?"Ejemplo una firma: ":c.id==="pat"?"Usar mínimo anual: ":"Usar referencia: ")+money(c.estimate));use.type="button";use.addEventListener("click",()=>{input.value=String(c.estimate);input.dispatchEvent(new Event("input"));});controls.append(use);}
  row.append(info,controls);$("cost-rows").append(row);
 });
 total();
}
const money=x=>new Intl.NumberFormat("es-CL",{style:"currency",currency:"CLP",maximumFractionDigits:0}).format(x);
function total(){let a=0,b=0,pending=0;costs().forEach(c=>{const v=state.costs[c.id];if(v===undefined||v==="")pending++;const n=Number(v||0);if(c.monthly)b+=n;else a+=n;});$("initial").textContent=money(a);$("monthly").textContent=money(b);$("cost-pending").textContent=pending?pending+" costos sin definir. El total es parcial. Completa los montos o escribe 0 si no aplican.":"Presupuesto completado según los montos que ingresaste.";}

const player=$("player"), media=player.querySelector("video");
const speech=window.speechSynthesis;
let utterance;
let currentScenes=[];
media.addEventListener("timeupdate",()=>{
  const scene=currentScenes[Math.min(3,Math.floor(media.currentTime/5))];
  if(scene)$("caption").textContent=scene[2]+" "+scene[3];
});
function stopReading(){
  if(utterance){utterance=null;speech.cancel();}
  $("listen").textContent="Leer con voz del dispositivo";
}
function play(){
  stopReading();
  media.play().catch(()=>{
    if(!player.open)return;
    $("reading").open=true;
    $("player-note").textContent="No se pudo reproducir el video. Puedes leer los pasos aquí.";
  });
}
function openVideo(id){
  if(!videos[id])return;
  const [title,scenes]=videos[id];
  currentScenes=scenes;
  $("video-title").textContent=title;
  $("transcript").replaceChildren(...scenes.map(([,,a,b])=>el("li","",a+" "+b)));
  $("reading").open=true;
  $("caption").textContent="";
  media.hidden=true;
  $("replay").hidden=true;
  $("player-note").textContent="Explicación escrita. El nuevo video con narración humana aún no está disponible.";
  $("listen").hidden=!speech||!window.SpeechSynthesisUtterance;
  player.showModal();
  player.scrollTop=0;
}
document.addEventListener("click",e=>{
  const b=e.target.closest("[data-video]");
  if(b)openVideo(b.dataset.video);
});
$("listen").addEventListener("click",()=>{
  if(utterance){stopReading();return;}
  media.pause();
  const voice=new SpeechSynthesisUtterance(Array.from($("transcript").children,x=>x.textContent).join(" "));
  voice.lang="es-CL";
  voice.rate=0.94;
  voice.onend=()=>{if(voice===utterance)stopReading();};
  voice.onerror=()=>{
    if(voice!==utterance)return;
    stopReading();
    $("reading").open=true;
    $("player-note").textContent="La voz no está disponible en este dispositivo. Puedes leer los pasos.";
  };
  utterance=voice;
  $("listen").textContent="Detener lectura";
  speech.speak(voice);
});
media.addEventListener("play",stopReading);
$("replay").addEventListener("click",()=>{media.currentTime=0;play();});
$("close").addEventListener("click",()=>player.close());
player.addEventListener("close",()=>{
  stopReading();media.pause();media.removeAttribute("src");media.load();
});
let previousPage="inicio", startPage="inicio";
function render(){
  if(player.open)player.close();
  let id=location.hash.slice(1)||"inicio";
  const q=/^pregunta-[123]$/.test(id);
  const origin=previousPage;
  previousPage=id;
  if(q && !origin.startsWith("pregunta-"))startPage=origin;
  let section=q?"preguntas":["pasos","lista","ingreso","negocio","obra",...activeSteps().map(s=>s.id)].includes(id)?"ruta":id;
  if(!["inicio","preguntas","ruta","videos","costos","ayuda"].includes(section))section="inicio";
  for(const panel of document.querySelectorAll("main > section"))panel.hidden=panel.id!==section;
  $("tools").hidden=id!=="lista" && id!=="costos";
  for(const a of document.querySelectorAll("nav a,.my-list")){
    if(a.hash==="#"+id)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");
  }
  if(q)question(Number(id.at(-1))-1);
  if(section==="ruta")lesson(!configured&&!["pasos","lista","negocio","obra"].includes(id)?"pasos":id);
  if(section==="videos")renderLibrary();
  if(section==="costos"){
    $("cost-back").href=configured?"#pasos":"#inicio";
    renderCosts();
  }
  syncControls();
  progress();
  const h=$(section).querySelector("h1");
  document.title=h.innerText.replace(/\s+/g," ")+" · Galilea";
  h.focus({preventScroll:true});
  window.scrollTo(0,0);
}
function printPage(){
  const paper=$("paper");
  paper.replaceChildren(el("h1","","Galilea · Mi guía de contratista"),el("p","",profileLabel()));
  for(const s of [...activeSteps(),{title:"Ingreso a obra",body:[],tasks:finalTasks}]){
    const block=el("article");
    block.append(el("h2","",s.title),...s.body.map(t=>el("p","",t)));
    for(const t of s.tasks)block.append(el("div","",(state.done[t.id]?"☑ ":"☐ ")+t.text));
    paper.append(block);
  }
  paper.append(el("p","","Obra __________________   Autorizó __________________   Fecha __________"),
    el("p","","Registro personal. Solo el encargado de la obra autoriza el ingreso."),el("h2","","Presupuesto"));
  for(const c of costs())paper.append(el("div","",c.name+" · "+(state.costs[c.id]?money(Number(state.costs[c.id])):"Sin definir")));
  const q=currentQuote();
  if(!q.error)paper.append(el("h2","","Costos de trabajadores"),el("p","","Costo del equipo "+money(q.labor)+" por período · Total mínimo para cubrir los gastos ingresados "+money(q.total)));
  total();
  paper.append(el("p","","Inicial "+$("initial").textContent+" · Mensual "+$("monthly").textContent+" · "+$("cost-pending").textContent));
}
window.addEventListener("beforeprint",printPage);
$("print").addEventListener("click",()=>window.print());
$("reset").addEventListener("click",()=>{
  if(!confirm("¿Borrar las respuestas, tareas, fecha y montos guardados en este navegador?"))return;
  state=defaults();configured=false;draft=null;save();location.hash="inicio";
});
function download(name,body,type){const url=URL.createObjectURL(new Blob([body],{type}));const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$("download-list").addEventListener("click",()=>{
 total();
 const lines=["GALILEA · Mi lista de contratista","Registro personal, no acredita autorización.",""];
 for(const s of route().filter(s=>s.tasks.length)){lines.push(s.title,...s.tasks.map(t=>(state.done[t.id]?"[X] ":"[ ] ")+t.text),...s.links.map(([t,k])=>t+": "+urls[k]),"");}
 lines.push("Ingreso a obra",...finalTasks.map(t=>(state.done[t.id]?"[X] ":"[ ] ")+t.text),"","Presupuesto conocido: "+$("initial").textContent+" inicial / "+$("monthly").textContent+" mensual",$("cost-pending").textContent);
 download("mi-lista-contratista.txt",lines.join("\n"),"text/plain;charset=utf-8");
});
$("backup").addEventListener("click",()=>{download("mi-avance-galant.json",JSON.stringify({format:"galant-contratista-v1",state},null,2),"application/json");$("backup-note").textContent="Conserva este archivo para recuperar tu avance en otro dispositivo.";});
$("restore").addEventListener("click",()=>$("restore-file").click());
$("restore-file").addEventListener("change",async e=>{const f=e.target.files?.[0];e.target.value="";if(!f)return;try{if(f.size>65536)throw Error();const raw=JSON.parse(await f.text());if(raw.format!=="galant-contratista-v1"||!raw.state||typeof raw.state!=="object"||Array.isArray(raw.state)||!profiles.person.includes(raw.state.person)||!profiles.team.includes(raw.state.team))throw Error();if(!confirm("¿Reemplazar el avance de este dispositivo por el archivo?"))return;state=clean(raw.state);configured=true;draft=null;save();render();$("backup-note").textContent="Recuperaste tu avance.";}catch{$("backup-note").textContent="No se pudo leer la copia. Selecciona un archivo exportado por esta guía.";}} );
$("review-date").addEventListener("change",e=>{state.review=validDate(e.target.value)?e.target.value:"";$("calendar").disabled=!state.review;save();});
$("calendar").addEventListener("click",()=>{if(!validDate(state.review))return;const date=state.review.replaceAll("-","");const stamp=new Date().toISOString().replace(/[-:]/g,"").replace(/\.\d{3}Z$/,"Z");download("revisar-carpeta-galant.ics",["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//GALANT//Contratista//ES","BEGIN:VEVENT","UID:revision-"+date+"@galant.lat","DTSTAMP:"+stamp,"DTSTART;VALUE=DATE:"+date,"SUMMARY:Revisar carpeta de contratista","DESCRIPTION:Revisa tus pendientes en https://galant.lat/contratista","END:VEVENT","END:VCALENDAR",""].join("\r\n"),"text/calendar;charset=utf-8");});

$("message").append(message());
$("prices").append(links([["Firma electrónica","firma"],["Notaría","notario"],["Certificado digital eCert","precio"],["Valor UTM","utm"]]));
function renderLibrary(){
 const library=$("library");library.replaceChildren();
 for(const id of ["inicio",...activeSteps().map(s=>s.id),"ingreso","costos"]){
   const b=button(videos[id][0],"option",()=>openVideo(id));
   library.append(b);
 }
}
window.addEventListener("hashchange",render);
render();

