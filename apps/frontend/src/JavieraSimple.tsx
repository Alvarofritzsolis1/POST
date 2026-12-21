import {useEffect,useMemo,useRef,useState,useCallback,lazy,Suspense} from "react";
import {ArrowLeft,CheckCircle2,ClipboardList,Download,Eye,FileSpreadsheet,FileText,FolderOpen,Loader2,Settings2,ShieldAlert,ShieldCheck} from "lucide-react";
import JavieraRoleSelect from "./JavieraRoleSelect";
import JavieraNotice from "./JavieraNotice";
import {request} from "./api";
import {parseEppDraft,serializeEppDraft,type EppChoice} from "./javiera-epp";

import "./javiera.css";
import "./javiera-simple.css";

const JavieraPdfViewer=lazy(()=>import("./JavieraPdfViewer"));

type Origin="operational"|"documentary";
type Company={id:string;site_id:string;name:string;rut:string;origin:Origin;details?:Record<string,string>;source_contractor_id?:string|null};
type Person={id:string;name:string;rut:string;origin:Origin;details?:Record<string,string>;source_worker_id?:string|null};
type Sources={sites:{id:string;name:string}[];companies:Company[];
  operational_companies:Company[];people:Person[];operational_people:Person[]};
type Library={engine_available:boolean;documents:{code:string;state:string;ready:boolean;sheet:string}[]};
type RoleList={roles:{cargo:string}[]};
type Catalog={code:string;title:string;area:string;required_fields:string[]}[];
type Dossier={id:string;revision:number;site_id?:string;company_id?:string;person_id?:string|null;relationship?:"contractor"|"subcontractor";parent_name?:string|null;shared?:Record<string,unknown>;selected_codes?:string[];document_data?:Record<string,Record<string,unknown>>};
type DossierLookup={found:boolean;dossier:Dossier|null;legacy_shared?:Record<string,unknown>|null};
type DocumentStatus={elapsed_ms?:number;template_revision?:number;engine?:string;workbook_sha256?:string|null;code:string;status:string;can_issue:boolean;reason:string;missing_fields:string[];
  blocking_errors:string[];last_issue_id?:string|null;quality?:{pages:number;warnings:string[];page_sizes:number[][];rendered_pages:number;paper_profile_checked?:boolean;irl_event_date_verified?:boolean;print_repairs?:{sheet:string;area:string;method:string;requires_visual_review:boolean}[];print_scope?:{sheet:string;explicit_area:boolean;areas:string[];paper_code:string|null;orientation:string|null;explicit_margins:boolean;manual_breaks:number}[];page_details?:{page:number;size_pt:number[];min_font_pt:number|null;text_margins_pt:number[]|null;possible_overlap:boolean}[]}};
type Batch={issued:number;results:{code:string;ok:boolean;id?:string;reason?:string}[];
  pdf_url?:string|null;package_error?:string|null};
type LocalPreview={url:string;signature:string;elapsedMs:number;cacheHit:boolean;code:string};
const EMPTY:Sources={sites:[],companies:[],operational_companies:[],people:[],operational_people:[]};
const LABELS:Record<string,string>={
  labor_contract:"Contrato de trabajo",transfer_addendum:"Anexo de traslado",
  extension_addendum:"Anexo de prórroga",sworn_declaration:"Declaración jurada",
  internal_rules_receipt:"Recepción de reglamento interno",ppe_delivery:"Entrega de EPP",
  irl:"Información de riesgos laborales (IRL)",pts:"Procedimiento de trabajo seguro",
  pts_receipt:"Recepción de PTS",induction:"Inducción de prevención",
};
const ORDER=Object.keys(LABELS);
// Metadata deliberately kept small: Modo Simple never imports the old editor.
const FIELDS:Record<string,string[]>={
  labor_contract:["contract.start","contract.end","contract.salary","contract.hours",
    "extra.worker_address","extra.afp","extra.health_provider","extra.representative_name",
    "extra.representative_rut","extra.employer_address"],
  transfer_addendum:["contract.transfer_date","extra.destinations","extra.transport_allowance"],
  extension_addendum:["contract.end","contract.new_end"],
  sworn_declaration:["extra.representative_name","extra.representative_rut",
    "extra.declaration_period","contract.declaration_reason"],
  internal_rules_receipt:["extra.regulation_version"],
  ppe_delivery:["event.epp_items"],
  irl:[],pts:["extra.representative_name","extra.representative_rut"],
  pts_receipt:["event.pts_version"],
  induction:["event.induction_topics","extra.employer_phone","extra.employer_address"],
};
const FIELDMETA:Record<string,{label:string;type?:string}>={
  "contract.start":{label:"Fecha de ingreso",type:"date"},
  "contract.end":{label:"Fecha de término",type:"date"},
  "contract.new_end":{label:"Nueva fecha de término",type:"date"},
  "contract.transfer_date":{label:"Fecha de traslado",type:"date"},
  "contract.salary":{label:"Sueldo base",type:"number"},
  "contract.hours":{label:"Jornada semanal",type:"number"},
  "contract.declaration_reason":{label:"Motivo de la declaración"},
  "extra.representative_name":{label:"Nombre del representante legal"},
  "extra.representative_rut":{label:"RUT del representante legal"},
  "extra.representative_nationality":{label:"Nacionalidad del representante"},
  "extra.worker_nationality":{label:"Nacionalidad del trabajador"},
  "extra.worker_address":{label:"Domicilio del trabajador"},
  "extra.worker_commune":{label:"Comuna del trabajador"},
  "extra.worker_birthdate":{label:"Fecha de nacimiento",type:"date"},
  "extra.worker_marital_status":{label:"Estado civil"},
  "extra.worker_phone":{label:"Teléfono del trabajador"},
  "extra.worker_email":{label:"Correo del trabajador"},
  "extra.employer_phone":{label:"Teléfono de la empresa"},
  "extra.employer_address":{label:"Domicilio de la empresa"},
  "extra.employer_commune":{label:"Comuna de la empresa"},
  "extra.employer_city":{label:"Ciudad de la empresa"},
  "extra.site_address":{label:"Dirección de obra"},
  "extra.destinations":{label:"Destinos autorizados"},
  "extra.transport_allowance":{label:"Asignación de transporte"},
  "extra.regulation_version":{label:"Versión del reglamento interno"},
  "extra.declaration_period":{label:"Período de declaración"},
  "extra.afp":{label:"AFP"},
  "extra.health_provider":{label:"Previsión de salud"},
  "extra.payment_frequency":{label:"Frecuencia de pago"},
  "extra.bank_account":{label:"Datos de la cuenta de pago"},
  "event.epp_items":{label:"Elementos de protección personal"},
  "event.pts_version":{label:"Versión del PTS"},
  "event.induction_topics":{label:"Temas de inducción"},
  "event.print_notes":{label:"Observaciones para impresión"},
};
const base="/javiera/v166";
function deep(values:Record<string,string>):Record<string,unknown>{
  const root:Record<string,unknown>={};
  Object.entries(values).forEach(([key,val])=>{
    if(!val.trim())return;
    const parts=key.split(".");
    if(parts.length===2){
      const obj=(root[parts[0]]||{}) as Record<string,string>;
      obj[parts[1]]=val.trim();root[parts[0]]=obj;
    }else root[key]=val.trim();
  });
  return root;
}
const today=()=>{
  const d=new Date();
  return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
};
function friendly(error:unknown):string{
  if(!(error instanceof Error))return "No pudimos preparar este documento. Revisa los datos.";
  try{
    const value=JSON.parse(error.message) as {detail?:string|{reason?:string;missing_fields?:string[]}};
    if(typeof value.detail==="string")return value.detail;
    if(value.detail?.reason)return value.detail.reason;
  }catch{/* ordinary error */}
  return error.message.replace(/Error HTTP \d+/g,"No se pudo completar la solicitud");
}
function csrf():string{
  return document.cookie.split("; ").find(x=>x.startsWith("galant_post_csrf="))?.split("=")[1]||"";
}
async function previewPdf(id:string,code:string,revision:number):Promise<{blob:Blob;cacheHit:boolean}>{
  const response=await fetch("/api/v1/javiera/v166/preview",{
    method:"POST",credentials:"include",cache:"no-store",
    headers:{"Content-Type":"application/json","X-CSRF-Token":csrf()},
    body:JSON.stringify({dossier_id:id,code,expected_revision:revision})
  });
  if(!response.ok){
    const body=await response.json().catch(()=>null) as
      {detail?:{reason?:string;missing_fields?:string[]}|string}|null;
    const detail=body?.detail;
    throw new Error(typeof detail==="string"?detail:
      detail?.reason||"Falta completar o aprobar el documento para generar la vista previa.");
  }
  if(!response.headers.get("Content-Type")?.includes("application/pdf"))
    throw new Error("El servidor no devolvió un PDF válido.");
  const blob=await response.blob();
  if(blob.size<8||(await blob.slice(0,5).text())!=="%PDF-")throw new Error("El servidor no devolvió un PDF válido.");
  return {blob,cacheHit:response.headers.get("X-Galant-Cache")==="hit"};
}
async function downloadPdf(url:string,fileName:string):Promise<void>{
  const response=await fetch(url,{credentials:"include",cache:"no-store"});
  if(!response.ok)throw new Error("El PDF fue emitido, pero no se pudo descargar. Reintenta desde el historial.");
  const blob=await response.blob();
  if(blob.size<8||(await blob.slice(0,5).text())!=="%PDF-")
    throw new Error("El servidor no devolvió un PDF válido.");
  const objectUrl=URL.createObjectURL(blob);
  const link=document.createElement("a");link.href=objectUrl;link.download=fileName;
  document.body.appendChild(link);link.click();link.remove();
  window.setTimeout(()=>URL.revokeObjectURL(objectUrl),30000);
}
const token=(x:{origin:string;id:string})=>x.origin+":"+x.id;
function locate<T extends {origin:string;id:string}>(values:T[],key:string):T|undefined{
  return values.find(value=>token(value)===key);
}

