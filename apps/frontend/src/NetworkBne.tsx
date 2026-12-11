import {useEffect,useState} from "react";
import {autoBneFields, salaryRange, codedFields, incompatibleLevel, type Preparation} from "./bneDefaults";
import {BriefcaseBusiness,ShieldCheck,Settings2,Users,RefreshCw,Phone,Mail} from "lucide-react";
import {change,net,type Requirement} from "./networkApi";
import "./network-bne.css";
import NetworkBneConnection from "./NetworkBneConnection";

type Row={id:string;title:string;specialty:string;state:string;offer_id:string|null;offer_code:string|null;updated_at:string;http_status:number|null;draft_data?:Record<string,string>|null;draft_revision?:number;draft_requirement_version?:number|null};
type Choice={id:number;codigo?:string;nombre:string};
type Defaults={salary:number;hours:number;today:string;suggested_start:string;salary_current:boolean;salary_verified_until:string};
type Person={id:number;person_id?:number;name:string;phone:string|null;email:string|null;fit:number|null};
const labels:Record<string,string>={draft:"Borrador",sending:"Enviando / revisar si se interrumpe",pending_validation:"Pendiente de validación BNE",review_text:"Revisar texto con incumplimientos",rejected:"Rechazado por API",uncertain:"Resultado incierto · no repetir",closing:"Retiro en curso",close_uncertain:"Retiro incierto · revisar BNE",close_rejected:"Retiro rechazado",deactivated:"Desactivada en TEST",cancelled:"Cancelada"};
function validEmail(email:string){const [local,domain,...rest]=email.split("@");return email.length<=254&&!!local&&!!domain&&rest.length===0&&domain.includes(".")&&Array.from(email).every(c=>!" \t\r\n?&#%".includes(c));}
const cats=[["occupations","idOcupacion","Ocupación"],["levels","idNivelCargo","Nivel de cargo"],["days","idDiasPublicacion","Vigencia"],["contracts","idTipoContrato","Contrato"],["schedules","idTipoJornada","Jornada"],["salary","codigoRangoSalarial","Rango salarial"],["regions","idRegion","Región"],["communes","idComuna","Comuna"]] as const;
export default function NetworkBne({requirementId,admin}:{requirementId:string;admin:boolean}){
 const [showConnection,setShowConnection]=useState(false);
 const [preparation,setPreparation]=useState<Preparation|null>(null);
 const [advanced,setAdvanced]=useState(false);
 const [preview,setPreview]=useState(false);
 const [catalogLoading,setCatalogLoading]=useState(false);
 const [optionsEnvironment,setOptionsEnvironment]=useState<"TEST"|"PRODUCTION"|"NONE">("NONE");
 const [touched,setTouched]=useState<string[]>([]);
 const [catalogError,setCatalogError]=useState("");
 const [catalogEnvironment,setCatalogEnvironment]=useState<"TEST"|"PRODUCTION"|"NONE">("NONE");
 const [connectionEpoch,setConnectionEpoch]=useState(0);
 const [productionVerified,setProductionVerified]=useState<string|null>(null);
 const [testVerified,setTestVerified]=useState<string|null>(null);
 const [connectionStatusError,setConnectionStatusError]=useState(false);
 const [status,setStatus]=useState<boolean|null>(null),[rows,setRows]=useState<Row[]>([]),[selected,setSelected]=useState(requirementId);
 const [req,setReq]=useState<Requirement|null>(null),[options,setOptions]=useState<Record<string,Choice[]>>({});
 const [defaults,setDefaults]=useState<Defaults|null>(null);
 const [form,setForm]=useState<Record<string,string>>({}),[confirmed,setConfirmed]=useState(false);
 const [error,setError]=useState(""),[note,setNote]=useState(""),[busy,setBusy]=useState(false);
 const [people,setPeople]=useState<Person[]>([]),[page,setPage]=useState(0),[last,setLast]=useState(true);
 const [candidateLoaded,setCandidateLoaded]=useState(false);
 const [reason,setReason]=useState("");
 const [reasons,setReasons]=useState<Choice[]>([]);
 const [revision,setRevision]=useState(0);
 const [draftLoaded,setDraftLoaded]=useState(false);
 const current=rows.find(r=>r.id===selected);
 function fail(err:unknown){setError(err instanceof Error?err.message:"Error al consultar BNE");}
 async function refresh(){const [s,r]=await Promise.all([net<{configured:boolean;production_verified_at?:string|null;test_verified_at?:string|null}>("/bne/status").catch(e=>{setConnectionStatusError(true);throw e;}),net<Row[]>("/bne/requirements")]);setConnectionStatusError(false);setStatus(s.configured);setProductionVerified(s.production_verified_at||null);setTestVerified(s.test_verified_at||null);setCatalogEnvironment(s.configured?"TEST":s.production_verified_at?"PRODUCTION":"NONE");setRows(r);setSelected(old=>old&&r.some(item=>item.id===old)?old:r[0]?.id||"");}
 useEffect(()=>{void refresh().catch(fail);void net<Defaults>("/bne/defaults").then(setDefaults).catch(fail);},[]);
 useEffect(()=>{if(requirementId){setSelected(requirementId);setShowConnection(false);}},[requirementId]);
 useEffect(()=>{
   let active=true;setReq(null);setPreparation(null);setAdvanced(false);setPreview(false);setNote("");setTouched([]);setReason("");setReasons([]);setDraftLoaded(false);setPeople([]);setCandidateLoaded(false);setConfirmed(false);setPage(0);setLast(true);setForm({});setError("");
   if(selected){void net<Preparation>("/bne/requirements/"+encodeURIComponent(selected)+"/preparation").then(p=>{if(active)setPreparation(p);}).catch(e=>{if(active)fail(e);});}
   if(selected) net<Requirement>("/requirements/"+encodeURIComponent(selected)).then(r=>{if(active){setReq(r);setForm({tituloOferta:r.title.slice(0,100),descripcionOferta:r.public_summary||("Se requiere personal para labores de "+r.specialty+".").slice(0,1800),numeroPuestos:String(r.workers),experienciaRequerida:"",fechaIncorporacion:"",fechaInicioPublicacion:""});}}).catch(e=>{if(active)fail(e);});
   return()=>{active=false;};
 },[selected]);
 useEffect(()=>{let active=true;setOptions({});setOptionsEnvironment(catalogEnvironment);setCatalogError("");setCatalogLoading(catalogEnvironment!=="NONE");
  if(catalogEnvironment==="NONE")return;
  async function load(){for(const [key] of cats){if(key==="communes")continue;try{const data=await net<Choice[]>("/bne/catalog/"+key+"?environment="+catalogEnvironment);if(active)setOptions(old=>({...old,[key]:data}));}catch(e){if(active)setCatalogError(e instanceof Error?e.message:"Catálogo BNE no disponible");}}if(active)setCatalogLoading(false);}
  void load();return()=>{active=false;};
 },[catalogEnvironment,connectionEpoch]);
 useEffect(()=>{let active=true;setOptions(old=>({...old,communes:[]}));if(catalogEnvironment!=="NONE"&&form.idRegion)net<Choice[]>("/bne/catalog/communes?environment="+catalogEnvironment+"&region="+encodeURIComponent(form.idRegion)).then(data=>{if(active)setOptions(old=>({...old,communes:data}));}).catch(e=>{if(active)setCatalogError(e instanceof Error?e.message:"Comunas no disponibles");});return()=>{active=false;};},[catalogEnvironment,form.idRegion,connectionEpoch]);
 useEffect(()=>{if(!req||!current||draftLoaded)return;setRevision(current.draft_revision||0);if(current.draft_data&&current.draft_requirement_version===req.version)setForm(old=>({...old,...current.draft_data,numeroPuestos:String(req.workers)}));else if(current.draft_data)setNote("La solicitud cambió. Revisa los datos antes de guardar un nuevo borrador.");setDraftLoaded(true);},[req,current,draftLoaded]);
 useEffect(()=>{if(!draftLoaded||catalogEnvironment==="NONE")return;setForm(old=>{if((old.catalog_environment||"TEST")===catalogEnvironment)return {...old,catalog_environment:catalogEnvironment};const next:Record<string,string>={...old,catalog_environment:catalogEnvironment};for(const field of codedFields)delete next[field];return next;});setConfirmed(false);},[catalogEnvironment,draftLoaded]);
 useEffect(()=>{if(!req||!defaults||!draftLoaded||!preparation)return;setForm(old=>{const usable=optionsEnvironment===catalogEnvironment&&(old.catalog_environment===catalogEnvironment||catalogEnvironment==="NONE")?options:{};const next={...old};if(!touched.includes("fechaInicioPublicacion")&&next.fechaInicioPublicacion&&next.fechaInicioPublicacion<defaults.today)next.fechaInicioPublicacion=defaults.today;const level=usable.levels?.find(o=>String(o.id)===next.idNivelCargo);if(level&&incompatibleLevel(level.nombre,!!preparation.conditions?.manual_trade))delete next.idNivelCargo;return {...next,...autoBneFields(req,defaults,usable,next,preparation)};});},[req,defaults,options,draftLoaded,preparation,catalogEnvironment,optionsEnvironment,touched]);
 const requiredFields=[["tituloOferta","Título"],["descripcionOferta","Descripción"],["salary_clp","Remuneración"],["weekly_hours","Jornada"],["fechaInicioPublicacion","Fecha publicación"],["fechaIncorporacion","Incorporación"],["numeroPuestos","Vacantes"],["experienciaRequerida","Experiencia"],...cats.map(([,field,label])=>[field,label])];
 const validField=(field:string)=>{
  const value=form[field]?.trim();if(!value)return false;
  if(field==="tituloOferta")return value.length>=3&&value.length<=100;
  if(field==="descripcionOferta")return value.length>=10&&value.length<=1800;
  if(field==="salary_clp")return Number.isSafeInteger(Number(value))&&Number(value)>=(defaults?.salary||1)&&Number(value)<=100000000;
  if(field==="experienciaRequerida")return Number.isInteger(Number(value))&&Number(value)>=0&&Number(value)<=80;
  if(field==="fechaInicioPublicacion")return !defaults||value>=defaults.today;
  if(field==="fechaIncorporacion")return (!defaults||value>=defaults.today)&&(!form.fechaInicioPublicacion||value>=form.fechaInicioPublicacion);
  if(field==="numeroPuestos")return Number(value)===req?.workers&&Number(value)>0&&Number(value)<=1000;
  if(field==="weekly_hours")return !!defaults&&Number(value)===defaults.hours;
  if(field==="idNivelCargo"&&options.levels?.some(o=>String(o.id)===value&&incompatibleLevel(o.nombre,!!preparation?.conditions?.manual_trade)))return false;
  const cat=cats.find(([,f])=>f===field);
  return !cat||(catalogEnvironment!=="NONE"&&optionsEnvironment===catalogEnvironment&&form.catalog_environment===catalogEnvironment&&(options[cat[0]]||[]).some(o=>String(field==="codigoRangoSalarial"?o.codigo:o.id)===value));
 };
 const missing=requiredFields.filter(([field])=>!validField(field));
 const complete=requiredFields.length-missing.length;
 const blockers:string[]=[];
 if(connectionStatusError)blockers.push("No se pudo consultar la conexión BNE. Actualiza.");
 if(catalogEnvironment==="PRODUCTION")blockers.push("Producción: solo lectura. El envío real no está habilitado.");
 if(catalogEnvironment==="NONE")blockers.push("Falta configurar BNE TEST.");
 if(catalogEnvironment==="TEST"&&catalogLoading)blockers.push("Cargando catálogos oficiales.");
 if(catalogError)blockers.push("Hay catálogos pendientes de verificar.");
 if(!draftLoaded||!preparation||!defaults)blockers.push("Preparando datos de la solicitud.");
 if(defaults&&!defaults.salary_current)blockers.push("Administración debe verificar el sueldo mínimo vigente.");
 if(missing.length)blockers.push("Completa o verifica los campos pendientes.");
 const canPublish=blockers.length===0&&catalogEnvironment==="TEST"&&confirmed&&!busy;
 const money=form.salary_clp?Number(form.salary_clp).toLocaleString("es-CL",{style:"currency",currency:"CLP"}):"Por confirmar";
 const salaryKnown=typeof preparation?.conditions?.salary==="number"||Number(preparation?.defaults?.salary)>0;
 const canRemember=!!preparation?.can_remember&&catalogEnvironment!=="NONE"&&["idRegion","idComuna","idOcupacion","idNivelCargo","idTipoContrato","salary_clp","experienciaRequerida"].every(validField);
 async function remember(){if(!req||!preparation||!canRemember||busy)return;setBusy(true);setError("");try{await change("/bne/requirements/"+encodeURIComponent(req.id)+"/worksite-defaults",{environment:catalogEnvironment,revision:preparation.revision,region_id:Number(form.idRegion),commune_id:Number(form.idComuna),occupation_id:Number(form.idOcupacion),level_id:Number(form.idNivelCargo),contract_id:Number(form.idTipoContrato),salary:Number(form.salary_clp),experience:Number(form.experienciaRequerida)},"PUT");setPreparation(await net<Preparation>("/bne/requirements/"+encodeURIComponent(req.id)+"/preparation"));setNote("Datos recordados para esta obra y especialidad.");}catch(e){fail(e);}finally{setBusy(false);}}
 const update=(key:string,value:string)=>{setConfirmed(false);setTouched(old=>old.includes(key)?old:[...old,key]);setForm(old=>({...old,[key]:value,...(key==="idRegion"?{idComuna:""}:{}),...(key==="salary_clp"?{codigoRangoSalarial:salaryRange(options.salary||[],Number(value))||""}:{})}));};
 async function saveDraft(){if(!req||busy||!draftLoaded)return;setBusy(true);setError("");setNote("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/draft",{version:req.version,draft_revision:revision,fields:form},"PUT");setRevision(result.draft_revision||0);setNote("Borrador guardado.");setConfirmed(false);await refresh();window.dispatchEvent(new Event("galant-network-changed"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function publish(e:React.FormEvent){e.preventDefault();if(!req||!canPublish)return;setBusy(true);setError("");setNote("");try{
  const payload:Record<string,unknown>={...form,catalog_environment:"TEST",version:req.version,draft_revision:revision,confirmed:true};
  for(const k of ["idOcupacion","idNivelCargo","experienciaRequerida","idDiasPublicacion","idTipoContrato","idTipoJornada","numeroPuestos","idRegion","idComuna","salary_clp","weekly_hours"])payload[k]=Number(form[k]);
  const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/publish",payload);setNote(labels[result.state]||result.state);setRevision(result.draft_revision||0);setConfirmed(false);await refresh();window.dispatchEvent(new Event("galant-network-changed"));
 }catch(e){fail(e);}finally{setBusy(false);}}
 async function loadReasons(){setError("");setBusy(true);try{setReasons(await net<Choice[]>("/bne/catalog/reasons"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function retire(){if(!current||!reason||busy||!window.confirm("¿Confirmas desactivar esta oferta exclusivamente en BNE TEST?"))return;setBusy(true);setError("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(current.id)+"/deactivate",{reason_id:Number(reason),confirmed:true});setNote(labels[result.state]||result.state);await refresh();window.dispatchEvent(new Event("galant-network-changed"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function candidates(p:number){if(!selected||busy)return;setBusy(true);setError("");setPeople([]);setCandidateLoaded(false);try{const data=await net<{rows:Person[];last:boolean;page:number}>("/bne/requirements/"+encodeURIComponent(selected)+"/candidates?page="+p);setPeople(data.rows);setLast(data.last);setPage(data.page);setCandidateLoaded(true);}catch(e){fail(e);}finally{setBusy(false);}}
 return <section className="bne-center">
  <header className="bne-hero bne-compact-hero"><div className="bne-heading"><BriefcaseBusiness size={22}/><h2>Centro de empleo BNE</h2></div><div className="bne-status">
  <span role="status" className={"bne-connection-indicator "+(connectionStatusError?"warning":productionVerified||testVerified?"connected":"neutral")} title={connectionStatusError?"No fue posible consultar el estado":productionVerified||testVerified?"Última verificación: "+new Date((productionVerified||testVerified)!).toLocaleString("es-CL"):status?"TEST configurado; falta verificar":"Conexión pendiente"}><ShieldCheck size={15}/>{connectionStatusError?"Revisar conexión":productionVerified||testVerified?"Conexión verificada":status===null?"Comprobando…":status?"Configurado":"Sin conectar"}</span>
  {admin&&<button type="button" className="nw-btn bne-settings-button" aria-label={showConnection?"Cerrar configuración BNE":"Configurar conexión BNE"} title={showConnection?"Cerrar configuración":"Configuración BNE"} aria-expanded={showConnection} onClick={()=>setShowConnection(v=>!v)}><Settings2 size={18}/>{!productionVerified&&!testVerified&&!showConnection&&"Configurar"}</button>}</div></header>
  {admin&&showConnection&&<NetworkBneConnection onChanged={()=>{void refresh().catch(fail);setOptions({});setConfirmed(false);setConnectionEpoch(v=>v+1);}} onClose={()=>setShowConnection(false)}/>}
  <div className="bne-summary-line" aria-label="Resumen de requerimientos">{[{name:"Borradores",n:rows.filter(r=>r.state==="draft").length},{name:"En validación",n:rows.filter(r=>r.state==="pending_validation").length},{name:"Requieren atención",n:rows.filter(r=>["rejected","uncertain","review_text","sending","closing","close_uncertain","close_rejected"].includes(r.state)).length}].map(v=><span key={v.name}><strong>{v.n}</strong> {v.name}</span>)}</div>
  {status!==null&&catalogEnvironment==="NONE"&&<div className="bne-info">Puedes guardar borradores. Conecta BNE para completar los datos oficiales.</div>}
  {error&&<div role="alert" className="nw-error">{error}</div>}{note&&<div role="status" className="nw-success">{note}</div>}
  <div className="bne-workspace"><aside><div className="bne-list-head"><h3>Requerimientos BNE</h3><button className="nw-btn" aria-label="Actualizar" onClick={()=>void refresh().catch(fail)}><RefreshCw size={15}/></button></div>{!rows.length&&<p>No hay solicitudes BNE. Selecciona el canal desde Central de publicaciones.</p>}{rows.map(row=><button type="button" disabled={busy} key={row.id} aria-pressed={selected===row.id} className={"bne-list-item "+(selected===row.id?"selected":"")} onClick={()=>setSelected(row.id)}><strong>{row.title}</strong><small>{row.specialty}</small><span>{labels[row.state]||row.state}</span></button>)}</aside>
  <main>{!current?<div className="bne-info">Selecciona un requerimiento para gestionarlo.</div>:<><h3>{current.title}</h3><p>{labels[current.state]||current.state} {current.offer_code&&" · Código "+current.offer_code}</p>{current.http_status&&<p>Último HTTP: {current.http_status}</p>}
  {["draft","rejected"].includes(current.state)&&req&&<form className="bne-form bne-smart-form" onSubmit={publish}>
    <div className="bne-actionbar"><div className="bne-action-copy"><strong>{catalogEnvironment==="TEST"?"Envío de prueba":catalogEnvironment==="PRODUCTION"?"Producción · solo lectura":"Configura la conexión"}</strong><span role="status">{busy?"Procesando…":blockers[0]||(!confirmed?"Revisa y confirma las condiciones.":"Listo para enviar a TEST.")}</span>{blockers.length>1&&<details><summary>Ver todos los impedimentos ({blockers.length})</summary><ul>{blockers.map(b=><li key={b}>{b}</li>)}</ul></details>}</div><div className="bne-action-buttons"><button type="button" className="nw-btn" disabled={busy||!draftLoaded} onClick={()=>void saveDraft()}>Guardar</button><button type="submit" className="nw-btn nw-primary" disabled={!canPublish}>Enviar a TEST</button></div></div>
    <div className="bne-guided"><div className="bne-guided-head"><div><h4>Preparación inteligente</h4><p>Datos recuperados de la solicitud y la obra. Completa solo lo pendiente.</p></div><strong>{complete}/{requiredFields.length} campos válidos</strong></div><progress max={requiredFields.length} value={complete}/><div className="bne-facts"><div><small>Obra</small><strong>{req.site}</strong></div><div><small>Especialidad</small><strong>{req.specialty}</strong></div><div><small>Vacantes</small><strong>{req.workers}</strong></div><div><small>Ubicación · {preparation?.location_source||"por confirmar"}</small><strong>{preparation?.location?preparation.location.commune+" · "+preparation.location.region:preparation?.public_location||"Pendiente"}</strong></div></div>
    {preparation?.site_hint&&<p>Posible ubicación por nombre de obra: {preparation.site_hint.commune}. Confírmala seleccionando la región y comuna.</p>}
    <div className="bne-conditions-summary"><span><strong>Incorporación:</strong> {form.fechaIncorporacion||"Por confirmar"}{preparation?.conditions?.start_source&&form.fechaIncorporacion===preparation.conditions.start&&" · "+preparation.conditions.start_source}</span><span><strong>Cargo:</strong> {options.levels?.find(o=>String(o.id)===form.idNivelCargo)?.nombre||"Por confirmar"}</span><span><strong>Contrato:</strong> {options.contracts?.find(o=>String(o.id)===form.idTipoContrato)?.nombre||"Por confirmar"}</span><span><strong>Experiencia:</strong> {form.experienciaRequerida!==undefined&&form.experienciaRequerida!==""?form.experienciaRequerida+" años":"Por confirmar"}</span></div><small>Solo empleo dependiente real del empleador autorizado. Las condiciones sugeridas requieren confirmación.</small>
    {catalogLoading&&<p role="status">Consultando catálogos oficiales…</p>}{catalogError&&<div role="alert" className="nw-error">{catalogError} <button type="button" className="nw-btn" onClick={()=>setConnectionEpoch(v=>v+1)}>Reintentar catálogos</button></div>}
    {missing.length>0?<div className="bne-pending"><strong>Falta completar o verificar</strong><div>{missing.map(([field,label])=><span key={field}>{label}</span>)}</div></div>:<div className="bne-ready">Campos completos. Esto no garantiza autorización de envío.</div>}</div>
    <div className="bne-pay-summary"><div><small>Remuneración bruta mensual</small><strong>{money}</strong><small>{salaryKnown?"Condición de solicitud o preferencia registrada; revisa el valor real.":"Valor sugerido, no es un sueldo confirmado."}</small></div><button type="button" className="nw-btn" onClick={()=>setAdvanced(v=>!v)} aria-expanded={advanced}>Editar condiciones</button></div>
    {catalogEnvironment==="TEST"&&<label className="bne-confirm"><input type="checkbox" checked={confirmed} disabled={busy||blockers.length>0} onChange={e=>setConfirmed(e.target.checked)}/> Confirmo las condiciones laborales reales del empleador autorizado. El envío es exclusivamente a TEST.</label>}
    <div className="bne-fields">
      {(advanced||!validField("salary_clp")||touched.includes("salary_clp"))&&<label>Remuneración bruta mensual (CLP)<input type="number" min={defaults?.salary||1} value={form.salary_clp||""} onChange={e=>update("salary_clp",e.target.value)}/><small>Valor sugerido: mínimo vigente o preferencia guardada; confirma el sueldo real.</small></label>}
      {advanced&&<label>Jornada ordinaria completa<input readOnly value={(form.weekly_hours||"—")+" horas semanales"}/></label>}
      {cats.filter(([,field])=>advanced||(catalogEnvironment!=="NONE"&&(!validField(field)||touched.includes(field)))).map(([key,field,label])=><label key={key}>{label}<select disabled={!(options[key]?.length)} value={form[field]||""} onChange={e=>update(field,e.target.value)}><option value="">{catalogEnvironment==="NONE"?"Conecta BNE para cargar":catalogLoading?"Cargando…":"Seleccionar"}</option>{(options[key]||[]).filter(opt=>field!=="idNivelCargo"||!incompatibleLevel(opt.nombre,!!preparation?.conditions?.manual_trade)).map(opt=><option key={opt.id} value={field==="codigoRangoSalarial"?opt.codigo:opt.id}>{opt.nombre}</option>)}</select></label>)}
      {(advanced||!validField("experienciaRequerida")||touched.includes("experienciaRequerida"))&&<label>Años de experiencia requeridos<input type="number" min={0} max={80} placeholder="0 si no exige experiencia" value={form.experienciaRequerida||""} onChange={e=>update("experienciaRequerida",e.target.value)}/></label>}
      {(advanced||!validField("fechaIncorporacion")||touched.includes("fechaIncorporacion"))&&<label>Fecha de incorporación<input type="date" min={defaults?.today} value={form.fechaIncorporacion||""} onChange={e=>update("fechaIncorporacion",e.target.value)}/><button type="button" className="nw-btn" disabled={!defaults} onClick={()=>defaults&&update("fechaIncorporacion",defaults.today)}>Incorporación inmediata</button></label>}
      {(advanced||!validField("fechaInicioPublicacion")||touched.includes("fechaInicioPublicacion"))&&<label>Inicio de publicación<input type="date" min={defaults?.today} value={form.fechaInicioPublicacion||""} onChange={e=>update("fechaInicioPublicacion",e.target.value)}/></label>}
    </div>
    <button type="button" className="nw-btn" aria-expanded={advanced} onClick={()=>{if(advanced)setTouched([]);setAdvanced(v=>!v);}}>{advanced?"Ocultar datos completos":"Ver / modificar datos automáticos"}</button>
    {(advanced||!validField("tituloOferta")||!validField("descripcionOferta")||touched.includes("tituloOferta")||touched.includes("descripcionOferta"))&&<><label>Título<input maxLength={100} value={form.tituloOferta||""} onChange={e=>update("tituloOferta",e.target.value)}/></label><label>Descripción pública<textarea maxLength={1800} rows={3} value={form.descripcionOferta||""} onChange={e=>update("descripcionOferta",e.target.value)}/></label><small>Vigencia calculada según el plazo de la solicitud y los períodos admitidos por BNE. Se puede ajustar si es necesario.</small></>}
    <button type="button" className="nw-btn bne-preview-toggle" aria-expanded={preview} onClick={()=>setPreview(v=>!v)}>{preview?"Ocultar vista previa":"Ver vista previa del aviso"}</button>
    {preview&&<div className="bne-poster" aria-label="Vista previa gráfica del aviso, no se envía a BNE"><span>GALANT · OPORTUNIDAD LABORAL</span><h3>{form.tituloOferta||"Nueva oportunidad"}</h3><p>{options.communes?.find(o=>String(o.id)===form.idComuna)?.nombre||preparation?.location?.commune||preparation?.public_location||"Ubicación por confirmar"} · {req.workers} vacantes</p><strong>{form.weekly_hours||"—"} horas semanales · {form.salary_clp?Number(form.salary_clp).toLocaleString("es-CL",{style:"currency",currency:"CLP"}):"Sueldo por confirmar"}</strong><p>{form.descripcionOferta}</p><small>Vista previa interna · no constituye publicación BNE</small></div>}
    {defaults&&!defaults.salary_current&&<div className="nw-error">Sueldo mínimo sin verificación vigente. Envío bloqueado.</div>}
    {catalogEnvironment==="PRODUCTION"&&<small className="bne-publication-limit">Conectado para preparar borradores. Envío real pendiente de habilitación.</small>}
    {preparation?.can_remember&&advanced&&<button type="button" className="nw-btn" disabled={!canRemember||busy} onClick={()=>void remember()}>Recordar datos para esta obra y oficio</button>}
  </form>}
  {current.offer_id&&["pending_validation","review_text","close_rejected","close_uncertain"].includes(current.state)&&<div className="bne-info"><h4>Retirar oferta TEST</h4><p>La búsqueda en GALANT no retira automáticamente el aviso de BNE.</p><button type="button" className="nw-btn" disabled={!status||busy} onClick={()=>void loadReasons()}>Cargar motivos oficiales</button>{reasons.length>0&&<div className="nw-row"><select aria-label="Motivo de retiro BNE" value={reason} onChange={e=>setReason(e.target.value)}><option value="">Seleccionar motivo</option>{reasons.map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select><button type="button" className="nw-btn" disabled={!reason||busy} onClick={()=>void retire()}>Desactivar oferta</button></div>}</div>}
  {current.offer_id&&<div className="bne-candidates"><h4><Users size={18}/> Postulantes de esta oferta</h4><p>Consulta de TEST bajo demanda. No se incorporan a la base permanente.</p><button className="nw-btn" disabled={!status||busy} onClick={()=>void candidates(0)}>Consultar candidatos</button>
  {candidateLoaded&&!people.length&&<p>No hay postulantes en esta página.</p>}{people.map(person=>{const digits=(person.phone||"").replace(/\D/g,"");const phone=digits.length===9?"56"+digits:digits;return <article key={person.id}><strong>{person.name}</strong><span>{typeof person.fit==="number"?person.fit+"% ajuste BNE":"Sin ajuste informado"}</span><div className="nw-row">{/^569\d{8}$/.test(phone)&&<><a className="nw-btn" href={"tel:+"+phone}><Phone size={14}/> Llamar</a><a className="nw-btn" href={"https://wa.me/"+phone} target="_blank" rel="noreferrer">WhatsApp</a></>}{person.email&&validEmail(person.email)&&<a className="nw-btn" href={"mailto:"+person.email}><Mail size={14}/> Correo</a>}{Number.isSafeInteger(person.person_id)&&Number(person.person_id)>0&&<a className="nw-btn" href={"/api/v1/network/bne/requirements/"+encodeURIComponent(selected)+"/candidates/"+String(person.person_id)+"/cv"} download>CV BNE (PDF)</a>}</div></article>;})}
  {candidateLoaded&&<div className="nw-row"><button className="nw-btn" disabled={busy||page===0} onClick={()=>void candidates(page-1)}>Anterior</button><button className="nw-btn" disabled={busy||last} onClick={()=>void candidates(page+1)}>Siguiente</button></div>}</div>}
  </>}</main></div>
 </section>;
}
