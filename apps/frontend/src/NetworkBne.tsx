import {useEffect,useRef,useState} from "react";
import {api} from "./api";
import {autoBneFields, salaryRange, codedFields, incompatibleLevel, contractChoice, type Preparation} from "./bneDefaults";
import {BriefcaseBusiness,Clock3,ShieldCheck,Settings2,Users,RefreshCw,Phone,Mail} from "lucide-react";
import {change,net,type Requirement} from "./networkApi";
import "./network-bne.css";
import NetworkBneConnection from "./NetworkBneConnection";
import BneCandidateTracking from "./BneCandidateTracking";
import BneCandidateSync from "./BneCandidateSync";

type Row={id:string;title:string;specialty:string;state:string;offer_id:string|null;offer_code:string|null;updated_at:string;http_status:number|null;correlation_id?:string|null;draft_data?:Record<string,string>|null;draft_revision?:number;draft_requirement_version?:number|null;environment?:"TEST"|"PRODUCTION"};
type Choice={id:number;codigo?:string;nombre:string};
type Defaults={salary:number;hours:number;today:string;suggested_start:string;salary_current:boolean;salary_verified_until:string};
type Person={id:number;person_id?:number;name:string;phone:string|null;email:string|null;fit:number|null;bne_stage?:unknown;contract_started?:boolean;employer_signature?:unknown;worker_signature?:unknown;contract_step?:unknown;contract_state?:unknown;local_stage?:string;last_activity_at?:string|null};
type PublicationDiagnostic={http_status:number|null;correlation_id:string|null;audit_found:boolean;error_code:string|null;reason:string|null;stage:string|null;company_matches:boolean|null;payload_metadata?:Record<string,string|number|boolean>|null;catalog_checks:{field:string;value:string|null;status:string;label:string|null}[]};
const labels:Record<string,string>={draft:"Borrador",sending:"Enviando / revisar si se interrumpe",pending_validation:"Pendiente de validación BNE",review_text:"Revisar texto con incumplimientos",rejected:"Rechazado por API",uncertain:"Verificación pendiente en BNE",closing:"Retiro en curso",close_uncertain:"Retiro incierto · revisar BNE",close_rejected:"Retiro rechazado",deactivated:"Desactivada",cancelled:"Cancelada"};
function validEmail(email:string){const [local,domain,...rest]=email.split("@");return email.length<=254&&!!local&&!!domain&&rest.length===0&&domain.includes(".")&&Array.from(email).every(c=>!" \t\r\n?&#%".includes(c));}
const cats=[["occupations","idOcupacion","Ocupación"],["levels","idNivelCargo","Nivel de cargo"],["days","idDiasPublicacion","Vigencia"],["contracts","idTipoContrato","Contrato"],["schedules","idTipoJornada","Jornada"],["salary","codigoRangoSalarial","Rango salarial"],["regions","idRegion","Región"],["communes","idComuna","Comuna"]] as const;
export default function NetworkBne({requirementId,admin}:{requirementId:string;admin:boolean}){
 const [releaseVersion,setReleaseVersion]=useState<string|null>(null);
 useEffect(()=>{let active=true;api.version().then(v=>{if(active)setReleaseVersion(v.version);}).catch(()=>{});return()=>{active=false;};},[]);
 const [showConnection,setShowConnection]=useState(false);
 const [preparation,setPreparation]=useState<Preparation|null>(null);
 const [advanced,setAdvanced]=useState(false);
 const [focusRequest,setFocusRequest]=useState<{field:string}|null>(null);
 const formRef=useRef<HTMLFormElement>(null);
 const [preview,setPreview]=useState(false);
 const [copyEditing,setCopyEditing]=useState(false);
 const [copyStatus,setCopyStatus]=useState<"idle"|"ai"|"automatic"|"manual"|"original"|"retry">("idle");
 const copyAttempts=useRef(0);
 const copyEligible=useRef(false);
 const [copyBusy,setCopyBusy]=useState(false);
 const [copyError,setCopyError]=useState("");
 const copyRun=useRef(0);
 const [query,setQuery]=useState("");
 const [kindFilter,setKindFilter]=useState("all");
 const [candidateQuery,setCandidateQuery]=useState("");
 const [candidateStage,setCandidateStage]=useState("all");
 const [candidateTotal,setCandidateTotal]=useState<number|null>(null);
 const [dirty,setDirty]=useState(false);
 const [autoSavePaused,setAutoSavePaused]=useState(false);
 const editSerial=useRef(0);
 const writeLock=useRef(false);
 const markDirty=()=>{editSerial.current++;setDirty(true);setAutoSavePaused(false);};
 const [catalogLoading,setCatalogLoading]=useState(false);
 const [optionsEnvironment,setOptionsEnvironment]=useState<"TEST"|"PRODUCTION"|"NONE">("NONE");
 const [touched,setTouched]=useState<string[]>([]);
 const [catalogError,setCatalogError]=useState("");
 const [catalogEnvironment,setCatalogEnvironment]=useState<"TEST"|"PRODUCTION"|"NONE">("NONE");
 const [connectionEpoch,setConnectionEpoch]=useState(0);
 const [productionVerified,setProductionVerified]=useState<string|null>(null);
 const [testVerified,setTestVerified]=useState<string|null>(null);
 const [connectionStatusError,setConnectionStatusError]=useState(false);
 const [productionAllowed,setProductionAllowed]=useState(false);
 const [status,setStatus]=useState<boolean|null>(null),[rows,setRows]=useState<Row[]>([]),[selected,setSelected]=useState(requirementId);
 const [req,setReq]=useState<Requirement|null>(null),[options,setOptions]=useState<Record<string,Choice[]>>({});
 const [defaults,setDefaults]=useState<Defaults|null>(null);
 const [form,setForm]=useState<Record<string,string>>({}),[confirmed,setConfirmed]=useState(false);
 const [error,setError]=useState(""),[note,setNote]=useState(""),[busy,setBusy]=useState(false);
 const [supportReference,setSupportReference]=useState("");
 const [absenceConfirmed,setAbsenceConfirmed]=useState(false);
 const [diagnostic,setDiagnostic]=useState<PublicationDiagnostic|null>(null);
 const [diagnosticError,setDiagnosticError]=useState("");
 const [diagnosticBusy,setDiagnosticBusy]=useState(false);
 const diagnosticRun=useRef(0);
 useEffect(()=>{setSupportReference("");setAbsenceConfirmed(false);},[selected]);
 const [people,setPeople]=useState<Person[]>([]),[page,setPage]=useState(0),[last,setLast]=useState(true);
 const [candidateLoaded,setCandidateLoaded]=useState(false);
 const candidateRun=useRef(0);
 const candidateAutoScope=useRef("");
 const activeCandidateScope=useRef("");
 const [trackingSummary,setTrackingSummary]=useState<{counts:Record<string,number>;tracked:number;required:number;reported_entries:number;stale24:number;stale48:number}|null>(null);
 const [reason,setReason]=useState("");
 const [reasons,setReasons]=useState<Choice[]>([]);
 const [revision,setRevision]=useState(0);
 const [draftLoaded,setDraftLoaded]=useState(false);
 const current=rows.find(r=>r.id===selected);
 useEffect(()=>{diagnosticRun.current++;setDiagnostic(null);setDiagnosticError("");setDiagnosticBusy(false);},[selected,current?.correlation_id,current?.state]);
 async function diagnosePublication(){
  if(!current||current.state!=="uncertain"||diagnosticBusy)return;
  const run=++diagnosticRun.current;setDiagnosticBusy(true);setDiagnostic(null);setDiagnosticError("");
  try{const result=await net<PublicationDiagnostic>("/bne/requirements/"+encodeURIComponent(current.id)+"/publication-diagnostic");if(run===diagnosticRun.current)setDiagnostic(result);}
  catch(e){if(run===diagnosticRun.current)setDiagnosticError(e instanceof Error?e.message:"Diagnóstico no disponible");}
  finally{if(run===diagnosticRun.current)setDiagnosticBusy(false);}
 }
 const candidateScope=selected+":"+current?.environment+":"+current?.offer_id;
 activeCandidateScope.current=candidateScope;
 const normalizeKind=(v:string)=>v==="direct_worksite"?"plant":v;
 const rowKind=(r:Row)=>normalizeKind(r.id===selected&&draftLoaded&&req?.id===selected?form.search_kind||"":r.draft_data?.search_kind||"");
 const kindLabels:Record<string,string>={plant:"Trabajador de planta",contractor:"Contratista"};
 const shownRows=rows.filter(r=>(kindFilter==="all"||(kindFilter==="unclassified"?!rowKind(r):rowKind(r)===kindFilter))&&(r.title+" "+r.specialty+" "+(labels[r.state]||r.state)).toLocaleLowerCase("es-CL").includes(query.trim().toLocaleLowerCase("es-CL")));
 function fail(err:unknown){setError(err instanceof Error?err.message:"Error al consultar BNE");}
 async function refresh(){const [s,r]=await Promise.all([net<{configured:boolean;production_verified_at?:string|null;test_verified_at?:string|null;production_publication_allowed?:boolean}>("/bne/status").catch(e=>{setConnectionStatusError(true);throw e;}),net<Row[]>("/bne/requirements")]);setConnectionStatusError(false);setStatus(s.configured);setProductionAllowed(s.production_publication_allowed===true);setProductionVerified(s.production_verified_at||null);setTestVerified(s.test_verified_at||null);setCatalogEnvironment(s.production_verified_at?"PRODUCTION":"NONE");setRows(r);setSelected(old=>old&&r.some(item=>item.id===old)?old:r[0]?.id||"");}
 useEffect(()=>{void refresh().catch(fail);void net<Defaults>("/bne/defaults").then(setDefaults).catch(fail);},[]);
 useEffect(()=>{if(requirementId){setSelected(requirementId);setShowConnection(false);}},[requirementId]);
 useEffect(()=>{
   let active=true;copyRun.current++;editSerial.current++;candidateRun.current++;candidateAutoScope.current="";setTrackingSummary(null);setDirty(false);setAutoSavePaused(false);setCandidateQuery("");setCandidateStage("all");setCandidateTotal(null);setCopyBusy(false);setCopyError("");setCopyEditing(false);setCopyStatus("idle");copyAttempts.current=0;copyEligible.current=false;setReq(null);setPreparation(null);setAdvanced(false);setFocusRequest(null);setPreview(false);setNote("");setTouched([]);setReason("");setReasons([]);setDraftLoaded(false);setPeople([]);setCandidateLoaded(false);setConfirmed(false);setPage(0);setLast(true);setForm({});setError("");
   if(selected){void net<Preparation>("/bne/requirements/"+encodeURIComponent(selected)+"/preparation").then(p=>{if(active)setPreparation(p);}).catch(e=>{if(active)fail(e);});}
   if(selected) net<Requirement>("/requirements/"+encodeURIComponent(selected)).then(r=>{if(active){setReq(r);setForm({tituloOferta:r.title.slice(0,100),descripcionOferta:r.public_summary||("Se requiere personal para labores de "+r.specialty+".").slice(0,1800),numeroPuestos:String(r.workers),experienciaRequerida:"",fechaIncorporacion:"",fechaInicioPublicacion:""});}}).catch(e=>{if(active)fail(e);});
   return()=>{active=false;copyRun.current++;};
 },[selected]);
 useEffect(()=>{let active=true;setOptions({});setOptionsEnvironment(catalogEnvironment);setCatalogError("");setCatalogLoading(catalogEnvironment!=="NONE");
  if(catalogEnvironment==="NONE")return;
  async function load(){const batch:Record<string,Choice[]>={};const failures:string[]=[];for(const [key] of cats){if(!active)return;if(key==="communes")continue;try{batch[key]=await net<Choice[]>("/bne/catalog/"+key+"?environment="+catalogEnvironment);}catch(e){failures.push(key+": "+(e instanceof Error?e.message:"No disponible"));}}if(active){setOptions(old=>({...old,...batch}));if(failures.length)setCatalogError(failures.join(" · "));setCatalogLoading(false);}}
  void load();return()=>{active=false;};
 },[catalogEnvironment,connectionEpoch]);
 useEffect(()=>{let active=true;setOptions(old=>({...old,communes:[]}));if(catalogEnvironment!=="NONE"&&form.idRegion)net<Choice[]>("/bne/catalog/communes?environment="+catalogEnvironment+"&region="+encodeURIComponent(form.idRegion)).then(data=>{if(active)setOptions(old=>({...old,communes:data}));}).catch(e=>{if(active)setCatalogError(e instanceof Error?e.message:"Comunas no disponibles");});return()=>{active=false;};},[catalogEnvironment,form.idRegion,connectionEpoch]);
 useEffect(()=>{if(!req||req.id!==selected||!current||draftLoaded)return;setRevision(current.draft_revision||0);copyEligible.current=!(current.draft_data&&current.draft_requirement_version===req.version&&(current.draft_data.tituloOferta||current.draft_data.descripcionOferta));if(current.draft_data&&current.draft_requirement_version===req.version)setForm(old=>({...old,...current.draft_data,search_kind:normalizeKind(current.draft_data?.search_kind||""),numeroPuestos:String(req.workers)}));else if(current.draft_data)setNote("La solicitud cambió. Revisa los datos antes de guardar un nuevo borrador.");setDraftLoaded(true);},[req,current,draftLoaded,selected]);
 useEffect(()=>{if(!draftLoaded||catalogEnvironment==="NONE")return;setForm(old=>{if((old.catalog_environment||"TEST")===catalogEnvironment)return {...old,catalog_environment:catalogEnvironment};const next:Record<string,string>={...old,catalog_environment:catalogEnvironment};for(const field of codedFields)delete next[field];return next;});setConfirmed(false);},[catalogEnvironment,draftLoaded]);
 useEffect(()=>{if(!req||!defaults||!draftLoaded||!preparation)return;setForm(old=>{const usable=optionsEnvironment===catalogEnvironment&&(old.catalog_environment===catalogEnvironment||catalogEnvironment==="NONE")?options:{};const next={...old};if(!touched.includes("fechaInicioPublicacion")&&next.fechaInicioPublicacion&&next.fechaInicioPublicacion<defaults.today)next.fechaInicioPublicacion=defaults.today;const level=usable.levels?.find(o=>String(o.id)===next.idNivelCargo);if(level&&incompatibleLevel(level.nombre,!!preparation.conditions?.manual_trade))delete next.idNivelCargo;const suggested=autoBneFields(req,defaults,usable,next,preparation);for(const key of touched)delete suggested[key];const merged={...next,...suggested};return Object.keys(merged).length===Object.keys(old).length&&Object.keys(merged).every(key=>merged[key]===old[key])?old:merged;});},[req,defaults,options,draftLoaded,preparation,catalogEnvironment,optionsEnvironment,touched]);
 useEffect(()=>{const e=preparation?.editorial;if(!e||!draftLoaded||req?.id!==selected||touched.includes("tituloOferta")||touched.includes("descripcionOferta")||form.search_kind==="contractor")return;setForm(old=>old.tituloOferta===e.original_title&&old.descripcionOferta===e.original_description?{...old,tituloOferta:e.title,descripcionOferta:e.description}:old);},[preparation,draftLoaded,req,selected,touched,form.search_kind]);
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
  if(field==="codigoRangoSalarial"&&salaryRange(options.salary||[],Number(form.salary_clp))!==value)return false;
  if(field==="idNivelCargo"&&options.levels?.some(o=>String(o.id)===value&&incompatibleLevel(o.nombre,!!preparation?.conditions?.manual_trade)))return false;
  const cat=cats.find(([,f])=>f===field);
  return !cat||(catalogEnvironment!=="NONE"&&optionsEnvironment===catalogEnvironment&&form.catalog_environment===catalogEnvironment&&(options[cat[0]]||[]).some(o=>String(field==="codigoRangoSalarial"?o.codigo:o.id)===value));
 };
 const missing=requiredFields.filter(([field])=>!validField(field));

 const searchKind=normalizeKind(form.search_kind||"");
 const isContractor=searchKind==="contractor";
 const fieldId=(field:string)=>"bne-field-"+field;
 const fieldPending=(field:string)=>!defaults||!preparation||!draftLoaded||(!!cats.find(([,f])=>f===field)&&(catalogLoading||catalogEnvironment==="NONE"||optionsEnvironment!==catalogEnvironment||!options[cats.find(([,f])=>f===field)![0]]?.length));
 const fieldState=(field:string):"valid"|"invalid"|"pending"=>field==="search_kind"?((searchKind==="plant"||searchKind==="contractor")?"valid":"invalid"):fieldPending(field)?"pending":validField(field)?"valid":"invalid";
 const invalidFields=missing.filter(([field])=>fieldState(field)==="invalid");
 const pendingFields=requiredFields.filter(([field])=>fieldState(field)==="pending");
 const fieldHelp=(field:string)=>{
  if(fieldState(field)==="pending")return "Por verificar. Comprueba la conexión y los catálogos oficiales.";
  if(field==="search_kind")return "Selecciona trabajador de planta o contratista.";
  if(field==="salary_clp")return "Ingresa la remuneración bruta mensual real, igual o superior al mínimo vigente.";
  if(field==="weekly_hours")return "Usa la jornada ordinaria vigente.";
  if(field==="fechaIncorporacion")return "Selecciona una fecha de incorporación igual o posterior al inicio de publicación.";
  if(field==="fechaInicioPublicacion")return "Selecciona hoy o una fecha futura.";
  if(field==="experienciaRequerida")return "Indica los años requeridos (0 si no se exige experiencia).";
  if(field==="tituloOferta")return "Escribe un título de entre 3 y 100 caracteres.";
  if(field==="descripcionOferta")return "Escribe una descripción pública de entre 10 y 1800 caracteres.";
  if(field==="numeroPuestos")return "Recupera las vacantes de la solicitud vigente; si son incorrectas, corrige el requerimiento original.";
  if(field==="codigoRangoSalarial")return "Selecciona el tramo oficial que corresponde a la remuneración.";
  if(field==="idTipoContrato")return "No se pudo verificar el contrato por obra o faena en el catálogo. Revisa el tipo de contrato real.";
  if(field==="idNivelCargo")return "Selecciona un nivel de cargo compatible con el oficio.";
  if(field==="idComuna")return "Selecciona primero la región y luego la comuna de la obra.";
  return "Selecciona una opción válida del catálogo BNE.";
 };
 const fieldProps=(field:string)=>({id:fieldId(field),"aria-invalid":fieldState(field)==="invalid","aria-describedby":fieldId(field)+"-hint","data-validation":fieldState(field)});
 const fieldHint=(field:string)=><small id={fieldId(field)+"-hint"} className={"bne-field-hint "+fieldState(field)}>{fieldState(field)==="valid"?"✓ Válido":fieldState(field)==="invalid"?"! "+fieldHelp(field):"· "+fieldHelp(field)}</small>;
 const groupState=(fields:string[])=>fields.some(f=>fieldState(f)==="invalid")?"invalid":fields.some(f=>fieldState(f)==="pending")?"pending":"valid";
 const groupLabel=(fields:string[])=>{const state=groupState(fields);return <small className={"bne-validation-text "+state}>{state==="valid"?"✓ Válido":state==="invalid"?"! Corregir":"· Por verificar"}</small>;};
 function guide(field:string){if(field==="tituloOferta"||field==="descripcionOferta"){copyRun.current++;copyEligible.current=false;setCopyBusy(false);setCopyEditing(true);setCopyStatus("manual");}else if(field!=="search_kind"&&!formRef.current?.querySelector("#"+fieldId(field)))setAdvanced(true);setFocusRequest({field});}
 useEffect(()=>{if(!focusRequest)return;const target=formRef.current?.querySelector<HTMLElement>("#"+fieldId(focusRequest.field));if(target){target.focus({preventScroll:true});target.scrollIntoView({block:"nearest",behavior:"auto"});}setFocusRequest(null);},[focusRequest,advanced,copyEditing]);
 const blockers:string[]=[];
 if(!["plant","contractor"].includes(searchKind))blockers.push("Selecciona el tipo de búsqueda.");
 if(isContractor)blockers.push("Contratista: gestión interna en Red de Obras; BNE solo para una vacante laboral real.");
 if(connectionStatusError)blockers.push("No se pudo consultar la conexión BNE. Actualiza.");
 if(catalogEnvironment==="PRODUCTION"&&!productionAllowed)blockers.push("Verifica las credenciales y permisos de producción BNE.");
 if(catalogEnvironment==="NONE")blockers.push("Falta configurar BNE producción.");
 if(catalogEnvironment==="PRODUCTION"&&catalogLoading)blockers.push("Cargando catálogos oficiales.");
 if(catalogError)blockers.push("Hay catálogos pendientes de verificar.");
 if(!draftLoaded||!preparation||!defaults)blockers.push("Preparando datos de la solicitud.");
 if(defaults&&!defaults.salary_current)blockers.push("Administración debe verificar el sueldo mínimo vigente.");
 if(missing.length)blockers.push("Falta: "+missing.map(([,label])=>label).join(", ")+".");
 if(current?.draft_data?.search_kind==="contractor"&&searchKind==="plant")blockers.push("Guarda el cambio a trabajador de planta antes de publicar.");
 const canPublish=blockers.length===0&&pendingFields.length===0&&catalogEnvironment==="PRODUCTION"&&productionAllowed&&confirmed&&!busy&&!copyBusy&&!copyEditing&&!dirty;
 const money=form.salary_clp?Number(form.salary_clp).toLocaleString("es-CL",{style:"currency",currency:"CLP"}):"Por confirmar";
 const salaryKnown=typeof preparation?.conditions?.salary==="number"||Number(preparation?.defaults?.salary)>0;
 const catalogName=(key:string,field:string)=>options[key]?.find(o=>String(o.id)===form[field])?.nombre||"Por definir";
 const locationName=catalogName("communes","idComuna")!=="Por definir"?catalogName("communes","idComuna"):preparation?.public_location||"Por definir";
 const canRemember=!isContractor&&!!preparation?.can_remember&&catalogEnvironment!=="NONE"&&["idRegion","idComuna","idOcupacion","idNivelCargo","idTipoContrato","salary_clp","experienciaRequerida"].every(validField);
 async function remember(){if(!req||!preparation||!canRemember||busy)return;setBusy(true);setError("");try{await change("/bne/requirements/"+encodeURIComponent(req.id)+"/worksite-defaults",{environment:catalogEnvironment,revision:preparation.revision,region_id:Number(form.idRegion),commune_id:Number(form.idComuna),occupation_id:Number(form.idOcupacion),level_id:Number(form.idNivelCargo),contract_id:Number(form.idTipoContrato),salary:Number(form.salary_clp),experience:Number(form.experienciaRequerida)},"PUT");setPreparation(await net<Preparation>("/bne/requirements/"+encodeURIComponent(req.id)+"/preparation"));setNote("Datos recordados para esta obra y especialidad.");}catch(e){fail(e);}finally{setBusy(false);}}
 const update=(key:string,value:string)=>{markDirty();if(key==="descripcionOferta"||key==="tituloOferta"||key==="search_kind"&&value==="contractor"){copyRun.current++;copyEligible.current=false;setCopyBusy(false);setCopyStatus("manual");setCopyError("");}setConfirmed(false);setTouched(old=>old.includes(key)?old:[...old,key]);setForm(old=>({...old,[key]:value,...(key==="idRegion"?{idComuna:""}:{}),...(key==="salary_clp"?{codigoRangoSalarial:salaryRange(options.salary||[],Number(value))||""}:{})}));};
 // New drafts only: preserve any previously saved copy and all human edits.
 // No external publication or candidate decision is performed by this effect.
 useEffect(()=>{
   if(!req||req.id!==selected||!current||!["draft","rejected"].includes(current.state)||!draftLoaded||!preparation||searchKind!=="plant"||busy||copyBusy||copyEditing||!copyEligible.current||copyAttempts.current>=3||!validField("descripcionOferta")||!validField("tituloOferta"))return;
   const id=req.id,version=req.version,original=form.descripcionOferta,originalTitle=form.tituloOferta;
   const timer=window.setTimeout(()=>{
     const run=++copyRun.current;copyAttempts.current++;setCopyBusy(true);setCopyError("");
     void (async()=>{
       try{
         const result=await change<{suggestion:string;title:string;source:string;title_source:string;message:string;retryable?:boolean}>("/bne/requirements/"+encodeURIComponent(id)+"/copy-suggestion",{description:original,title:originalTitle,version});
         if(copyRun.current!==run)return;
         if(result.retryable&&copyAttempts.current<3){setCopyStatus("retry");return;}
         copyEligible.current=false;
         const improved=result.source==="ia"||result.title_source==="ia"||result.source==="automatico"||result.title_source==="automatico";
         if(improved&&(result.title!==originalTitle||result.suggestion!==original)){
           markDirty();setConfirmed(false);
           setForm(old=>old.tituloOferta===originalTitle&&old.descripcionOferta===original?{...old,tituloOferta:result.title,descripcionOferta:result.suggestion}:old);
           setCopyStatus(result.source==="ia"||result.title_source==="ia"?"ai":"automatic");
         }else{
           setCopyStatus("original");
           if(result.retryable)setCopyError("La redacción automática no está disponible. Puedes revisar y editar el aviso.");
         }
       }catch(e){if(copyRun.current===run){copyEligible.current=false;setCopyStatus("original");setCopyError("No se pudo preparar la redacción automática. Revisa y edita el aviso.");}}
       finally{if(copyRun.current===run)setCopyBusy(false);}
     })();
   },copyAttempts.current===0?250:copyAttempts.current===1?5000:15000);
   return()=>window.clearTimeout(timer);
 },[req,selected,current?.state,draftLoaded,preparation,searchKind,busy,copyBusy,copyEditing,form.tituloOferta,form.descripcionOferta]);
 function editPublicCopy(){
   copyRun.current++;copyEligible.current=false;setCopyBusy(false);setCopyError("");setCopyStatus("manual");setCopyEditing(v=>!v);
 }
 async function saveDraft(auto=false){if(!req||req.id!==selected||busy||writeLock.current||!draftLoaded)return;const serial=editSerial.current;writeLock.current=true;setBusy(true);setError("");if(!auto)setNote("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/draft",{version:req.version,draft_revision:revision,fields:form},"PUT");setRevision(result.draft_revision||0);setRows(old=>old.map(row=>row.id===req.id?{...row,...result}:row));if(editSerial.current===serial)setDirty(false);setAutoSavePaused(false);setNote(auto?"Cambios guardados automáticamente.":"Borrador guardado.");if(!auto)window.dispatchEvent(new Event("galant-network-changed"));}catch(e){setAutoSavePaused(true);fail(e);}finally{writeLock.current=false;setBusy(false);}}
 useEffect(()=>{if(!dirty||autoSavePaused||busy||!draftLoaded||req?.id!==selected)return;const timer=window.setTimeout(()=>void saveDraft(true),1200);return()=>window.clearTimeout(timer);},[dirty,autoSavePaused,busy,draftLoaded,req,selected,form,revision]);
 useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue="";};window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn);},[dirty]);
 function choose(id:string){if(id===selected||busy)return;if(dirty&&!window.confirm("Hay cambios sin guardar. ¿Cambiar de solicitud de todas formas?"))return;setSelected(id);}
 async function publish(e:React.FormEvent){e.preventDefault();if(!req||!canPublish||writeLock.current)return;if(!window.confirm("¿Enviar esta vacante REAL a la Bolsa Nacional de Empleo? Quedará sometida a la validación de BNE."))return;writeLock.current=true;setBusy(true);setError("");setNote("");try{
  const payload:Record<string,unknown>={...form,catalog_environment:"PRODUCTION",version:req.version,draft_revision:revision,confirmed:true};
  for(const k of ["idOcupacion","idNivelCargo","experienciaRequerida","idDiasPublicacion","idTipoContrato","idTipoJornada","numeroPuestos","idRegion","idComuna","salary_clp","weekly_hours"])payload[k]=Number(form[k]);
  const result=await change<Row>("/bne/requirements/"+encodeURIComponent(req.id)+"/publish",payload);setNote(labels[result.state]||result.state);setRevision(result.draft_revision||0);setDirty(false);setConfirmed(false);await refresh();window.dispatchEvent(new Event("galant-network-changed"));
 }catch(e){
  fail(e);
  // The browser can lose the response after GALANT has durably reserved the send.
  // Do not leave an apparently confirmed form that can immediately submit again.
  setConfirmed(false);
  try{await refresh();setNote("Se actualizó el estado registrado en GALANT. Revisa el resultado antes de enviar otra vez.");}
  catch{setConnectionStatusError(true);setNote("No se pudo comprobar el estado del envío. Actualiza la conexión antes de continuar.");}
 }finally{writeLock.current=false;setBusy(false);}}
 async function recoverPublication(){
  if(!admin||!current||current.state!=="uncertain"||busy||writeLock.current||!absenceConfirmed||!/^[A-Za-z0-9][A-Za-z0-9_.:/-]{2,99}$/.test(supportReference.trim()))return;
  const id=current.id;writeLock.current=true;setBusy(true);setError("");
  try{
   const result=await change<Row>("/bne/requirements/"+encodeURIComponent(id)+"/recover",{draft_revision:current.draft_revision||0,confirmation:"BNE_CONFIRMED_NOT_CREATED",support_reference:supportReference.trim()});
   setRevision(result.draft_revision||0);setConfirmed(false);setDraftLoaded(false);setSupportReference("");setAbsenceConfirmed(false);
   setRows(old=>old.map(row=>row.id===id?{...row,...result}:row));setConnectionEpoch(n=>n+1);
   setNote("Borrador recuperado. Revisa los catálogos actualizados y confirma un nuevo envío.");await refresh();
  }catch(e){fail(e);}finally{writeLock.current=false;setBusy(false);}
 }
 async function loadReasons(){setError("");setBusy(true);try{setReasons(await net<Choice[]>("/bne/catalog/reasons?environment="+(current?.environment||"TEST")));}catch(e){fail(e);}finally{setBusy(false);}}
 async function retire(){if(!current||!reason||busy||!window.confirm("¿Confirmas retirar esta oferta BNE ("+(current.environment==="PRODUCTION"?"real":"histórica TEST")+")?"))return;setBusy(true);setError("");try{const result=await change<Row>("/bne/requirements/"+encodeURIComponent(current.id)+"/deactivate",{reason_id:Number(reason),confirmed:true});setNote(labels[result.state]||result.state);await refresh();window.dispatchEvent(new Event("galant-network-changed"));}catch(e){fail(e);}finally{setBusy(false);}}
 async function loadTrackingSummary(id:string,scope:string){try{const data=await net<NonNullable<typeof trackingSummary>>("/bne/requirements/"+encodeURIComponent(id)+"/tracking-summary");if(activeCandidateScope.current===scope)setTrackingSummary(data);}catch{if(activeCandidateScope.current===scope)setTrackingSummary(null);}}
 async function candidates(p:number){if(!selected||busy)return;const run=++candidateRun.current,scope=candidateScope,id=selected;setBusy(true);setError("");setPeople([]);setCandidateLoaded(false);try{const data=await net<{rows:Person[];last:boolean;page:number;total?:unknown}>("/bne/requirements/"+encodeURIComponent(id)+"/candidates?page="+p);if(run!==candidateRun.current||activeCandidateScope.current!==scope)return;setPeople(data.rows);setCandidateTotal(typeof data.total==="number"&&Number.isSafeInteger(data.total)&&data.total>=0?data.total:null);setLast(data.last);setPage(data.page);setCandidateLoaded(true);void loadTrackingSummary(id,scope);}catch(e){if(run===candidateRun.current&&activeCandidateScope.current===scope)fail(e);}finally{setBusy(false);}}
 // One read-only query on opening an active offer with a verified connection.
 useEffect(()=>{
   if(!current?.offer_id||busy||candidateAutoScope.current===candidateScope||["deactivated","cancelled","closing","close_uncertain","rejected"].includes(current.state)||!(current.environment==="PRODUCTION"?productionAllowed:testVerified))return;
   const timer=window.setTimeout(()=>{candidateAutoScope.current=candidateScope;void candidates(0);},250);
   return()=>window.clearTimeout(timer);
 },[candidateScope,current?.state,current?.offer_id,current?.environment,busy,productionAllowed,testVerified]);
 const stageLabels:Record<string,string>={received:"Recibido",reviewed:"Evaluado",shortlisted:"Preseleccionado",contacted:"Contactado",interviewed:"Entrevistado",approved:"Aprobado",documents:"Documentación",entered:"Ingreso informado",discarded:"Descartado"};
 const filteredPeople=people.filter(p=>p.name.toLocaleLowerCase("es-CL").includes(candidateQuery.trim().toLocaleLowerCase("es-CL"))&&(candidateStage==="all"||p.local_stage===candidateStage));
 return <section className="bne-center">
  <header className="bne-hero bne-compact-hero"><div className="bne-heading"><BriefcaseBusiness size={22}/><h2>Centro de empleo BNE</h2><small className="bne-module-version" title="Versión del servidor GALANT">{releaseVersion?`v${releaseVersion}`:""}</small></div><div className="bne-status">
  <span role="status" className={"bne-connection-indicator "+(connectionStatusError?"warning":productionVerified?"connected":"neutral")} title={connectionStatusError?"No fue posible consultar el estado":productionVerified?"Última verificación: "+new Date(productionVerified).toLocaleString("es-CL"):status?"Producción configurada; falta verificar":"Conexión pendiente"}>{productionVerified&&!connectionStatusError?<ShieldCheck size={15}/>:<Clock3 size={15}/>}{connectionStatusError?"Revisar conexión":productionVerified?"Conectado":status===null?"Comprobando…":status?"Configurado":"Sin conectar"}</span>
  {admin&&<button type="button" className="nw-btn bne-settings-button" aria-label={showConnection?"Cerrar configuración BNE":"Configurar conexión BNE"} title={showConnection?"Cerrar configuración":"Configuración BNE"} aria-expanded={showConnection} onClick={()=>setShowConnection(v=>!v)}><Settings2 size={18}/>{status!==null&&!productionVerified&&!testVerified&&!showConnection&&"Configurar"}</button>}</div></header>
  {admin&&showConnection&&<NetworkBneConnection onChanged={()=>{void refresh().catch(fail);setOptions({});setConfirmed(false);setConnectionEpoch(v=>v+1);}} onClose={()=>setShowConnection(false)}/>}
  <div className="bne-summary-line bne-counts" aria-label="Resumen de requerimientos">{[{name:"Borradores",n:rows.filter(r=>r.state==="draft").length},{name:"En validación",n:rows.filter(r=>r.state==="pending_validation").length},{name:"Requieren atención",n:rows.filter(r=>["rejected","uncertain","review_text","sending","closing","close_uncertain","close_rejected"].includes(r.state)).length}].map(v=><span key={v.name}><strong>{status===null?"—":v.n}</strong> {v.name}</span>)}</div>
  {status!==null&&catalogEnvironment==="NONE"&&<div className="bne-info">Puedes guardar borradores. Conecta BNE para completar los datos oficiales.</div>}
  {error&&<div role="alert" className="nw-error">{error}</div>}
  <div className="bne-workspace"><aside><div className="bne-list-head"><h3>Requerimientos BNE</h3><button className="nw-btn" aria-label="Actualizar" disabled={busy} onClick={()=>void refresh().catch(fail)}><RefreshCw size={15}/></button></div>{status!==null&&!rows.length&&<p>No hay solicitudes BNE. Selecciona el canal desde Central de publicaciones.</p>}<input className="bne-search" aria-label="Buscar requerimiento" placeholder="Buscar solicitud…" value={query} onChange={e=>setQuery(e.target.value)}/><select className="bne-search bne-kind-filter" aria-label="Filtrar tipo de búsqueda" value={kindFilter} onChange={e=>setKindFilter(e.target.value)}><option value="all">Todos los tipos</option><option value="contractor">Contratistas</option><option value="plant">Trabajadores de planta</option><option value="unclassified">Sin clasificar</option></select>{rows.length>0&&!shownRows.length&&<p>Sin coincidencias.</p>}{shownRows.map(row=><button type="button" disabled={busy} key={row.id} aria-pressed={selected===row.id} className={"bne-list-item "+(selected===row.id?"selected":"")} onClick={()=>choose(row.id)}><strong>{row.title}</strong><small>{row.specialty}</small>{kindLabels[rowKind(row)]&&<small className="bne-kind-tag">{kindLabels[rowKind(row)]}</small>}<span>{labels[row.state]||row.state}</span></button>)}</aside>
  <main>{status===null ? (!error && <p role="status">Consultando requerimientos…</p>) : !current?<div className="bne-info">Selecciona un requerimiento para gestionarlo.</div>:<><div className="bne-detail-heading"><h3>{current.title}</h3><small>{labels[current.state]||current.state}{current.offer_code&&" · Código "+current.offer_code}</small></div>{current.http_status&&<small className="bne-http">Respuesta API: {current.http_status}</small>}
   {current.state==="uncertain"&&<section className="bne-info" aria-label="Recuperación de publicación BNE">
    <h4>La publicación aún no está confirmada</h4>
    <p>{current.http_status===500?"BNE informó un error interno. También puede deberse a un identificador de catálogo inexistente.":"No se recibió una confirmación válida de creación."} La oferta podría existir. No se enviará otra automáticamente.</p>
    {current.correlation_id&&<p>Referencia técnica BNE: <code>{current.correlation_id}</code></p>}
    <button type="button" className="nw-btn" disabled={diagnosticBusy} onClick={()=>void diagnosePublication()}>{diagnosticBusy?"Comprobando catálogos…":"Diagnosticar error de publicación"}</button>
    {diagnosticError&&<p role="alert">{diagnosticError}</p>}
    {diagnostic&&<div role="status" className="bne-info">
      <strong>{diagnostic.catalog_checks.some(c=>c.status==="not_found"||c.status==="missing"||c.status==="ambiguous")?"Hay datos del envío que requieren corrección":diagnostic.catalog_checks.every(c=>c.status==="valid")?"Los ocho identificadores existen en los catálogos consultados":"No fue posible comprobar todos los catálogos"}</strong>
      <p>{diagnostic.audit_found?"Registro del intento encontrado.":"No se encontró el registro técnico de este intento."} {diagnostic.error_code?"Código BNE: "+diagnostic.error_code+". ":""}{diagnostic.reason?"Motivo técnico: "+diagnostic.reason+". ":""}{diagnostic.stage?"Etapa: "+(diagnostic.stage==="offer"?"Creación de oferta":"Autenticación")+". ":""}{diagnostic.company_matches===false?"La empresa actual no coincide con la del intento.":""}</p>
      {diagnostic.catalog_checks.map(c=><p key={c.field}><strong>{cats.find(([,field])=>field===c.field)?.[2]||c.field}:</strong> {c.value||"Sin valor"} {c.label?" · "+c.label:""} — {({valid:"Válido",missing:"Falta valor",not_found:"No existe",ambiguous:"Ambiguo",unverified:"No comprobado"} as Record<string,string>)[c.status]||c.status}</p>)}
      {diagnostic.payload_metadata?<div><strong>Datos técnicos del envío</strong><p>Publicación: {String(diagnostic.payload_metadata.fechaInicioPublicacion||"—")} · Incorporación: {String(diagnostic.payload_metadata.fechaIncorporacion||"—")}</p><p>Vacantes: {String(diagnostic.payload_metadata.numeroPuestos??"—")} · Invitaciones: {String(diagnostic.payload_metadata.numeroInvitaciones??"—")} · Caracteres del aviso: {String(diagnostic.payload_metadata.descripcion_length??"—")}</p></div>:<p>Este intento es anterior al registro detallado del envío. No es posible comprobar sus parámetros finales desde el historial.</p>}
      <p>Esta revisión es de solo lectura. Si los catálogos son válidos, BNE debe revisar la referencia técnica y confirmar si se creó la oferta. No se repetirá el envío automáticamente.</p>
    </div>}
    <p>Comprueba la oferta en el portal de empresas BNE o solicita a soporte la confirmación de que no se creó. Si existe, no repitas el envío.</p>
    <button type="button" className="nw-btn" disabled={busy} onClick={()=>void refresh().catch(fail)}>Actualizar estado en GALANT</button>
    {admin&&current.environment==="PRODUCTION"&&<div>
     <label>Referencia de confirmación de soporte BNE <input value={supportReference} maxLength={100} onChange={e=>setSupportReference(e.target.value)} placeholder="N° de caso o referencia"/></label>
     <label><input type="checkbox" checked={absenceConfirmed} onChange={e=>setAbsenceConfirmed(e.target.checked)}/> BNE confirmó que esta oferta no fue creada.</label>
     <button type="button" className="nw-btn" disabled={busy||!absenceConfirmed||!productionAllowed||!/^[A-Za-z0-9][A-Za-z0-9_.:/-]{2,99}$/.test(supportReference.trim())} onClick={()=>void recoverPublication()}>Recuperar borrador y revisar datos</button>
    </div>}
   </section>}
  {["draft","rejected"].includes(current.state)&&(!req||req.id!==selected||!draftLoaded)&&<div className="bne-loading" role="status"><span className="bne-spinner"/> Preparando solicitud…</div>}
  {["draft","rejected"].includes(current.state)&&req?.id===selected&&draftLoaded&&<form ref={formRef} className="bne-form bne-smart-form" onSubmit={publish}>
    <div className="bne-actionbar bne-inline-actions"><div className="bne-action-copy"><strong>{isContractor?"Búsqueda interna":catalogEnvironment==="PRODUCTION"?"Publicación BNE":"Conexión pendiente"}</strong><span role="status">{busy?"Procesando…":isContractor?"Red de Obras / Facebook":copyBusy?"Preparando redacción…":blockers[0]||(dirty?"Guarda los cambios para continuar.":!confirmed?"Confirma los datos laborales.":"Lista para enviar.")}</span></div><div className="bne-action-buttons"><small role="status" title={note}>{busy?"Procesando…":dirty?(autoSavePaused?"Sin guardar":"Guardando pronto"):(note||"Guardado")}</small>{dirty&&<button type="button" className="nw-btn" disabled={busy} onClick={()=>void saveDraft()}>Guardar</button>}{!isContractor&&<button type="submit" className="nw-btn nw-primary" disabled={!canPublish}>Publicar en BNE</button>}</div></div>
    <fieldset className={"bne-kind bne-kind-compact bne-validation-"+fieldState("search_kind")}><legend>Tipo de búsqueda {groupLabel(["search_kind"])}</legend><div className="bne-kind-options">{[{id:"plant",label:"Trabajador de planta"},{id:"contractor",label:"Contratista"}].map(kind=><label key={kind.id} className={searchKind===kind.id?"chosen":""}><input type="radio" id={kind.id==="plant"?fieldId("search_kind"):fieldId("search_kind")+"-contractor"} aria-invalid={fieldState("search_kind")==="invalid"} aria-describedby="bne-kind-hint" name="bne-search-kind" value={kind.id} checked={searchKind===kind.id} onChange={()=>update("search_kind",kind.id)}/>{kind.label}</label>)}</div><small id="bne-kind-hint" className="bne-validation-text invalid">{!searchKind?"Selecciona un tipo de búsqueda.":""}</small></fieldset>
    <div className="bne-review-line"><div><small>Obra</small><strong>{req.site}</strong></div><div><small>Ubicación {!isContractor&&groupLabel(["idRegion","idComuna"])}</small><strong>{locationName}</strong></div><div><small>Especialidad / vacantes {!isContractor&&groupLabel(["idOcupacion","idNivelCargo","numeroPuestos"])}</small><strong>{req.specialty} · {req.workers}</strong></div></div>
    {isContractor?<div className="bne-compact-hint">Solicitud de contratista guardada en GALANT. Gestiona la difusión comercial desde Central de publicaciones / Red de Obras; BNE no recibe esta modalidad.</div>:<>
    <div className="bne-review-line bne-labor-line"><div><small>Remuneración {salaryKnown?"por revisar":"sugerida"} {groupLabel(["salary_clp","codigoRangoSalarial"])}</small><strong>{money}</strong></div><div><small>Contrato / jornada {groupLabel(["idTipoContrato","idTipoJornada","weekly_hours"])}</small><strong>{catalogName("contracts","idTipoContrato")} · {form.weekly_hours||"—"} h</strong>{form.idTipoContrato&&form.idTipoContrato===contractChoice(options.contracts,"obra")&&<small>Predeterminado: obra o faena</small>}</div><div><small>Inicio / experiencia {groupLabel(["fechaIncorporacion","fechaInicioPublicacion","experienciaRequerida","idDiasPublicacion"])}</small><strong>{form.fechaIncorporacion||"Por definir"} · {form.experienciaRequerida!==undefined&&form.experienciaRequerida!==""?form.experienciaRequerida+" años":"Por definir"}</strong></div><button type="button" className="nw-btn" onClick={()=>setAdvanced(v=>!v)} aria-expanded={advanced}>{advanced?"Cerrar edición":"Editar datos"}</button></div>
    {catalogLoading&&<small role="status">Consultando catálogos BNE…</small>}{catalogError&&<div role="alert" className="nw-error">No se completaron los catálogos. <button type="button" className="nw-btn" onClick={()=>setConnectionEpoch(v=>v+1)}>Reintentar</button></div>}
    <section className="bne-validation-summary" aria-label="Validación de la oferta">
      {!searchKind||invalidFields.length>0?<div className="bne-validation-error" role="status"><strong>! {!searchKind?invalidFields.length+1:invalidFields.length} datos por corregir</strong><div className="bne-validation-links">{!searchKind&&<button type="button" onClick={()=>guide("search_kind")}>Tipo de búsqueda →</button>}{invalidFields.map(([field,label])=><button key={field} type="button" onClick={()=>guide(field)}>{label} →</button>)}</div></div>:pendingFields.length===0&&<small className="bne-validation-text valid" role="status">✓ Datos válidos. Confirma las condiciones reales antes de publicar.</small>}
      {pendingFields.length>0&&<small className="bne-validation-text pending" role="status">· {pendingFields.length} datos por verificar. {catalogLoading?"Cargando catálogos…":catalogEnvironment==="NONE"?"Conecta BNE.":"Revisa la disponibilidad de los catálogos."}</small>}
      {blockers.filter(b=>!b.startsWith("Falta: ")&&!b.startsWith("Selecciona el tipo")&&!b.startsWith("Cargando")&&!b.startsWith("Preparando")).map(b=><small key={b} className="bne-validation-text invalid">! {b}</small>)}
    </section>
    {catalogEnvironment==="PRODUCTION"&&<label className="bne-confirm"><input id="bne-confirm-publication" type="checkbox" checked={confirmed} disabled={busy||blockers.length>0} onChange={e=>setConfirmed(e.target.checked)}/> Confirmo las condiciones laborales y autorizo la publicación real. <small className={"bne-validation-text "+(confirmed?"valid":"invalid")}>{confirmed?"✓ Confirmado":"! Falta confirmar"}</small></label>}
    <div className="bne-fields" aria-label="Condiciones laborales pendientes y edición">
      {(advanced||!validField("salary_clp")||touched.includes("salary_clp"))&&<label>Remuneración bruta mensual (CLP)<input {...fieldProps("salary_clp")} type="number" min={defaults?.salary||1} value={form.salary_clp||""} onChange={e=>update("salary_clp",e.target.value)}/><small>Valor sugerido: mínimo vigente o preferencia guardada; confirma el sueldo real.</small>{fieldHint("salary_clp")}</label>}
      {(advanced||fieldState("weekly_hours")==="invalid")&&<label>Jornada ordinaria completa<input {...fieldProps("weekly_hours")} readOnly value={(form.weekly_hours||"—")+" horas semanales"}/>{fieldHint("weekly_hours")}{defaults&&!validField("weekly_hours")&&<button type="button" className="nw-btn" onClick={()=>update("weekly_hours",String(defaults.hours))}>Usar jornada vigente</button>}</label>}
      {(advanced||fieldState("numeroPuestos")==="invalid")&&<label>Vacantes de la solicitud<input {...fieldProps("numeroPuestos")} readOnly value={form.numeroPuestos||""}/>{fieldHint("numeroPuestos")}{req&&!validField("numeroPuestos")&&<button type="button" className="nw-btn" onClick={()=>update("numeroPuestos",String(req.workers))}>Recuperar vacantes</button>}</label>}
      {cats.filter(([,field])=>advanced||(catalogEnvironment!=="NONE"&&!catalogLoading&&(!validField(field)||touched.includes(field)))).map(([key,field,label])=><label key={key}>{label}<select {...fieldProps(field)} disabled={!(options[key]?.length)} value={form[field]||""} onChange={e=>update(field,e.target.value)}><option value="">{catalogEnvironment==="NONE"?"Conecta BNE para cargar":catalogLoading?"Cargando…":"Seleccionar"}</option>{(options[key]||[]).filter(opt=>field!=="idNivelCargo"||!incompatibleLevel(opt.nombre,!!preparation?.conditions?.manual_trade)).map(opt=><option key={opt.id} value={field==="codigoRangoSalarial"?opt.codigo:opt.id}>{opt.nombre}</option>)}</select>{field==="idTipoContrato"&&<small>Por defecto: obra o faena. Cambia solo si la contratación real exige otro tipo.</small>}{fieldHint(field)}</label>)}
      {(advanced||!validField("experienciaRequerida")||touched.includes("experienciaRequerida"))&&<label>Años de experiencia requeridos<input {...fieldProps("experienciaRequerida")} type="number" min={0} max={80} placeholder="0 si no exige experiencia" value={form.experienciaRequerida||""} onChange={e=>update("experienciaRequerida",e.target.value)}/><button type="button" className="nw-btn" onClick={()=>update("experienciaRequerida","0")}>Sin experiencia requerida</button>{fieldHint("experienciaRequerida")}</label>}
      {(advanced||!validField("fechaIncorporacion")||touched.includes("fechaIncorporacion"))&&<label>Fecha de incorporación<input {...fieldProps("fechaIncorporacion")} type="date" min={defaults?.today} value={form.fechaIncorporacion||""} onChange={e=>update("fechaIncorporacion",e.target.value)}/><button type="button" className="nw-btn" disabled={!defaults} onClick={()=>defaults&&update("fechaIncorporacion",defaults.today)}>Incorporación inmediata</button>{fieldHint("fechaIncorporacion")}</label>}
      {(advanced||!validField("fechaInicioPublicacion")||touched.includes("fechaInicioPublicacion"))&&<label>Inicio de publicación<input {...fieldProps("fechaInicioPublicacion")} type="date" min={defaults?.today} value={form.fechaInicioPublicacion||""} onChange={e=>update("fechaInicioPublicacion",e.target.value)}/>{fieldHint("fechaInicioPublicacion")}</label>}
    </div>

    </>}
    {!isContractor&&<section className="bne-copy-panel" aria-label="Aviso público" aria-busy={copyBusy}>
      <div className="bne-copy-head"><div><strong>Aviso público {groupLabel(["tituloOferta","descripcionOferta"])}</strong><small role="status" style={{display:"block"}}>{copyBusy?"Preparando redacción…":copyStatus==="retry"?"Redacción pendiente · reintento automático":copyStatus==="ai"?"Redacción de IA local":copyStatus==="automatic"?"Redacción preparada automáticamente":copyStatus==="manual"?"Edición manual": "Revisa el contenido antes de publicar"}</small></div><button type="button" className="nw-btn" onClick={editPublicCopy} aria-expanded={copyEditing}>{copyEditing?"Terminar edición":"Editar aviso"}</button></div>
      {copyEditing||!validField("tituloOferta")||!validField("descripcionOferta")?<><label>Título<input {...fieldProps("tituloOferta")} maxLength={100} value={form.tituloOferta||""} onChange={e=>update("tituloOferta",e.target.value)}/>{fieldHint("tituloOferta")}</label><label>Descripción pública<textarea {...fieldProps("descripcionOferta")} maxLength={1800} rows={5} value={form.descripcionOferta||""} onChange={e=>update("descripcionOferta",e.target.value)}/>{fieldHint("descripcionOferta")}</label></>:<div className="bne-copy-text"><strong>{form.tituloOferta||"Sin título"}</strong><p style={{whiteSpace:"pre-wrap"}}>{form.descripcionOferta||"Descripción pendiente."}</p></div>}
      {copyError&&<small role="status">{copyError}</small>}
    </section>}
    {!isContractor&&<button type="button" className="nw-btn bne-preview-toggle" aria-expanded={preview} onClick={()=>setPreview(v=>!v)}>{preview?"Ocultar vista previa":"Vista previa completa"}</button>}
    {!isContractor&&preview&&<div className="bne-poster" aria-label="Vista previa gráfica del aviso, no se envía a BNE"><span>GALANT · OPORTUNIDAD LABORAL</span><h3>{form.tituloOferta||"Nueva oportunidad"}</h3><p>{options.communes?.find(o=>String(o.id)===form.idComuna)?.nombre||preparation?.location?.commune||preparation?.public_location||"Ubicación por confirmar"} · {req.workers} vacantes</p><strong>{form.weekly_hours||"—"} horas semanales · {form.salary_clp?Number(form.salary_clp).toLocaleString("es-CL",{style:"currency",currency:"CLP"}):"Sueldo por confirmar"}</strong><p>{form.descripcionOferta}</p><small>Vista previa interna · no constituye publicación BNE</small></div>}
    {!isContractor&&defaults&&!defaults.salary_current&&<small role="alert">Administración debe verificar el sueldo mínimo vigente.</small>}
    
    {!isContractor&&preparation?.can_remember&&advanced&&<button type="button" className="nw-btn" disabled={!canRemember||busy} onClick={()=>void remember()}>Recordar datos para esta obra y oficio</button>}
  </form>}
  {current.offer_id&&["pending_validation","review_text","close_rejected","close_uncertain"].includes(current.state)&&<div className="bne-info"><h4>Retirar oferta {current.environment==="PRODUCTION"?"real":"histórica TEST"}</h4><p>La búsqueda en GALANT no retira automáticamente el aviso de BNE.</p><button type="button" className="nw-btn" disabled={busy||!(current.environment==="PRODUCTION"?productionAllowed:testVerified||status)} onClick={()=>void loadReasons()}>Cargar motivos oficiales</button>{reasons.length>0&&<div className="nw-row"><select aria-label="Motivo de retiro BNE" value={reason} onChange={e=>setReason(e.target.value)}><option value="">Seleccionar motivo</option>{reasons.map(item=><option key={item.id} value={item.id}>{item.nombre}</option>)}</select><button type="button" className="nw-btn" disabled={!reason||busy} onClick={()=>void retire()}>Desactivar oferta</button></div>}</div>}
  {current.offer_id&&<div className="bne-candidates"><h4><Users size={18}/> Postulantes de esta oferta {candidateTotal!==null&&<span>· {candidateTotal} informados por BNE</span>}</h4>{!["deactivated","cancelled","closing","close_uncertain","rejected"].includes(current.state)&&<BneCandidateSync key={candidateScope} requirementId={selected} onSynced={()=>void loadTrackingSummary(selected,candidateScope)}/>}<p>Consulta de la oferta {current.environment==="PRODUCTION"?"real":"histórica TEST"} al abrir esta oferta si la conexión está verificada. El seguimiento interno conserva etapas y notas, no copia los CV ni contactos.</p><button className="nw-btn" disabled={busy||!(current.environment==="PRODUCTION"?productionAllowed:testVerified||status)} onClick={()=>void candidates(0)}>{candidateLoaded?"Actualizar postulantes":"Consultar postulantes"}</button>{trackingSummary&&<div className="bne-info"><strong>{trackingSummary.tracked} con seguimiento · {trackingSummary.reported_entries}/{trackingSummary.required} ingresos informados</strong><p>{trackingSummary.stale24} sin gestión 24–48 h · {trackingSummary.stale48} sin gestión 48 h o más. Solo candidatos con historial local.</p><button type="button" className="nw-btn" onClick={()=>void loadTrackingSummary(selected,candidateScope)}>Actualizar indicadores</button></div>}
  {candidateLoaded&&<div className="nw-row"><input className="bne-search" aria-label="Filtrar postulantes de esta página" placeholder="Buscar por nombre…" value={candidateQuery} onChange={e=>setCandidateQuery(e.target.value)}/><select className="bne-search" aria-label="Filtrar etapa de esta página" value={candidateStage} onChange={e=>setCandidateStage(e.target.value)}><option value="all">Todas las etapas</option>{Object.entries(stageLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select><small>{filteredPeople.length} de {people.length} en esta página</small></div>} {candidateLoaded&&!people.length&&<p>No hay postulantes en esta página.</p>}{candidateLoaded&&people.length>0&&!filteredPeople.length&&<p>Sin coincidencias en esta página.</p>}{filteredPeople.map(person=>{const digits=(person.phone||"").replace(/\D/g,"");const phone=digits.length===9?"56"+digits:digits;return <article key={person.id}><strong>{person.name}</strong><span>{typeof person.fit==="number"?person.fit+"% coincidencia informada por BNE":"Coincidencia no informada por BNE"}</span><p>Seguimiento: {stageLabels[person.local_stage||""]||"Sin evaluación interna"} · {person.last_activity_at?"Última gestión: "+new Date(person.last_activity_at).toLocaleDateString("es-CL"):"Sin fecha de gestión informada"}</p><div className="nw-row">{/^569\d{8}$/.test(phone)&&<><a className="nw-btn" href={"tel:+"+phone}><Phone size={14}/> Llamar</a><a className="nw-btn" href={"https://wa.me/"+phone} target="_blank" rel="noreferrer">WhatsApp</a></>}{person.email&&validEmail(person.email)&&<a className="nw-btn" href={"mailto:"+person.email}><Mail size={14}/> Correo</a>}{Number.isSafeInteger(person.person_id)&&Number(person.person_id)>0&&<a className="nw-btn" href={"/api/v1/network/bne/requirements/"+encodeURIComponent(selected)+"/candidates/"+String(person.person_id)+"/cv"} download>CV BNE (PDF)</a>}</div>{person.person_id&&Number.isSafeInteger(person.person_id)&&person.person_id>0&&<BneCandidateTracking key={selected+":"+current.environment+":"+current.offer_id+":"+person.person_id+":"+page} requirementId={selected} personId={person.person_id} page={page} bneStage={person.bne_stage} contractStarted={person.contract_started} contractFields={[person.employer_signature,person.worker_signature,person.contract_step,person.contract_state]} onChanged={(stage,at)=>{if(activeCandidateScope.current!==candidateScope)return;setPeople(old=>old.map(p=>p.person_id===person.person_id?{...p,local_stage:stage,last_activity_at:at}:p));void loadTrackingSummary(selected,candidateScope);}}/>}</article>;})}
  {candidateLoaded&&<div className="nw-row"><button className="nw-btn" disabled={busy||page===0} onClick={()=>void candidates(page-1)}>Anterior</button><button className="nw-btn" disabled={busy||last} onClick={()=>void candidates(page+1)}>Siguiente</button></div>}</div>}
  </>}</main></div>
 </section>;
}