export default function JavieraSimple({onConfig,onBack}:{onConfig?:()=>void;onBack?:()=>void}){
  const [source,setSource]=useState<Sources>(EMPTY);
  const [library,setLibrary]=useState<Library|null>(null);
  const [headerOffset,setHeaderOffset]=useState(90);
  const exportPanel=useRef<HTMLElement>(null);
  const previewPanel=useRef<HTMLElement>(null);
  const revealResults=useRef(false);
  useEffect(()=>{
    const header=document.querySelector(".topbar");
    if(!header)return;
    const observer=new ResizeObserver(()=>setHeaderOffset(header.getBoundingClientRect().height+12));
    observer.observe(header);return ()=>observer.disconnect();
  },[]);
  const [roles,setRoles]=useState<string[]>([]);
  const [catalog,setCatalog]=useState<Catalog>([]);
  const [eppOptions,setEppOptions]=useState<EppChoice[]>([]);
  const [mode,setMode]=useState<"new"|"existing"|null>(null);
  const [documentSearch,setDocumentSearch]=useState("");
  const [verified,setVerified]=useState<DocumentStatus[]>([]);
  const [site,setSite]=useState("");
  const [companyToken,setCompanyToken]=useState("");
  const [companyId,setCompanyId]=useState("");
  const [personToken,setPersonToken]=useState("");
  const [personId,setPersonId]=useState("");
  const [role,setRole]=useState("");
  const [showNewCompany,setShowNewCompany]=useState(false);
  const [showNewPerson,setShowNewPerson]=useState(false);
  const [newCompany,setNewCompany]=useState({name:"",rut:""});
  const [newPerson,setNewPerson]=useState({name:"",rut:""});
  const [code,setCode]=useState("irl");
  const [selectedCodes,setSelectedCodes]=useState<string[]>(["irl"]);
  const [date,setDate]=useState(today);
  const [documentDates,setDocumentDates]=useState<Record<string,string>>({});
  const [filter,setFilter]=useState("");
  const [extras,setExtras]=useState<Record<string,string>>({});
  const [verifiedNoWorkers,setVerifiedNoWorkers]=useState(false);
  const [missing,setMissing]=useState<string[]>([]);
  const [reasons,setReasons]=useState<string[]>([]);
  const [showExtras,setShowExtras]=useState(false);
  const [busy,setBusy]=useState(false);
  const [booting,setBooting]=useState(true);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const dismissFeedback=useCallback(()=>{setError("");setNotice("");},[]);
  const [preview,setPreview]=useState<LocalPreview|null>(null);
  const [qualityHistory,setQualityHistory]=useState<{id:string;revision:number;created_at:string;documents:DocumentStatus[]}[]>([]);
  const [qualityLoading,setQualityLoading]=useState(false);
  const [issued,setIssued]=useState("");
  const [individualDownloads,setIndividualDownloads]=useState<{code:string;url:string}[]>([]);
  const [history,setHistory]=useState<{issues:{id:string;code:string;issued_at:string}[];
    legacy_issues:{id:string;code:string;issued_at:string}[]}|null>(null);
  const [historyLoading,setHistoryLoading]=useState(false);
  const current=useRef<{signature:string;dossier:Dossier}|null>(null);
  const generation=useRef(0);
  const actionLock=useRef(false);
  const revealPreview=useCallback(()=>{previewPanel.current?.scrollIntoView({block:"start",behavior:"instant"});},[]);
  const previewRef=useRef<LocalPreview|null>(null);
  useEffect(()=>{previewRef.current=preview;},[preview]);
  useEffect(()=>()=>{if(previewRef.current)URL.revokeObjectURL(previewRef.current.url);},[]);
  const companies=useMemo(()=>{
    const linked=new Set(source.companies.map(c=>c.source_contractor_id).filter(Boolean));
    return [...source.companies,...source.operational_companies.filter(c=>!linked.has(c.id))]
      .filter(c=>c.site_id===site&&(c.name+" "+c.rut).toLocaleLowerCase("es").includes(filter.toLocaleLowerCase("es")));
  },[source,site,filter]);
  const people=useMemo(()=>{
    const linked=new Set(source.people.map(p=>p.source_worker_id).filter(Boolean));
    return [...source.people,...source.operational_people.filter(p=>!linked.has(p.id))];
  },[source]);
  const selectedCompany=locate(companies,companyToken);
  const selectedPerson=locate(people,personToken);
  const layout=library?.documents.find(x=>x.code===code);
  const eppDraft=useMemo(()=>parseEppDraft(extras["event.epp_items"]||"",eppOptions),[extras,eppOptions]);
  const workerless=selectedCodes.length===1&&selectedCodes[0]==="sworn_declaration";
  const requiresEmployment=selectedCodes.includes("labor_contract");
  const employmentType=extras.employment_type||"";
  const requiresRole=selectedCodes.some(selected=>["irl","pts","pts_receipt","ppe_delivery","induction"].includes(selected));
  const ready=!!site&&!!companyToken&&!!companyId&&selectedCodes.length>0&&
    (!!personToken&&!!personId||workerless)&&!!code&&!!date&&
    selectedCodes.every(selected=>!!(documentDates[selected]??date))&&
    (!!role.trim()||!requiresRole)&&
    (workerless?verifiedNoWorkers:true);
  const signature=JSON.stringify({site,companyId,personId:workerless?null:personId,role,code,selectedCodes,date,documentDates,extras,verifiedNoWorkers});
  const formSignature=useRef(signature);
  formSignature.current=signature;
  function resetPreview(){
    setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return null;});
    setQualityHistory([]);setIssued("");setIndividualDownloads([]);setMissing([]);setReasons([]);setVerified([]);setNotice("");setError("");
  }
  // Al cambiar una ficha se invalidan pruebas PDF anteriores; NO se borra
  // el aviso de guardado que acaba de mostrar la acción de alta o corrección.
  useEffect(()=>{
    setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return null;});
    setQualityHistory([]);setIssued("");setIndividualDownloads([]);setMissing([]);setReasons([]);setVerified([]);setError("");
  },[signature]);
  useEffect(()=>{
    if(!revealResults.current)return;
    revealResults.current=false;
    if(!verified.length||current.current?.signature!==signature)return;
    const invalid=exportPanel.current?.parentElement?.querySelector<HTMLElement>('[aria-invalid="true"]');
    if(invalid){
      invalid.scrollIntoView({block:"center",behavior:"instant"});
      invalid.focus({preventScroll:true});
    }else if(window.matchMedia("(max-width:900px)").matches){
      exportPanel.current?.scrollIntoView({block:"start",behavior:"instant"});
    }
  },[verified,signature]);
  useEffect(()=>{
    let active=true;
    void Promise.all([
      request<Sources>(base+"/sources"),
      request<Library>(base+"/templates/status"),
      request<RoleList>("/javiera/v194/roles"),
      request<Catalog>("/javiera/catalog"),
      request<EppChoice[]>("/javiera/epp/catalog"),
    ]).then(([s,l,r,c,epp])=>{
      if(!active)return;
      setSource(s);setLibrary(l);setRoles(r.roles.map(x=>x.cargo));setCatalog(c);
      setEppOptions(epp);
    }).catch(e=>{if(active)setError(friendly(e));})
      .finally(()=>{if(active)setBooting(false);});
    return ()=>{active=false;};
  },[]);
  function chooseMode(next:"new"|"existing"){
    generation.current+=1;
    setMode(next);setSite("");setFilter("");setSource(old=>({...old,people:[],operational_people:[]}));
    setCompanyToken("");setCompanyId("");setPersonToken("");setPersonId("");
    setNewCompany({name:"",rut:""});setNewPerson({name:"",rut:""});
    setShowNewCompany(next==="new");setShowNewPerson(false);setRole("");
    setCode(next==="new"?"labor_contract":"irl");
    setSelectedCodes(next==="new"?["labor_contract"]:[]);
    setDocumentSearch("");setExtras({});setDate(today());setDocumentDates({});setVerifiedNoWorkers(false);
    current.current=null;resetPreview();
  }
  function fillShared(shared:Record<string,unknown>|null|undefined){
    if(!shared)return;
    const filled:Record<string,string>={};
    for(const section of ["extra","event","contract"]){
      const values=shared[section];
      if(values&&typeof values==="object"&&!Array.isArray(values))
        for(const [key,value] of Object.entries(values as Record<string,unknown>))
          if(value!==undefined&&value!==null&&typeof value!=="object")
            filled[section+"."+key]=String(value);
    }
    const employment=shared.employment_type;
    if(employment==="dependiente"||employment==="independiente")filled.employment_type=employment;
    setExtras(filled);
    if(typeof shared.role==="string")setRole(shared.role);
    const event=shared.event as Record<string,unknown>|undefined;
    if(event&&typeof event.date==="string")setDate(event.date.slice(0,10));
  }
  async function recoverExisting(siteId:string,contractorId:string,workerId:string|null,index:number){
    const params=new URLSearchParams({site_id:siteId,company_id:contractorId});
    if(workerId)params.set("person_id",workerId);
    const data=await request<DossierLookup>(base+"/dossiers/lookup?"+params);
    if(index!==generation.current)return;
    current.current=null;
    if(data.found&&data.dossier){
      fillShared(data.dossier.shared);
      const codes=(data.dossier.selected_codes||[]).filter(code=>ORDER.includes(code));
      if(!selectedCodes.length&&codes.length){setSelectedCodes(codes);setCode(codes[0]);}
      const recoveredDates:Record<string,string>={};
      const sharedEvent=data.dossier.shared?.event as Record<string,unknown>|undefined;
      const common=typeof sharedEvent?.date==="string"?sharedEvent.date.slice(0,10):today();
      for(const [selected,fields] of Object.entries(data.dossier.document_data||{})){
        const event=fields.event as Record<string,unknown>|undefined;
        if(typeof event?.date==="string"&&event.date.slice(0,10)!==common)recoveredDates[selected]=event.date.slice(0,10);
      }
      setDocumentDates(recoveredDates);
      const sworn=data.dossier.document_data?.sworn_declaration;
      setVerifiedNoWorkers(sworn?.verified_no_workers===true);
      current.current={signature:"",dossier:data.dossier};
      setNotice("Ficha anterior recuperada. Revisa los datos antes de emitir documentos.");
    }else if(data.legacy_shared){
      fillShared(data.legacy_shared);
      setNotice("Datos anteriores recuperados para esta empresa y trabajador. Se conservarán al preparar el expediente.");
    }else{
      setNotice("Empresa y trabajador seleccionados. Completa solo los datos que falten.");
    }
  }
  async function changeSite(value:string){
    const index=++generation.current;
    setSite(value);setCompanyToken("");setCompanyId("");setPersonToken("");setPersonId("");
    setRole("");setFilter("");setExtras({});setDate(today());setDocumentDates({});setVerifiedNoWorkers(false);
    setShowNewCompany(mode==="new");setShowNewPerson(false);
    setSource(old=>({...old,people:[],operational_people:[]}));
    current.current=null;
    try{
      const loaded=await request<Sources>(base+"/sources"+
        (value?"?site_id="+encodeURIComponent(value):""));
      if(index===generation.current)setSource(loaded);
    }catch(e){if(index===generation.current)setError(friendly(e));}
  }
  async function changeCompany(value:string){
    const index=++generation.current;
    setCompanyToken(value);setCompanyId("");setPersonToken("");setPersonId("");
    setExtras({});setRole("");setDate(today());setDocumentDates({});setVerifiedNoWorkers(false);
    current.current=null;setShowNewPerson(false);setVerified([]);
    if(!value)return;
    const item=locate([...source.companies,...source.operational_companies],value);
    if(!item)return;
    setBusy(true);setError("");
    try{
      const linked=await request<Company>(base+"/companies",{
        method:"POST",body:JSON.stringify({
          site_id:site,origin:item.origin,source_id:item.id
        })
      });
      if(index!==generation.current)return;
      setCompanyId(linked.id);
      const loaded=await request<Sources>(base+"/sources?site_id="+encodeURIComponent(site)+
        "&company_id="+encodeURIComponent(linked.id));
      if(index!==generation.current)return;
      setSource(loaded);setCompanyToken(token(linked));
      if(linked.details)fillShared({extra:linked.details});
      if(workerless)await recoverExisting(site,linked.id,null,index);
    }catch(e){if(index===generation.current)setError(friendly(e));}
    finally{if(index===generation.current)setBusy(false);}
  }
  async function changePerson(value:string){
    const index=++generation.current;
    setPersonToken(value);setPersonId("");setRole("");setExtras({});setDate(today());setDocumentDates({});
    setVerifiedNoWorkers(false);current.current=null;setVerified([]);
    if(!value)return;
    const item=locate(people,value);
    if(!item||!companyId)return;
    setBusy(true);setError("");
    try{
      const linked=await request<Person>(base+"/people",{
        method:"POST",body:JSON.stringify({
          company_id:companyId,origin:item.origin,source_id:item.id
        })
      });
      if(index!==generation.current)return;
      setPersonId(linked.id);setPersonToken(token(linked));
      if(linked.details?.role)setRole(linked.details.role);
      await recoverExisting(site,companyId,linked.id,index);
    }catch(e){if(index===generation.current)setError(friendly(e));}
    finally{if(index===generation.current)setBusy(false);}
  }
  async function createCompany(){
    if(!site||!newCompany.name.trim()||!newCompany.rut.trim()){
      setError("Indica la obra, razón social y RUT para preparar documentos.");return;
    }
    const index=++generation.current;
    setBusy(true);setError("");
    try{
      const company=await request<Company>(base+"/companies",{
        method:"POST",body:JSON.stringify({
          site_id:site,origin:"new",name:newCompany.name.trim(),rut:newCompany.rut.trim()
        })
      });
      const loaded=await request<Sources>(base+"/sources?site_id="+encodeURIComponent(site)+
        "&company_id="+encodeURIComponent(company.id));
      if(index!==generation.current)return;
      setSource(loaded);setCompanyToken(token(company));setCompanyId(company.id);
      setPersonToken("");setPersonId("");setRole("");setShowNewCompany(false);
      setShowNewPerson(true);setNewCompany({name:"",rut:""});
      current.current=null;
      setNotice("Empresa guardada solo en Proyecto Javiera. No se registró en GALANT operativo.");
    }catch(e){if(index===generation.current)setError(friendly(e));}
    finally{if(index===generation.current)setBusy(false);}
  }
  async function createPerson(){
    if(!companyId||!newPerson.name.trim()||!newPerson.rut.trim()){
      setError("Indica nombre y RUT del trabajador para su ficha documental.");return;
    }
    const index=++generation.current;
    setBusy(true);setError("");
    try{
      const person=await request<Person>(base+"/people",{
        method:"POST",body:JSON.stringify({
          company_id:companyId,origin:"new",name:newPerson.name.trim(),rut:newPerson.rut.trim()
        })
      });
      const loaded=await request<Sources>(base+"/sources?site_id="+encodeURIComponent(site)+
        "&company_id="+encodeURIComponent(companyId));
      if(index!==generation.current)return;
      setSource(loaded);setPersonToken(token(person));setPersonId(person.id);
      setRole("");setExtras({});setDate(today());setDocumentDates({});setVerifiedNoWorkers(false);setShowNewPerson(false);setNewPerson({name:"",rut:""});
      current.current=null;
      setNotice("Trabajador guardado solo en Proyecto Javiera. No se asignó a una obra operativa.");
    }catch(e){if(index===generation.current)setError(friendly(e));}
    finally{if(index===generation.current)setBusy(false);}
  }
  async function refreshIdentity(kind:"company"|"person"){
    const id=kind==="company"?companyId:personId;
    if(!id)return;
    setBusy(true);setError("");
    try{
      await request(base+"/"+(kind==="company"?"companies":"people")+"/"+
        encodeURIComponent(id)+"/refresh-source",{method:"POST"});
      const loaded=await request<Sources>(base+"/sources?site_id="+encodeURIComponent(site)+
        "&company_id="+encodeURIComponent(companyId));
      setSource(loaded);
      current.current=null;
      resetPreview();
      setNotice("Datos documentales actualizados desde GALANT. La siguiente vista previa será recalculada.");
    }catch(e){setError(friendly(e));}
    finally{setBusy(false);}
  }
  async function loadHistory(){
    setHistoryLoading(true);setError("");
    try{
      setHistory(await request<{issues:{id:string;code:string;issued_at:string}[];
        legacy_issues:{id:string;code:string;issued_at:string}[]}>(base+"/history"));
    }catch(e){setError(friendly(e));}
    finally{setHistoryLoading(false);}
  }
  function selectDocuments(next:string[],active:string){
    const companyOnly=next.length===1&&next[0]==="sworn_declaration";
    if(companyOnly!==workerless){
      // Company declarations and worker records never share entered data.
      current.current=null;
      setPersonToken("");setPersonId("");setRole("");setExtras({});
      setDate(today());setDocumentDates({});setVerifiedNoWorkers(false);
      setShowNewPerson(false);
      setNotice(companyOnly?"Declaración de empresa: completa sus datos propios.":"Selecciona nuevamente el trabajador.");
    }
    setSelectedCodes(next);setCode(active);setShowExtras(false);
  }
  function changeDocument(value:string){selectDocuments([value],value);}
  function toggleDocument(value:string,checked:boolean){
    const others=selectedCodes.filter(selected=>selected!=="sworn_declaration");
    const next=value==="sworn_declaration"?(checked?[value]:[]):
      checked?[...new Set([...others,value])]:others.filter(selected=>selected!==value);
    selectDocuments(next,checked?value:next.includes(code)?code:next[0]||"irl");
  }
  async function prepare():Promise<Dossier|null>{
    if(!ready){setError("Completa empresa, trabajador, cargo cuando corresponda y selecciona un documento.");return null;}
    const previous=current.current;
    const sameIdentity=previous&&previous.dossier.site_id===site&&previous.dossier.company_id===companyId&&
      (previous.dossier.person_id||null)===(workerless?null:personId);
    if(sameIdentity&&previous.signature===signature)return previous.dossier;
    const shared=deep({...extras,role,"event.date":date});
    // Persist an explicit clearing too. The server merges fields from earlier revisions.
    if(requiresEmployment)shared.employment_type=employmentType;
    const dossier=await request<Dossier>(base+"/dossiers",{
      method:"POST",body:JSON.stringify({
        site_id:site,company_id:companyId,person_id:workerless?null:personId,
        relationship:sameIdentity?previous.dossier.relationship||"contractor":"contractor",
        parent_name:sameIdentity?previous.dossier.parent_name||null:null,selected_codes:selectedCodes,
        shared,document_data:Object.fromEntries(selectedCodes.map(selected=>[
          selected,{event:{date:documentDates[selected]??date},...(selected==="sworn_declaration"?{verified_no_workers:verifiedNoWorkers}:{})}
        ])),
        ...(sameIdentity&&{
          dossier_id:previous.dossier.id,
          expected_revision:previous.dossier.revision,
        }),
      })
    });
    current.current={signature,dossier};
    return dossier;
  }
  async function check(id:string,targetCode:string):Promise<boolean>{
    const result=await request<{documents:DocumentStatus[]}>(base+"/dossiers/"+id+"/eligibility");
    const item=result.documents.find(x=>x.code===targetCode);
    if(!item)throw new Error("El servidor no devolvió el estado del documento seleccionado. Vuelve a verificar.");
    if(item.can_issue){setMissing([]);setReasons([]);return true;}
    setVerified(old=>old.map(previous=>previous.code===targetCode?item:previous));
    setMissing((item.missing_fields||[]).filter(x=>!["worker.name","worker.rut","employer.name","employer.rut","site.name"].includes(x)));
    setError(item.reason||"Completa los antecedentes del documento.");
    setReasons([...new Set([item.reason,...(item.blocking_errors||[])].filter(Boolean))]);
    setShowExtras(true);
    return false;
  }
  async function verifyDocuments(){
    if(actionLock.current)return;actionLock.current=true;
    setBusy(true);setError("");setNotice("");setVerified([]);
    setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return null;});
    try{
      const dossier=await prepare();
      if(!dossier)return;
      const result=await request<{documents:DocumentStatus[];revision:number}>(base+"/dossiers/"+
        encodeURIComponent(dossier.id)+"/preflight?expected_revision="+dossier.revision,{method:"POST"});
      if(result.revision!==dossier.revision||result.documents.length!==selectedCodes.length||
        new Set(result.documents.map(item=>item.code)).size!==selectedCodes.length||
        selectedCodes.some(selected=>!result.documents.some(item=>item.code===selected)))
        throw new Error("La verificación no corresponde a toda la selección actual. Vuelve a verificar.");
      if(formSignature.current!==signature)return;
      revealResults.current=true;
      setVerified(result.documents);
      const unavailable=result.documents.filter(item=>!item.can_issue);
      setReasons(unavailable.filter(item=>item.missing_fields?.length).map(item=>
        (LABELS[item.code]||item.code)+": "+(item.reason||"Completa la ficha")));
      setMissing([...new Set(unavailable.flatMap(item=>item.missing_fields||[]))
        ].filter(key=>!["worker.name","worker.rut","employer.name","employer.rut","site.name"].includes(key)));
      if(unavailable.length){setShowExtras(true);setError("Ficha guardada. "+(unavailable[0].reason||"Revisa los documentos pendientes."));}
      setNotice(unavailable.length?
        "Ficha guardada. Revisa el estado de los documentos pendientes.":
        "Ficha guardada. Los documentos seleccionados están listos para generar.");
    }catch(e){setError(friendly(e));}
    finally{actionLock.current=false;setBusy(false);}
  }
  async function loadQualityHistory(){
    if(!current.current)return;
    setQualityLoading(true);setError("");
    try{
      const result=await request<{checks:typeof qualityHistory}>(base+"/dossiers/"+encodeURIComponent(current.current.dossier.id)+"/quality-history");
      if(formSignature.current===signature)setQualityHistory(result.checks);
    }catch(e){setError(friendly(e));}
    finally{setQualityLoading(false);}
  }
  async function recheckDocument(targetCode:string){
    if(actionLock.current)return;actionLock.current=true;setBusy(true);setError("");
    setVerified(old=>old.filter(item=>item.code!==targetCode));
    setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return null;});
    try{
      const dossier=await prepare();
      if(!dossier)return;
      const result=await request<{documents:DocumentStatus[];revision:number}>(base+"/dossiers/"+encodeURIComponent(dossier.id)+
        "/preflight?expected_revision="+dossier.revision+"&code="+encodeURIComponent(targetCode),{method:"POST"});
      if(result.revision!==dossier.revision||result.documents.length!==1||result.documents[0].code!==targetCode)
        throw new Error("La verificación no corresponde al documento solicitado.");
      if(formSignature.current!==signature)return;
      const checked=result.documents[0];
      setVerified(old=>[...old.filter(item=>item.code!==targetCode),checked]);
      if(!checked.can_issue)setError(checked.reason||"El documento requiere corrección.");
      else setNotice("Comprobación terminada para "+(LABELS[targetCode]||targetCode)+".");
      setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return null;});
      setQualityHistory([]);
    }catch(e){setError(friendly(e));}
    finally{actionLock.current=false;setBusy(false);}
  }
  async function run(action:"preview"|"download",targetCode:string){
    if(actionLock.current)return;actionLock.current=true;
    setBusy(true);setError("");setNotice("");
    let storedIssue=false;
    try{
      const previewSignature=signature+"|"+targetCode;
      // El servidor verifica la revisión publicada incluso si el expediente no cambió.
      const dossier=await prepare();
      if(!dossier)return;
      if(!await check(dossier.id,targetCode))return;
      if(action==="preview"){
        const start=performance.now();
        const {blob:pdf,cacheHit}=await previewPdf(dossier.id,targetCode,dossier.revision);
        const elapsed=performance.now()-start;
        if(formSignature.current!==signature)return;
        if(pdf.size===0)throw new Error("El PDF está vacío.");
        const url=URL.createObjectURL(pdf);
        setPreview(old=>{if(old)URL.revokeObjectURL(old.url);return {url,signature:previewSignature,elapsedMs:elapsed,cacheHit,code:targetCode};});
        setNotice((cacheHit?"Borrador recuperado":"Borrador generado")+" en "+
          (elapsed/1000).toFixed(1)+" s. No representa una firma o entrega realizada.");
      }else{
        const started=performance.now();
        const result=await request<{id:string;reused:boolean;cache_hit:boolean}>(base+"/issue",{
          method:"POST",body:JSON.stringify({dossier_id:dossier.id,code:targetCode,expected_revision:dossier.revision})
        });
        storedIssue=true;
        const url="/api/v1/javiera/v166/issues/"+encodeURIComponent(result.id)+"/pdf";
        setIssued(url);
        await downloadPdf(url,"GALANT-JAVIERA-"+targetCode+".pdf");
        const elapsed=((performance.now()-started)/1000).toFixed(1);
        setNotice((result.reused?"PDF vigente recuperado":"PDF emitido y descargado")+
          " en "+elapsed+" s. La emisión no equivale a firma ni entrega.");
      }
    }catch(e){
      const reason=friendly(e);
      setError(reason);
      if(!storedIssue)setVerified(old=>old.map(item=>item.code===targetCode?
        {...item,can_issue:false,reason,blocking_errors:[reason]}:item));
    }finally{actionLock.current=false;setBusy(false);}
  }
  async function issueSelected(){
    if(actionLock.current)return;actionLock.current=true;
    setBusy(true);setError("");setNotice("");
    try{
      const dossier=await prepare();
      if(!dossier)return;
      const codes=selectedCodes.filter(selected=>verified.find(item=>item.code===selected)?.can_issue);
      if(!codes.length)throw new Error("No hay documentos verificados para descargar.");
      const result=await request<Batch>(base+"/issue/batch",{
        method:"POST",body:JSON.stringify({dossier_id:dossier.id,codes,expected_revision:dossier.revision})
      });
      const issued=result.results.filter(item=>item.ok&&item.id);
      const failures=result.results.filter(item=>!item.ok);
      setIndividualDownloads(issued.map(item=>({code:item.code,url:"/api/v1/javiera/v166/issues/"+encodeURIComponent(item.id!)+"/pdf"})));
      if(failures.length)setVerified(old=>old.map(item=>{
        const failed=failures.find(result=>result.code===item.code);
        return failed?{...item,can_issue:false,reason:failed.reason||"Documento bloqueado",blocking_errors:[failed.reason||"Documento bloqueado"]}:item;
      }));
      if(!issued.length)throw new Error(failures.map(item=>item.reason).filter(Boolean).join(" · ")||
        "No se pudo emitir ninguno de los documentos.");
      if(result.pdf_url){
        setIssued(result.pdf_url);
        await downloadPdf(result.pdf_url,issued.length>1?"GALANT-JAVIERA-documentos.pdf":
          "GALANT-JAVIERA-"+issued[0].code+".pdf");
      }else{
        setIssued("");
      }
      setNotice(issued.length+(result.pdf_url?" documento(s) preparados para descarga.":" documento(s) emitidos. Descárgalos individualmente desde los enlaces disponibles.")+" La emisión no equivale a firma ni entrega."
        +(result.package_error?" "+result.package_error:"")
        +(failures.length?" Revisa los errores junto a los otros documentos.":""));
    }catch(e){setError(friendly(e));}
    finally{actionLock.current=false;setBusy(false);}
  }
  const fieldKeys=[...new Set(selectedCodes.flatMap(item=>FIELDS[item]||[]))];
  const auto=new Set(["role","event.date","worker.name","worker.rut","employer.name","employer.rut","site.name"]);
  const requiredCatalog=[...new Set(selectedCodes.flatMap(item=>
    catalog.find(x=>x.code===item)?.required_fields||[]))];
  const extraFields=[...new Set([...fieldKeys,...requiredCatalog,...missing])]
    .filter(x=>!auto.has(x)&&x.includes("."));
  const feedback=<JavieraNotice message={error||notice} error={!!error} onDismiss={dismissFeedback}/>;
  if(!mode)return <section className="jv-module" aria-label="Proyecto Javiera">
    <div className="jv-hero">
      <small>AUTOMATIZACIÓN DOCUMENTAL · GALANT</small>
      <h2>Proyecto JAVIERA</h2>
      <p>Una sola ficha para documentos laborales y prevención de riesgos. Primero indica si el contratista es nuevo o existente.</p>
    </div>
    {feedback}
    <div className="jv-mode-cards" aria-label="Tipo de contratista">
      <button type="button" disabled={busy} onClick={()=>chooseMode("new")}>
        <FolderOpen size={28}/>
        <strong>Contratista nuevo</strong>
        <span>Ingresa la empresa y el trabajador para preparar su documentación. No los registra en el módulo operativo de GALANT.</span>
      </button>
      <button type="button" disabled={busy} onClick={()=>chooseMode("existing")}>
        <ClipboardList size={28}/>
        <strong>Contratista existente</strong>
        <span>Elige una empresa registrada y recupera los datos anteriores de sus trabajadores y documentos.</span>
      </button>
    </div>
    {onConfig&&<button type="button" className="jv-inline-action" onClick={onConfig}>
      <Settings2 size={16}/> Editar formatos y matrices
    </button>}
    {onBack&&<button type="button" className="jv-back" onClick={onBack}><ArrowLeft size={16}/> Volver a GALANT</button>}
    <p className="jv-note">Los documentos preparados aquí no crean contratistas ni asignaciones operativas. La impresión no acredita firmas o entregas reales.</p>
  </section>;
  const selectedCatalog=catalog.filter(item=>selectedCodes.includes(item.code));
  const verifiedReady=verified.filter(item=>selectedCodes.includes(item.code)&&item.can_issue).length;
  const allVerified=selectedCodes.length>0&&verifiedReady===selectedCodes.length;
  const identityReady=!!site&&!!companyId&&(workerless||!!personId);
  const activeStep=!selectedCodes.length?0:!identityReady?1:2;
  const stepLabels=["Documentos","Empresa y trabajador","Verificar PDF"];
  const completedSteps=[selectedCodes.length>0,identityReady,allVerified];
  return <section className="jv-module jv-simple-workspace" aria-label="Proyecto Javiera" style={{"--jv-header-offset":headerOffset+"px"} as import("react").CSSProperties}>
    <header className="jv-compact-header">
      <div className="jv-hero-back-row">
        <button className="jv-back" type="button" disabled={busy} onClick={()=>{
          generation.current+=1;setMode(null);setSite("");setCompanyId("");setPersonId("");
          setCompanyToken("");setPersonToken("");setExtras({});current.current=null;resetPreview();
        }}><ArrowLeft size={17}/> Proyecto JAVIERA</button>
      </div>
      <div className="jv-compact-title"><small>{mode==="new"?"CONTRATISTA NUEVO":"CONTRATISTA EXISTENTE"}</small>
        <h2>Generación documental interactiva</h2></div>
      {onConfig&&<button type="button" disabled={busy} className="jv-back jv-compact-settings" onClick={onConfig}>
        <Settings2 size={16}/> Editar formatos y matrices
      </button>}
    </header>
    <ol className="jv-compact-steps" aria-label="Progreso documental">
      {stepLabels.map((label,index)=><li key={label} className={completedSteps[index]?"complete":index===activeStep?"current":""} aria-current={!allVerified&&index===activeStep?"step":undefined}>
        <span className="jv-step-number">{completedSteps[index]?<CheckCircle2 size={16} aria-hidden="true"/>:index+1}</span>
        <span>{label}<small>{index===0?(selectedCodes.length?"Selección realizada":"Pendiente"):index===1?(identityReady?"Identidad seleccionada":"Pendiente"):allVerified?"Todos listos":verified.length?"Revisar resultados":"Pendiente"}</small></span>
      </li>)}
    </ol>
    {feedback}
    {booting?<div className="jv-document-picker" role="status"><Loader2 size={18} className="jsm-spin"/> Cargando obras y plantillas…</div>:<>
      <section className="jv-document-picker" aria-label="Seleccionar documentos">
        <div className="jv-picker-heading">
          <div><small>PASO 1 · DOCUMENTOS</small><h3>¿Qué necesitas generar?</h3>
            <p>Marca uno o varios documentos. La ficha pedirá únicamente los datos correspondientes.</p>
          </div>
          <label>Buscar documento
            <input aria-label="Buscar documento" type="search" value={documentSearch}
              placeholder="IRL, EPP, contrato…" onChange={e=>setDocumentSearch(e.target.value)}/>
          </label>
        </div>
        <fieldset disabled={busy} className="jv-flow">
          <div className="jv-picker-actions">
            <button type="button" onClick={()=>{selectDocuments(ORDER.filter(x=>x!=="sworn_declaration"),"irl");}}>
              Seleccionar todos</button>
            <button type="button" onClick={()=>{selectDocuments(["irl","pts","pts_receipt","ppe_delivery","induction"],"irl");}}>
              Solo prevención</button>
            <button type="button" onClick={()=>{selectDocuments(ORDER.filter(x=>!["sworn_declaration","irl","pts","pts_receipt","ppe_delivery","induction"].includes(x)),"labor_contract");}}>
              Solo laborales</button>
            <button type="button" onClick={()=>selectDocuments([],"irl")}>Limpiar selección</button>
            <strong aria-live="polite" aria-atomic="true">{selectedCodes.length} seleccionados</strong>
          </div>
          <div className="jv-picker-grid">
            {catalog.filter(item=>(item.title+" "+item.code).toLocaleLowerCase("es").includes(documentSearch.toLocaleLowerCase("es")))
              .map(item=><label key={item.code} className={"jv-picker-card "+(["irl","pts","pts_receipt","ppe_delivery","induction"].includes(item.code)?"preventive ":"labor ")+(selectedCodes.includes(item.code)?"chosen":"")}>
                <input type="checkbox" checked={selectedCodes.includes(item.code)}
                  onChange={e=>toggleDocument(item.code,e.target.checked)}/>
                <span><b>{item.title}</b><small>{item.area||"Documento"}</small></span>
              </label>)}
          </div>
          {!catalog.length&&<p className="jv-hint" role="status">No se pudieron cargar los documentos disponibles.</p>}
        </fieldset>
      </section>
      <div className="jv-workspace">
        <div className="jv-form">
          <fieldset disabled={busy} className="jv-flow">
            <div className="jv-section">
              <h3>Paso 2 · Empresa y trabajador</h3>
              <label>Obra
                <select aria-label="Obra" value={site} onChange={e=>void changeSite(e.target.value)}>
                  <option value="">Selecciona una obra</option>
                  {source.sites.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
              {mode==="new"?(
                !companyId?<div className="jv-new-form">
                  <p>Completa la empresa para generar sus documentos. Este registro es exclusivo de Proyecto Javiera.</p>
                  <label>Razón social
                    <input required value={newCompany.name} placeholder="Nombre completo de la empresa"
                      onChange={e=>setNewCompany(old=>({...old,name:e.target.value}))}/>
                  </label>
                  <label>RUT de empresa
                    <input required value={newCompany.rut} placeholder="12.345.678-9"
                      onChange={e=>setNewCompany(old=>({...old,rut:e.target.value}))}/>
                  </label>
                  <button type="button" disabled={!site||!newCompany.name.trim()||!newCompany.rut.trim()}
                    onClick={()=>void createCompany()}>Guardar y continuar</button>
                  {!site&&<p role="status">Selecciona primero una obra.</p>}
                </div>:<div className="jv-new-form jv-company-confirmed" role="status">
                  <strong><CheckCircle2 size={16}/> Empresa registrada solo en Proyecto Javiera</strong>
                  <span>{selectedCompany?.name||"Empresa guardada"} · {selectedCompany?.rut||""}</span>
                  <p>Continúa con el trabajador. No necesitas crear la empresa en GALANT operativo.</p>
                </div>
              ):<>
                <label>Buscar empresa
                  <input aria-label="Buscar empresa" type="search" placeholder="Razón social o RUT"
                    value={filter} onChange={e=>setFilter(e.target.value)} disabled={!site}/>
                </label>
                <label>Empresa registrada
                  <select aria-label="Empresa registrada" value={companyToken} disabled={!site}
                    onChange={e=>void changeCompany(e.target.value)}>
                    <option value="">Selecciona una empresa de esta obra</option>
                    {companies.map(item=><option value={token(item)} key={token(item)}>
                      {item.name}{item.rut?" · "+item.rut:""}
                    </option>)}
                  </select>
                </label>
                {selectedCompany&&companyId&&<div className="jv-new-form jv-company-confirmed">
                  <strong><CheckCircle2 size={16}/> Datos de la empresa recuperados</strong>
                  <span>{selectedCompany.name} · {selectedCompany.rut||"RUT pendiente"}</span>
                </div>}
              </>}
              {companyId&&!workerless&&<>
                <label>Trabajador
                  <select aria-label="Trabajador" value={personToken} onChange={e=>void changePerson(e.target.value)}>
                    <option value="">Selecciona un trabajador de esta empresa</option>
                    {people.map(item=><option key={token(item)} value={token(item)}>
                      {item.name}{item.rut?" · "+item.rut:""}</option>)}
                  </select>
                </label>
                <button type="button" className="jv-inline-action"
                  onClick={()=>setShowNewPerson(old=>!old)}>
                  {showNewPerson?"Cerrar registro de trabajador":"+ Registrar trabajador nuevo"}
                </button>
                {showNewPerson&&<div className="jv-new-form">
                  <label>Nombre del trabajador
                    <input value={newPerson.name} placeholder="Nombre completo"
                      onChange={e=>setNewPerson(old=>({...old,name:e.target.value}))}/>
                  </label>
                  <label>RUT del trabajador
                    <input value={newPerson.rut} placeholder="12.345.678-9"
                      onChange={e=>setNewPerson(old=>({...old,rut:e.target.value}))}/>
                  </label>
                  <button type="button" disabled={!newPerson.name.trim()||!newPerson.rut.trim()}
                    onClick={()=>void createPerson()}>Guardar trabajador</button>
                </div>}
                <p className="jv-hint">{selectedPerson?"Trabajador: "+selectedPerson.name+" · "+(selectedPerson.rut||"RUT pendiente"):
                  "Selecciona o registra al trabajador. No se crean asignaciones en GALANT operativo."}</p>
              </>}
              {companyId&&workerless&&<p className="jv-hint">La declaración jurada se prepara a nivel de empresa, sin seleccionar trabajador.</p>}
              {companyId&&(selectedCompany?.source_contractor_id||selectedCompany?.origin==="operational")&&
                <button type="button" className="jv-inline-action" onClick={()=>void refreshIdentity("company")}>
                  Actualizar empresa desde GALANT</button>}
              {personId&&(selectedPerson?.source_worker_id||selectedPerson?.origin==="operational")&&
                <button type="button" className="jv-inline-action" onClick={()=>void refreshIdentity("person")}>
                  Actualizar trabajador desde GALANT</button>}
              {companyId&&!workerless&&<label>Cargo o especialidad {requiresRole&&<small>Obligatorio para los documentos de prevención seleccionados.</small>}
                <JavieraRoleSelect value={role} options={roles} onChange={setRole} disabled={busy}/>
              </label>}
              {requiresEmployment&&<label>Vínculo laboral
                <select aria-label="Vínculo laboral" value={employmentType} disabled={busy}
                  aria-invalid={(!employmentType&&verified.some(item=>item.code==="labor_contract"))||undefined}
                  onChange={e=>setExtras(old=>({...old,employment_type:e.target.value}))}>
                  <option value="">Por confirmar</option>
                  <option value="dependiente">Trabajador dependiente</option>
                  <option value="independiente">Trabajador independiente</option>
                </select>
                <small>El contrato de trabajo requiere confirmar un vínculo dependiente.</small>
              </label>}
            </div>
            <div className="jv-section">
              <h3>Datos de prevención y constancias</h3>
              <p>Una fecha rellenada no reemplaza una firma, capacitación o entrega real.</p>
              <label>Fecha efectiva del evento
                <input aria-label="Fecha efectiva del evento" type="date" value={date}
                  onChange={e=>setDate(e.target.value)}/>
              </label>
              {!!selectedCodes.length&&<details className="jv-date-details" open={selectedCodes.length===1&&documentDates[selectedCodes[0]]!==undefined?true:undefined}>
                <summary>Fechas por documento{selectedCodes.some(selected=>documentDates[selected]!==undefined)? " · fechas diferenciadas":""}</summary>
                <p>La fecha general se usa por defecto. Corrige aquí cada fecha efectiva si es distinta.</p>
                <div className="jv-paired">{selectedCodes.map(selected=><label key={selected}>{LABELS[selected]||selected}
                  <input type="date" aria-label={"Fecha de "+(LABELS[selected]||selected)} value={documentDates[selected]??date}
                    onChange={e=>setDocumentDates(old=>({...old,[selected]:e.target.value}))}/>
                </label>)}</div>
                <button type="button" className="jv-inline-action" onClick={()=>setDocumentDates({})}>Aplicar fecha general a todos</button>
              </details>}
              {workerless&&<label className="jv-check-line">
                <input type="checkbox" checked={verifiedNoWorkers}
                  onChange={e=>setVerifiedNoWorkers(e.target.checked)}/>
                Confirmo que la empresa no tiene trabajadores en el período declarado
              </label>}
            </div>
            {extraFields.length>0&&<div className="jv-section">
              <h3>Antecedentes de los documentos</h3>
              <p>Los antecedentes recuperados aparecen completados y puedes corregirlos aquí.</p>
              <div className="jv-paired">
              {extraFields.map(key=>{
                if(key==="event.epp_items")return <div key={key} className="jv-epp-editor">
                  <h4>EPP efectivamente entregados</h4>
                  {eppDraft.invalid.length>0&&<p className="jv-error">
                    Corrige el registro anterior: {eppDraft.invalid.join("; ")}
                    <button type="button" onClick={()=>setExtras(old=>({...old,"event.epp_items":""}))}>
                      Limpiar registro incorrecto</button>
                  </p>}
                  {eppOptions.map((item,i)=><label key={item.name}>
                    {item.name}
                    <input aria-label={"Cantidad de "+item.name} type="number" min={0}
                      max={item.max_quantity} step={1}
                      value={eppDraft.quantities[i]||0} disabled={!!eppDraft.invalid.length}
                      onChange={e=>{
                        const value=Number(e.target.value);
                        if(!Number.isInteger(value)||value<0||value>item.max_quantity)return;
                        const values=[...eppDraft.quantities];values[i]=value;
                        setExtras(old=>({...old,"event.epp_items":serializeEppDraft(eppOptions,values)}));
                      }}/>
                  </label>)}
                </div>;
                const meta=FIELDMETA[key];
                return <label key={key}>{meta?.label||key.replaceAll("."," · ")}
                  <input aria-invalid={missing.includes(key)&&!extras[key]}
                    type={meta?.type==="date"?"date":meta?.type==="number"?"number":"text"}
                    placeholder={missing.includes(key)?"Dato requerido para generar":""}
                    value={extras[key]||""}
                    onChange={e=>setExtras(old=>({...old,[key]:e.target.value}))}/>
                </label>;
              })}
              </div>
            </div>}
            {reasons.length>0&&<div className="jv-section" role="alert">
              <h3>Datos pendientes por corregir</h3>
              {reasons.map((reason,i)=><p className="jv-error" key={i}>{reason}</p>)}
            </div>}
            <div className="jv-actions">
              <button type="button" className="jv-primary" disabled={!ready||busy}
                onClick={()=>void verifyDocuments()}>
                {busy?"Comprobando…":"Guardar ficha y verificar"}
              </button>
              <span>{selectedCompany?.name||"Empresa pendiente"} · {selectedPerson?.name||"Sin trabajador seleccionado"}</span>
            </div>
          </fieldset>
        </div>
        <aside ref={exportPanel} className="jv-document-panel" aria-label="Documentos que puedes exportar a PDF">
          <div className="jv-panel-head jv-simple-panel-head">
            <div><small>DOCUMENTOS SELECCIONADOS</small>
            <h3>Preparar y generar PDF</h3></div>
            <p>{!companyId?"Primero registra o selecciona la empresa":
              !personId&&!workerless?"Selecciona o registra el trabajador":
              "Guarda y verifica la ficha para conocer los datos pendientes."}</p>
          </div>
          {verified.length>0&&<div className={"jv-validation-panel "+(allVerified?"jv-validation-ok":"jv-validation-warning")} role="status">
            <strong>{verifiedReady} de {selectedCodes.length} documentos listos</strong>
            <progress className="jv-real-progress" aria-label="Documentos listos" value={verifiedReady} max={Math.max(1,selectedCodes.length)}/>
            <p>{allVerified?"Puedes generar los documentos seleccionados.":"Revisa el estado de cada documento."}</p>
          </div>}
          {selectedCodes.length>1&&<button type="button" className="jv-primary jv-batch"
            disabled={!ready||busy||verifiedReady===0}
            onClick={()=>void issueSelected()}>
            {busy?"Generando…":"Descargar documentos listos"} ({verifiedReady})
          </button>}
          {!verified.length&&selectedCodes.length>0&&<p className="jv-hint">
            Guarda y verifica la ficha para actualizar la disponibilidad de cada PDF.
          </p>}
          {!selectedCodes.length&&<p className="jv-hint">Selecciona al menos un documento en el paso 1.</p>}
          <div className="jv-doc-groups">
            {selectedCatalog.map(item=>{
              const state=verified.find(x=>x.code===item.code);
              const errors=[...new Set((state?.blocking_errors||[]).map(value=>value.trim()).filter(value=>value&&value!==state?.reason?.trim()))];
              const templateError=state?.status==="BLOQUEADO_PLANTILLA";
              const temporary=state?.status==="ERROR_TEMPORAL";
              return <div className={"jv-doc-card "+(state?.can_issue?(state.quality?.warnings.length?"jv-card-warning":"jv-card-ok"):templateError?"jv-card-danger":state?"jv-card-warning":"")} key={item.code}>
                <div className="jv-doc-title">
                  <FileText size={16}/><b>{item.title}</b>
                </div>
                <p className={state?.can_issue&&!state.quality?.warnings.length?"jv-card-ready":"jv-hint"}>
                  {state?.can_issue&&<CheckCircle2 size={14} aria-hidden="true"/>} {state?(state.can_issue?(state.quality?.warnings.length?"PDF con advertencias":"Listo para PDF"):
                    templateError?"Error de plantilla":temporary?"Verificación interrumpida":"Pendiente de corrección"):
                    "Guarda la ficha para verificar el PDF"}</p>
                {state&&!state.can_issue&&<div className={templateError?"jv-card-problem":"jv-card-missing"} role="alert">
                  <strong>{templateError?"Documento bloqueado":temporary?"Intenta verificar nuevamente":"Completar información"}</strong>
                  {templateError?<><p>El documento no superó la revisión de la plantilla. No se puede emitir hasta corregirlo.</p>
                    <details className="jv-quality-details"><summary>Ver diagnóstico técnico</summary>
                      <p>{state.reason||"No se pudo validar la plantilla."}</p>
                      {errors.map(reason=><p key={reason}>{reason}</p>)}
                    </details></>:<><p>{state.reason||"Falta información para generar este documento."}</p>
                    {errors.map(reason=><p key={reason}>{reason}</p>)}</>}
                  {!!state.missing_fields?.length&&<ul className="jv-quality-fields">{[...new Set(state.missing_fields)].map(field=><li key={field}>{FIELDMETA[field]?.label||field}</li>)}</ul>}
                  {temporary&&<button type="button" disabled={!ready||busy} onClick={()=>void verifyDocuments()}>Volver a verificar</button>}
                </div>}
                {state?.can_issue&&state.quality&&<details className={"jv-quality-details "+(state.quality.warnings.length?"jv-quality-warning":"jv-quality-ok")}>
                  <summary>{state.quality.warnings.length?<ShieldAlert size={15}/>:<CheckCircle2 size={15}/>} {state.quality.warnings.length?"PDF con advertencias":"PDF comprobado"} · {state.quality.pages} {state.quality.pages===1?"página":"páginas"}</summary>
                  <p>{state.quality.rendered_pages} páginas renderizadas · dimensiones y límites de texto revisados.</p>
                  <p>{state.quality.paper_profile_checked?"Papel contrastado con perfil de impresión.":"Dimensiones medidas; confirma el tamaño de papel en la vista previa."}</p>
                  {state.quality.irl_event_date_verified&&<p>Fecha efectiva del encabezado IRL contrastada con C40.</p>}
                  {state.quality.print_repairs?.map(repair=><p key={repair.sheet}>Área de {repair.sheet} delimitada automáticamente: {repair.area}. Revisar antes de imprimir.</p>)}
                  {state.quality.print_scope?.map(scope=><p key={scope.sheet}>{scope.sheet}: {scope.explicit_area?"Área definida en Excel":"Área inferida por el motor"} · {scope.paper_code?"Papel definido en Excel":"Papel sin definir"}.</p>)}
                  {state.quality.page_details?.map(page=><p key={page.page}>Página {page.page}: {(page.size_pt[0]*25.4/72).toFixed(0)} × {(page.size_pt[1]*25.4/72).toFixed(0)} mm{page.min_font_pt!==null?" · letra mínima "+page.min_font_pt+" pt":""}</p>)}
                  {state.quality.warnings.length>0?<ul>{state.quality.warnings.map(warning=><li key={warning}>{warning}</li>)}</ul>:<p>Sin advertencias en estas comprobaciones. Revisa la presentación antes de imprimir.</p>}
                </details>}
                <div className="jv-card-actions jv-document-actions">
                  <button type="button" disabled={!ready||busy||!state?.can_issue}
                    onClick={()=>void run("preview",item.code)}>
                    <Eye size={14}/> Previsualizar</button>
                  <button type="button" disabled={!ready||busy||!state?.can_issue}
                    onClick={()=>void run("download",item.code)}>
                    <Download size={14}/> Descargar</button>
                </div>
              </div>;
            })}
          </div>
          <p className="jv-note">Los documentos anteriores conservan su historial. Generar no equivale a firma o recepción real.</p>
          <details className="jsm-extras">
            <summary>Historial de documentos emitidos</summary>
            <button type="button" disabled={historyLoading} onClick={()=>void loadHistory()}>
              {historyLoading?"Consultando…":"Consultar historial"}
            </button>
            {history&&<div className="jsm-history">
              {[...history.legacy_issues.map(item=>({...item,legacy:true})),
                ...history.issues.map(item=>({...item,legacy:false}))].map(item=><p key={item.id}>
                {LABELS[item.code]||item.code} · {item.issued_at.slice(0,10)} ·
                <a target="_blank" rel="noreferrer" href={(item.legacy?
                  "/api/v1/javiera/issued/":"/api/v1/javiera/v166/issues/")+
                  encodeURIComponent(item.id)+"/pdf"}> Abrir PDF</a>
              </p>)}
              {!history.legacy_issues.length&&!history.issues.length&&<p>No existen documentos emitidos.</p>}
            </div>}
          </details>
        </aside>
      </div>
      {!!verified.length&&<section className="jv-section jv-quality-center" aria-label="Centro de calidad documental">
        <h3>Centro de calidad documental</h3>
        <p>Controles automáticos por documento. La fidelidad al Excel y la impresión requieren comparación con la referencia autorizada.</p>
        {verified.map(item=><div className="jv-doc-card" key={item.code}>
          <h4>{LABELS[item.code]||item.code}</h4>
          <p>{!item.can_issue?"🔴 Bloqueado":item.quality?.warnings.length?"🟡 Con advertencias":"🟢 Controles automáticos aprobados"}</p>
          {!item.can_issue&&<p>{item.reason}</p>}
          <p>{item.elapsed_ms!==undefined?"Verificación en "+item.elapsed_ms.toFixed(0)+" ms":"Tiempo pendiente"} · Revisión de plantilla {item.template_revision??"pendiente"}</p>
          {item.workbook_sha256&&<p style={{overflowWrap:"anywhere"}}>SHA-256 del Excel utilizado {item.workbook_sha256}</p>}
          <p>Fórmulas y fidelidad visual {item.quality?.irl_event_date_verified?"con fecha del encabezado IRL verificada. Resto pendiente de contraste.":"pendientes de contraste completo."}</p>
          <button type="button" disabled={busy} onClick={()=>void recheckDocument(item.code)}>Volver a comprobar {LABELS[item.code]||item.code}</button>
          <button type="button" disabled={busy||!item.can_issue} onClick={()=>void run("preview",item.code)}>Ver PDF de {LABELS[item.code]||item.code}</button>
        </div>)}
        <button type="button" disabled={busy||qualityLoading} onClick={()=>void loadQualityHistory()}>{qualityLoading?"Cargando verificaciones…":"Consultar últimas 20 verificaciones"}</button>
        {qualityHistory.map(check=><details key={check.id}><summary>{new Date(check.created_at).toLocaleString("es-CL")} · Ficha revisión {check.revision}</summary>
          {check.documents.map(item=><p key={item.code}>{LABELS[item.code]||item.code} · {!item.can_issue?"Bloqueado":item.quality?.warnings.length?"Con advertencias":"Controles automáticos aprobados"} · {item.elapsed_ms?.toFixed(0)} ms</p>)}
        </details>)}
      </section>}
      {preview&&<section ref={previewPanel} className="jsm-preview" aria-label="Vista previa del PDF">
        <header><div><strong>BORRADOR · Sin firma ni entrega</strong><small>Vista previa PDF · {preview.cacheHit?"caché":"primera generación"} · {Math.round(preview.elapsedMs)} ms</small></div>
          <a href={preview.url} target="_blank" rel="noreferrer">Abrir PDF</a>
          <button type="button" className="jv-primary" disabled={busy} onClick={()=>void run("download",preview.code)}>
            <Download size={16}/> {busy?"Preparando…":"Emitir y descargar"}
          </button></header>
        <Suspense fallback={<p role="status">Cargando visor PDF…</p>}><JavieraPdfViewer onReady={revealPreview} onError={setError} url={preview.url} title={LABELS[preview.code]||preview.code}
          warnings={verified.find(item=>item.code===preview.code)?.quality?.warnings||[]}
          pageDetails={verified.find(item=>item.code===preview.code)?.quality?.page_details||[]}/></Suspense>
      </section>}
      {individualDownloads.length>0&&<section className="jv-section" aria-label="Documentos individuales emitidos">
        <h3>Documentos individuales disponibles</h3>
        {individualDownloads.map(item=><p key={item.code}><a href={item.url} target="_blank" rel="noreferrer">{LABELS[item.code]||item.code} · Abrir PDF</a></p>)}
      </section>}
      {issued&&<div className="jsm-issued" role="status">
        <CheckCircle2 size={19}/>
        <a target="_blank" rel="noreferrer" href={issued}>Abrir PDF generado</a>
        <small>Documento guardado en el historial privado.</small>
      </div>}
    </>}
  </section>;
}
