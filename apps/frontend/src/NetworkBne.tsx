import {useEffect,useState} from "react";
import {autoBneFields, salaryRange} from "./bneDefaults";
import {BriefcaseBusiness,ShieldCheck,Clock3,Users,RefreshCw,Phone,Mail} from "lucide-react";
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
 const [showConnection,setShowConnection]=useState(true);
 const [connectionEpoch,setConnectionEpoch]=useState(0);
 const [productionVerified,setProductionVerified]=useState<string|null>(null);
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
 async function refresh(){const [s,r]=await Promise.all([net<{configured:boolean;production_verified_at?:string|null}>("/bne/status"),net<Row[]>("/bne/requirements")]);setStatus(s.configured);setProductionVerified(s.production_verified_at||null);setRows(r);}
 useEffect(()=>{void refresh().catch(fail);void net<Defaults>("/bne/defaults").then(setDefaults).catch(fail);},[]);
 useEffect(()=>{setSelected(requirementId);},[requirementId]);
 useEffect(()=>{
   let active=true;setReq(null);setReason("");setReasons([]);setDraftLoaded(false);setPeople([]);setCandidateLoaded(false);setConfirmed(false);setPage(0);setLast(true);setForm({});setError("");
   if(selected) net<Requirement>("/requirements/"+encodeURIComponent(selected)).then(r=>{if(active){setReq(r);setForm({tituloOferta:r.title.slice(0,100),descripcionOferta:r.public_summary||("Se requiere personal para labores de "+r.specialty+".").slice(0,1800),numeroPuestos:String(r.workers),experienciaRequerida:"",fechaIncorporacion:r.start_date_pending?"":r.start_date,fechaInicioPublicacion:""});}}).catch(e=>{if(active)fail(e);});
   return()=>{active=false;};
 },[selected]);
 useEffect(()=>{if(!status)return;let active=true;
  async function load(){for(const [key] of cats){if(key==="communes")continue;try{const data=await net<Choice[]>("/bne/catalog/"+key);if(active)setOptions(old=>({...old,[key]:data}));}catch(e){if(active)fail(e);}}}
  void load();return()=>{active=false;};
 },[status,connectionEpoch]);
 useEffect(()=>{let active=true;setOptions(old=>({...old,communes:[]}));if(status&&form.idRegion)net<Choice[]>("/bne/catalog/communes?region="+encodeURIComponent(form.idRegion)).then(data=>{if(active)setOptions(old=>({...old,communes:data}));}).catch(e=>{if(active)fail(e);});return()=>{active=false;};},[status,form.idRegion,connectionEpoch]);
 useEffect(()=>{if(!req||!current||draftLoaded)return;setRevision(current.draft_revision||0);if(current.draft_data&&current.draft_requirement_version===req.version)setForm(old=>({...old,...current.draft_data,numeroPuestos:String(req.workers)}));else if(current.draft_data)setNote("La solicitud cambió. Revisa los datos antes de guardar un nuevo borrador.");setDraftLoaded(true);},[req,current,draftLoaded]);
 useEffect(()=>{if(!req||!defaults||!draftLoaded)return;setForm(old=>({...old,...autoBneFields(req,defaults,options,old)}));},[req,defaults,options,draftLoaded]);
 const update=(key:string,value:string)=>{setConfirmed(false);setForm(old=>({...old,[key]:value,...(key==="idRegion"?{idComuna:""}:{}),...(key==="salary_clp"?{codigoRangoSalarial:salaryRange(options.salary||[],Number(value))||""}:{})}));};
 async function verify(){setBusy(true);setError("");setNote("");try{await change("/bne/verify");setNote("Identidad empresarial verificada en TEST.");}catch(e){fail(e);}finally{setBusy(false);}}
 async function saveDraft(){if(!req||busy||!draftLoaded)return;setBusy(true);setError("");setNote("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/draft",{version:req.version,draft_revision:revision,fields:form},"PUT");setRevision(result.draft_revision||0);setNote("Borrador guardado.");setConfirmed(false);await refresh();window.dispatchEvent(new Event("galant-network-changed"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function publish(e:React.FormEvent){e.preventDefault();if(!req||!confirmed||busy)return;setBusy(true);setError("");setNote("");try{
  const payload:Record<string,unknown>={...form,version:req.version,draft_revision:revision,confirmed:true};
  for(const k of ["idOcupacion","idNivelCargo","experienciaRequerida","idDiasPublicacion","idTipoContrato","idTipoJornada","numeroPuestos","idRegion","idComuna","salary_clp","weekly_hours"])payload[k]=Number(form[k]);
  const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/publish",payload);setNote(labels[result.state]||result.state);setRevision(result.draft_revision||0);setConfirmed(false);await refresh();window.dispatchEvent(new Event("galant-network-changed"));
 }catch(e){fail(e);}finally{setBusy(false);}}
 async function loadReasons(){setError("");setBusy(true);try{setReasons(await net<Choice[]>("/bne/catalog/reasons"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function retire(){if(!current||!reason||busy||!window.confirm("¿Confirmas desactivar esta oferta exclusivamente en BNE TEST?"))return;setBusy(true);setError("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(current.id)+"/deactivate",{reason_id:Number(reason),confirmed:true});setNote(labels[result.state]||result.state);await refresh();window.dispatchEvent(new Event("galant-network-changed"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function candidates(p:number){if(!selected||busy)return;setBusy(true);setError("");setPeople([]);setCandidateLoaded(false);try{const data=await net<{rows:Person[];last:boolean;page:number}>("/bne/requirements/"+encodeURIComponent(selected)+"/candidates?page="+p);setPeople(data.rows);setLast(data.last);setPage(data.page);setCandidateLoaded(true);}catch(e){fail(e);}finally{setBusy(false);}}
 return <section className="bne-center">
  <header className="bne-hero"><div><span className="bne-kicker"><BriefcaseBusiness size={16}/> RED DE OBRAS · BNE</span><h2>Centro de empleo</h2><p>Publicaciones, candidatos y contacto desde un solo lugar.</p></div><div className="bne-status"><ShieldCheck size={18}/>{productionVerified&&<span className="bne-verified" title={"Última verificación: "+new Date(productionVerified).toLocaleString("es-CL")}>Producción · verificada</span>}{status===null?"Comprobando TEST":status?"TEST · configurado":"TEST · sin configurar"}{admin&&<><button className="nw-btn" onClick={()=>setShowConnection(v=>!v)}>{showConnection?"Ocultar configuración":"Configurar BNE"}</button><button className="nw-btn" disabled={!status||busy} onClick={()=>void verify()}>Probar TEST</button></>}</div></header>
  {admin&&showConnection&&<NetworkBneConnection onChanged={()=>{void refresh().catch(fail);setOptions({});setConfirmed(false);setConnectionEpoch(v=>v+1);}}/>}
  <div className="bne-metrics">{[{name:"Borradores",n:rows.filter(r=>r.state==="draft").length},{name:"En validación",n:rows.filter(r=>r.state==="pending_validation").length},{name:"Requieren atención",n:rows.filter(r=>["rejected","uncertain","review_text","sending"].includes(r.state)).length}].map(v=><article key={v.name}><Clock3 size={18}/><span>{v.name}</span><strong>{v.n}</strong></article>)}</div>
  {status===false&&<div className="bne-info">El flujo de ofertas permanece en TEST. El administrador puede vincular las credenciales desde Configurar BNE. Las publicaciones reales continúan bloqueadas.</div>}
  {error&&<div role="alert" className="nw-error">{error}</div>}{note&&<div role="status" className="nw-success">{note}</div>}
  <div className="bne-workspace"><aside><div className="bne-list-head"><h3>Requerimientos BNE</h3><button className="nw-btn" aria-label="Actualizar" onClick={()=>void refresh().catch(fail)}><RefreshCw size={15}/></button></div>{!rows.length&&<p>No hay solicitudes BNE. Selecciona el canal desde Central de publicaciones.</p>}{rows.map(row=><button type="button" disabled={busy} key={row.id} aria-pressed={selected===row.id} className={"bne-list-item "+(selected===row.id?"selected":"")} onClick={()=>setSelected(row.id)}><strong>{row.title}</strong><small>{row.specialty}</small><span>{labels[row.state]||row.state}</span></button>)}</aside>
  <main>{!current?<div className="bne-info">Selecciona un requerimiento para gestionarlo.</div>:<><h3>{current.title}</h3><p>{labels[current.state]||current.state} {current.offer_code&&" · Código "+current.offer_code}</p>{current.http_status&&<p>Último HTTP: {current.http_status}</p>}
  {["draft","rejected"].includes(current.state)&&req&&<form className="bne-form" onSubmit={publish}>
    <h4>Preparar oferta de empleo TEST</h4><p>Solo empleo dependiente real del empleador configurado, no licitaciones ni servicios de subcontratación. Completa datos reales, sin teléfonos, correos ni enlaces.</p>
    <label>Título<input required maxLength={100} value={form.tituloOferta||""} onChange={e=>update("tituloOferta",e.target.value)}/></label>
    <label>Descripción pública<textarea required minLength={10} maxLength={1800} rows={4} value={form.descripcionOferta||""} onChange={e=>update("descripcionOferta",e.target.value)}/></label>
    <div className="bne-info">Los datos sugeridos son editables y deben corresponder al empleador. {defaults&&!defaults.salary_current&&"Sueldo mínimo sin verificación vigente: no publicar."}</div>
    <div className="bne-fields"><label>Remuneración bruta mensual (CLP)<input type="number" required min={defaults?.salary||1} value={form.salary_clp||""} onChange={e=>update("salary_clp",e.target.value)}/></label><label>Jornada ordinaria completa (horas)<input readOnly value={form.weekly_hours||""}/></label>{cats.map(([key,field,label])=><label key={key}>{label}<select required disabled={!status||!(options[key]?.length)} value={form[field]||""} onChange={e=>update(field,e.target.value)}><option value="">Seleccionar</option>{(options[key]||[]).map(opt=><option key={opt.id} value={field==="codigoRangoSalarial"?opt.codigo:opt.id}>{opt.nombre}</option>)}</select></label>)}
    {([["numeroPuestos","Vacantes",1],["experienciaRequerida","Años de experiencia",0]] as const).map(([key,label,min])=><label key={key}>{label}<input type="number" required min={min} readOnly={key==="numeroPuestos"} value={form[key]||""} onChange={e=>update(key,e.target.value)}/></label>)}
    {([["fechaInicioPublicacion","Inicio de publicación"],["fechaIncorporacion","Incorporación"]] as const).map(([key,label])=><label key={key}>{label}<input required type="date" value={form[key]||""} onChange={e=>update(key,e.target.value)}/></label>)}</div>
    <label className="bne-confirm"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> Confirmo que es una oferta real del empleador autorizado y que se enviará exclusivamente a TEST.</label>
    <div className="bne-poster" aria-label="Vista previa gráfica del aviso, no se envía a BNE"><span>GALANT · OPORTUNIDAD LABORAL</span><h3>{form.tituloOferta||"Nueva oportunidad"}</h3><p>{req.public_location||"Ubicación por confirmar"} · {form.numeroPuestos||"—"} vacantes</p><strong>{form.weekly_hours||"—"} horas semanales · {form.salary_clp?Number(form.salary_clp).toLocaleString("es-CL",{style:"currency",currency:"CLP"}):"Sueldo por confirmar"}</strong><p>{form.descripcionOferta}</p><small>Vista previa interna · TEST · no constituye publicación BNE</small></div>
    <div className="nw-row"><button type="button" className="nw-btn" disabled={busy||!draftLoaded} onClick={()=>void saveDraft()}>Guardar borrador</button><button className="nw-btn nw-primary" disabled={!status||!confirmed||busy||!draftLoaded||!defaults?.salary_current}>Enviar oferta a TEST</button></div>
  </form>}
  {current.offer_id&&["pending_validation","review_text","close_rejected","close_uncertain"].includes(current.state)&&<div className="bne-info"><h4>Retirar oferta TEST</h4><p>La búsqueda en GALANT no retira automáticamente el aviso de BNE.</p><button type="button" className="nw-btn" disabled={!status||busy} onClick={()=>void loadReasons()}>Cargar motivos oficiales</button>{reasons.length>0&&<div className="nw-row"><select aria-label="Motivo de retiro BNE" value={reason} onChange={e=>setReason(e.target.value)}><option value="">Seleccionar motivo</option>{reasons.map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select><button type="button" className="nw-btn" disabled={!reason||busy} onClick={()=>void retire()}>Desactivar oferta</button></div>}</div>}
  {current.offer_id&&<div className="bne-candidates"><h4><Users size={18}/> Postulantes de esta oferta</h4><p>Consulta de TEST bajo demanda. No se incorporan a la base permanente.</p><button className="nw-btn" disabled={!status||busy} onClick={()=>void candidates(0)}>Consultar candidatos</button>
  {candidateLoaded&&!people.length&&<p>No hay postulantes en esta página.</p>}{people.map(person=>{const digits=(person.phone||"").replace(/\D/g,"");const phone=digits.length===9?"56"+digits:digits;return <article key={person.id}><strong>{person.name}</strong><span>{typeof person.fit==="number"?person.fit+"% ajuste BNE":"Sin ajuste informado"}</span><div className="nw-row">{/^569\d{8}$/.test(phone)&&<><a className="nw-btn" href={"tel:+"+phone}><Phone size={14}/> Llamar</a><a className="nw-btn" href={"https://wa.me/"+phone} target="_blank" rel="noreferrer">WhatsApp</a></>}{person.email&&validEmail(person.email)&&<a className="nw-btn" href={"mailto:"+person.email}><Mail size={14}/> Correo</a>}{Number.isSafeInteger(person.person_id)&&Number(person.person_id)>0&&<a className="nw-btn" href={"/api/v1/network/bne/requirements/"+encodeURIComponent(selected)+"/candidates/"+String(person.person_id)+"/cv"} download>CV BNE (PDF)</a>}</div></article>;})}
  {candidateLoaded&&<div className="nw-row"><button className="nw-btn" disabled={busy||page===0} onClick={()=>void candidates(page-1)}>Anterior</button><button className="nw-btn" disabled={busy||last} onClick={()=>void candidates(page+1)}>Siguiente</button></div>}</div>}
  </>}</main></div>
 </section>;
}
