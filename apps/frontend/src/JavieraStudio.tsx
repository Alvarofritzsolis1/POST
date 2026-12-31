import {useEffect, useState} from "react";
import {ArrowLeft, ArrowRight, Building2, UserRound, Check, FileText, Plus, Save, Eye, AlertCircle, Settings2} from "lucide-react";
import {request} from "./api";
import {pdfName} from "./javiera-pdf-name";
import "./javiera-studio.css";
import JavieraHistory from "./JavieraHistory";
import JavieraRegulation from "./JavieraRegulation";

import JavieraStudioLayout from "./JavieraStudioLayout";
import JavieraStudioFormats from "./JavieraStudioFormats";
import JavieraStudioNewDossier from "./JavieraStudioNewDossier";
import JavieraContractorInduction from "./JavieraContractorInduction";
import JavieraCompanyRegulation from "./JavieraCompanyRegulation";
import JavieraCompanyPicker from "./JavieraCompanyPicker";
import JavieraBatch from "./JavieraBatch";
import {isWorkerDocument,IRL_ADMIN_FIELDS} from "./javiera-batch";
import type {CompanyContext} from "./JavieraCompanyPicker";
import JavieraPdfViewer,{JavieraLoading} from "./JavieraPdfViewer";
import type {Catalog,Content} from "./javiera-studio-types";

type Draft = {id:string;code:string;revision:number;content:Content;provenance:{prevention_reused?:boolean;format?:{role:string;activity:string;revision:number}|null;historical_template_revision:number|null;reference:null|{imported_sections:number;status:string;role:string}};status:{is_issued?:boolean;reusable_count?:number;hds_suggestion?:string;corrective_suggestion?:{task:string;hazard:string;risk:string;control:string};can_issue:boolean;locked_fields?:string[];warnings?:string[];missing_sections?:string[];missing_fields:string[];errors:string[];missing_blocks:number[]}};
type Dossier = {id:string;revision:number;site_id?:string;person_rut?:string;company_name:string;person_name:string|null;site_name:string;relationship?:string;shared?:{role?:string}};
const root="/javiera/studio";
const json=(method:string,data:unknown):RequestInit=>({method,body:JSON.stringify(data)});
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
const blank=(v:string|undefined)=>!v?.trim();
const searchKey=(value:string)=>value.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
const activityKey=(value:string)=>value.trim().replace(/\s+/g," ").toLowerCase();
const invalidDate=(type:string,value:string)=>{
  if(!value)return false;
  if(type==="month")return !/^[0-9]{4}-(0[1-9]|1[0-2])$/.test(value)||value.startsWith("0000");
  if(type!=="date")return false;
  const timestamp=Date.parse(value+"T00:00:00Z");
  return !/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith("0000")||
    !Number.isFinite(timestamp)||new Date(timestamp).toISOString().slice(0,10)!==value;
};
const documentHelp: Record<string, string> = {
  labor_contract: "Revisa los datos de la ficha y completa las condiciones pactadas.",
  transfer_addendum: "Indica el lugar anterior y las condiciones del traslado.",
  extension_addendum: "Revisa el contrato que se prorroga e indica la nueva fecha de término.",
  sworn_declaration: "Indica el período y los registros que revisaste para comprobar la ausencia de trabajadores.",
  internal_rules_receipt: "La recepción se prepara sin exigir la versión; identifícala al firmar.",
  irl: "Confirma solo los datos pendientes de la faena.",
  pts: "Ajusta la pauta a la actividad y a los controles de esta obra.",
  pts_receipt: "Puedes registrar procedimientos de GALANT o externos. Quien instruye se identifica al firmar.",
  induction: "Indica quién imparte la inducción y los temas que se abordarán.",
};

async function readDrafts(id:string){
  const results=new Map<string,Draft>();
  for(let offset=0;;offset+=100){
    const page=await request<Draft[]>(root+"/dossiers/"+encodeURIComponent(id)+"/drafts?offset="+offset+"&limit=100");
    for(const row of page){
      if(results.has(row.id))throw new Error("La lista cambió mientras se cargaba. Vuelve a abrir el expediente.");
      results.set(row.id,row);
    }
    if(page.length<100)return Array.from(results.values());
  }
}
export default function JavieraStudio({siteId="",onBack,initialView="select",initialCode,canIssue=true,canFormats=true,allowWorksiteCreate=true,showReturn=true,account}:{siteId?:string;onBack:()=>void;initialView?:"select"|"formats";initialCode?:string;canIssue?:boolean;canFormats?:boolean;allowWorksiteCreate?:boolean;showReturn?:boolean;account?:{email:string;onLogout:()=>void}}){
  const [catalog,setCatalog]=useState<Catalog[]>([]);
  const [dossiers,setDossiers]=useState<Dossier[]>([]);
  const [dossier,setDossier]=useState("");
  const [issuedPts,setIssuedPts]=useState<{folio:string;label:string;role?:string;date?:string}[]>([]);
  const [selected,setSelected]=useState<string[]>([]);
  const [drafts,setDrafts]=useState<Draft[]>([]);
  const [current,setCurrent]=useState<Draft|null>(null);
  const [content,setContent]=useState<Content|null>(null);
  const [step,setStep]=useState<"worker"|"company"|"select"|"dossier"|"edit"|"formats"|"induction"|"regulation">(initialCode==="induction"?"induction":initialView==="formats"?"formats":"worker");
  const [newWorker,setNewWorker]=useState(false);
  const [companyMode,setCompanyMode]=useState<"new"|"active">("active");
  const [companyContext,setCompanyContext]=useState<CompanyContext|null>(null);
  const [batchEdit,setBatchEdit]=useState(false);
  const [legacy,setLegacy]=useState(false);
  const [batchLocked,setBatchLocked]=useState(false);
  const [previewPdf,setPreviewPdf]=useState<{url:string;title:string;filename:string;issued:boolean}|null>(null);
  const [generating,setGenerating]=useState("");
  useEffect(()=>()=>{if(previewPdf)URL.revokeObjectURL(previewPdf.url)},[previewPdf]);
  const [previous,setPrevious]=useState<Draft[]>([]);
  const [equipment,setEquipment]=useState("");
  const companyOnly=selected.includes("sworn_declaration");
  const start=(mode:"new"|"active")=>{
    setLegacy(false);setBatchEdit(false);setCompanyMode(mode);setCompanyContext(null);setActivity("");setSelected([]);setNewWorker(mode==="new");setStep("company");setDossier("");
    setMessage("");setError("");
  };
  const chooseCompany=(next:CompanyContext)=>{
    setLegacy(false);setBatchEdit(false);setCompanyContext(next);setNewWorker(next.mode==="new");setSelected([]);setStep("select");setError("");setMessage("");
  };
  useEffect(()=>{document.querySelector(".js-studio")?.scrollIntoView({block:"start"})},[step]);
  const [mode,setMode]=useState<"data"|"design">("data");
  const [autoSave,setAutoSave]=useState(true);
  const [savingBackground,setSavingBackground]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [roleOverride,setRoleOverride]=useState("");
  const [commonTargets,setCommonTargets]=useState<string[]>([]);
  const [activity,setActivity]=useState("");
  const [reference,setReference]=useState(true);
  const [newDossier,setNewDossier]=useState(false);
  const [focusField,setFocusField]=useState("");
  const [onlyMissing,setOnlyMissing]=useState(false);
  const [pendingFilter,setPendingFilter]=useState<string[]>([]);
  const [fieldPaste,setFieldPaste]=useState<string|null>(null);
  const activeDossier=dossiers.find(d=>d.id===dossier);
  const dirty=!!(current&&content&&JSON.stringify(current.content)!==JSON.stringify(content));
  useEffect(()=>{
    let active=true;
    request<Catalog[]>(root+"/catalog")
      .then(c=>{if(active)setCatalog(c)})
      .catch(e=>{if(active)setError(errorText(e))});
    return()=>{active=false};
  },[]);
  useEffect(()=>{
    if(!dirty&&!fieldPaste&&!equipment.trim())return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[dirty,fieldPaste,equipment]);
  useEffect(()=>{if(focusField&&mode==="data"){document.getElementById("studio-"+focusField)?.focus();setFocusField("")}},[focusField,mode,onlyMissing]);
  const config=catalog.find(c=>c.code===current?.code);
  const fields=[...(config?.fields||[]),...(content?.extra_fields||[])].filter(
    f=>(!f.key.startsWith("extra.direct_contractor")||activeDossier?.relationship==="subcontractor"||!!content?.values[f.key])&&
      !(current?.code==="pts"&&activeDossier&&!activeDossier.person_name&&["worker.name","worker.rut"].includes(f.key))&&
      !(current?.code==="irl"&&f.key!=="event.hds_reference"&&IRL_ADMIN_FIELDS.has(f.key)&&!(activeDossier?.relationship==="subcontractor"&&/^extra\.(principal_|direct_contractor)/.test(f.key))));
  const paper=current?.code==="ppe_delivery"&&content?.values["event.epp_items"]?.startsWith("[ ]");
  const items=paper?content!.values["event.epp_items"].split("\n").map(line=>line.slice(4)):[];
  const required=(field:{key:string;required?:boolean})=>
    field.required!==false||
    (current?.code==="labor_contract"&&((field.key==="contract.end"&&content?.values["contract.kind"]==="plazo_fijo")||
    (field.key==="contract.work_scope_end"&&content?.values["contract.kind"]==="obra_faena")))||
    (activeDossier?.relationship==="subcontractor"&&/^extra\.(principal_|direct_contractor)/.test(field.key));
  const locked=(key:string)=>!!current?.status.locked_fields?.includes(key)||(key==="role"?
    !!(current?.provenance.reference?.role||current?.provenance.format?.role):
    key==="extra.activity"&&!!current?.provenance.format?.activity);
  const errorsFor=(key:string,type:string)=>{
    const value=content?.values[key]||"";
    if(invalidDate(type,value))return [type==="date"?"Fecha inválida. Usa AAAA-MM-DD.":"Mes inválido. Usa AAAA-MM."];
    if(value!==(current?.content.values[key]||""))return [];
    return (current?.status.errors||[]).filter(e=>e.startsWith(key+":")).map(e=>e.slice(key.length+1).trim());
  };
  const missing=fields.filter(f=>(required(f)&&blank(content?.values[f.key]))||errorsFor(f.key,f.type).length>0);
  const generalErrors=(current?.status.errors||[]).filter(e=>!fields.some(f=>e.startsWith(f.key+":")));
  const actualErrors=generalErrors.length>0||fields.some(f=>!blank(content?.values[f.key])&&errorsFor(f.key,f.type).length>0);
  const editable=!!current;
  const missingSections=editable?(config?.required_sections||current?.status.missing_sections||[]).filter(
    name=>!content?.blocks.some(b=>(b.section||b.title).trim()===name)
  ):[];
  const missingBlocks=editable?content?.blocks.filter((b,i)=>(!dirty&&current?.status.missing_blocks.includes(i))||
    (b.kind==="text"?blank(b.text):!b.rows.slice(1).some(r=>r.some(c=>!blank(c)))))||[]:[];
  const structuredInstrument=["labor_contract","transfer_addendum","extension_addendum","sworn_declaration"].includes(current?.code||"");
  const noBlocks=editable&&!structuredInstrument&&!content?.blocks.length&&!missingSections.length;
  const invalid=!!(missing.length||missingBlocks.length||missingSections.length||noBlocks||blank(content?.title)||
    generalErrors.length||(!dirty&&current?.status.missing_fields.length));
  const inspect = (key: string) => {
    setPendingFilter(old => old.includes(key) ? old : [...old, key]);
    setFocusField(key);
    setMode("data");
  };
  const choose=(d:Draft, sources=drafts)=>{
    const values={...d.content.values};
    // Carry only stable values between this worker’s newly prepared documents.
    if(!batchEdit&&drafts.some(x=>x.id===d.id)){
      for(const key of Object.keys(values)){
        if(values[key]||!/^extra\.(employer_|worker_|representative_|site_address$|principal_)/.test(key))continue;
        const source=sources.find(x=>x.id!==d.id&&x.content.values[key]&&!x.status.errors.some(e=>e.startsWith(key+":")));
        if(source)values[key]=source.content.values[key];
      }
    }
    setCommonTargets([]);setCurrent(d);setContent({...d.content,values});setMode("data");setOnlyMissing(true);setPendingFilter(d.status.missing_fields.filter(key=>!values[key]));setEquipment("");setFieldPaste(null);setMessage("");setError("")};
  async function openPreparedDocument(d: Draft) {
    if (busy || current?.id === d.id || fieldPaste !== null || equipment.trim()) return;
    const saved = dirty ? await save() : null;
    if (dirty && !saved) return;
    choose(d, saved ? [saved, ...drafts] : drafts);
    setAutoSave(true);
  }
  const change=(f:(old:Content)=>Content)=>{setMessage("");setContent(old=>old?f(old):old)};
  function roleEquipment(role:string){
    const options=config?.equipment;
    if(!options)return [];
    const cargo=searchKey(role);
    return [...(/\bsoldad(or|ora|ura)\b/.test(cargo)?options.welding:[]),
      ...(/altura|techumbre|andamio/.test(cargo)?options.height:[])];
  }
  const updateItems=(names:string[])=>change(old=>({...old,values:{...old.values,"event.epp_items":names.map(name=>"[ ] "+name).join("\n")}}));
  const validEquipment=!["ninguno","varios","epp"].includes(searchKey(equipment))&&/^\p{L}[\p{L}\d_ .,/()+-]{1,79}$/u.test(equipment.trim())&&!items.some(item=>searchKey(item)===searchKey(equipment));
  function addEquipment(){
    if(!validEquipment)return;
    updateItems([...items,equipment.trim()]);setEquipment("");
  }
  const leave=()=>!batchLocked&&(!(dirty||fieldPaste||equipment.trim())||window.confirm("Hay cambios sin guardar. ¿Descartarlos y salir de esta edición?"));
  const requestDraft=(id:string,code:string,chosenRole=roleOverride)=>request<Draft>(root+"/dossiers/"+encodeURIComponent(id)+"/drafts",
    json("POST",{code,guided:true,role:chosenRole.trim(),activity:code==="pts"?activity.trim():"",include_reference:reference}));
  const loadDrafts=async(id:string,chosenRole:string)=>{
    setBusy(true);setDossier(id);setError("");setMessage("");
    try{
      const existing=await readDrafts(id);
      const opened:Draft[]=[];
      const problems:string[]=[];
      for(const code of selected){
        if(code==="pts"&&!activity.trim())continue;
        try{
          const resumable=newWorker&&existing.find(d=>!d.status.is_issued&&d.code===code&&
            (!chosenRole||searchKey(d.content.values.role||"")===searchKey(chosenRole))&&
            (code!=="pts"||activityKey(d.content.values["extra.activity"]||"")===activityKey(activity)));
          opened.push(resumable||await requestDraft(id,code,chosenRole));
        }catch(e){problems.push(errorText(e))}
      }
      setPrevious(existing.filter(d=>!opened.some(o=>o.id===d.id)));setDrafts(opened);setAutoSave(true);setFieldPaste(null);
      setCurrent(null);setContent(null);setNewDossier(false);
      if(opened.length)choose(opened[0]);
      if(problems.length)setError(problems.join(" · "));
      setStep("edit");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const applyShared=async()=>{
    if(!dossier||!current||busy||dirty||!commonTargets.length)return;
    const targets=drafts.filter(d=>commonTargets.includes(d.id)&&d.id!==current.id);
    if(!targets.length||!window.confirm("¿Actualizar antecedentes permanentes en "+targets.length+" documentos seleccionados, incluidos los valores existentes? No se copiarán fechas de eventos, firmas ni entregas."))return;
    setBusy(true);setError("");
    try{
      const result=await request<{changed_fields:number;drafts:Draft[]}>(root+"/dossiers/"+encodeURIComponent(dossier)+"/drafts/bulk-common",json("POST",{source:{id:current.id,revision:current.revision},targets:targets.map(d=>({id:d.id,revision:d.revision})),overwrite:true}));
      setDrafts(old=>old.map(d=>result.drafts.find(x=>x.id===d.id)||d));setCommonTargets([]);
      setMessage(result.changed_fields+" campos actualizados en los documentos seleccionados.");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const rememberPrevention=async()=>{
    if(!current||current.code!=="irl"||dirty||busy||!current.status.can_issue)return;
    if(!window.confirm("¿Confirmas que revisaste los productos, fichas y condiciones de este cargo y frente? Se conservará el contexto solo para esta empresa, obra y cargo."))return;
    setBusy(true);setError("");setMessage("");
    try{
      const result=await request<{saved:number}>(root+"/drafts/"+encodeURIComponent(current.id)+"/prevention-context",json("POST",{expected_revision:current.revision}));
      setMessage(result.saved+" antecedentes guardados para reutilización revisable.");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const rememberDefaults=async(saveRoleProfile=false)=>{
    if(!current||busy||dirty)return;
    if(!window.confirm(saveRoleProfile?"¿Guardar las condiciones de este contrato (remuneración, funciones, jornada y modalidad) como perfil de este cargo? Úsalas únicamente cuando se hayan acordado con el trabajador. No se copian fechas ni datos personales.":"¿Guardar los antecedentes permanentes de la empresa y del trabajador para reutilizarlos? Revisa que estén vigentes. No se guardan fechas de eventos, firmas ni entregas."))return;
    setBusy(true);setError("");
    try{
      const result=await request<{saved:number}>(root+"/drafts/"+encodeURIComponent(current.id)+"/document-defaults",json("POST",{expected_revision:current.revision,save_role_profile:saveRoleProfile}));
      setMessage(saveRoleProfile?"Perfil laboral del cargo guardado.":result.saved+" antecedentes reutilizables guardados.");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  async function removeDraft(d:Draft){
    if(busy||!window.confirm("¿Eliminar este borrador sin emitir?"))return;
    setBusy(true);setError("");setMessage("");
    try{
      await request(root+"/drafts/"+encodeURIComponent(d.id)+"?expected_revision="+d.revision,{method:"DELETE"});
      const next=drafts.filter(x=>x.id!==d.id);
      const old=previous.filter(x=>x.id!==d.id);
      setDrafts(next);setPrevious(old);setBatch(b=>b.filter(id=>id!==d.id));
      if(current?.id===d.id){
        const replacement=next[0]||old[0];
        if(replacement)choose(replacement,next);else{setCurrent(null);setContent(null);setFieldPaste(null);setEquipment("")}
      }
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  }
  async function removeDossier(){
    if(busy||!activeDossier||!window.confirm("¿Eliminar este ingreso y sus borradores sin emitir? Los documentos emitidos y registros de la obra se conservan."))return;
    setBusy(true);setError("");setMessage("");
    try{
      await request(root+"/dossiers/"+encodeURIComponent(activeDossier.id)+"?expected_revision="+activeDossier.revision,{method:"DELETE"});
      setDossiers(old=>old.filter(x=>x.id!==activeDossier.id));setDrafts([]);setPrevious([]);setCurrent(null);setContent(null);
      setDossier("");setBatch([]);setEquipment("");setFieldPaste(null);setIssued("");setIssuedInfo(null);setStep("worker");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  }
  const create=async(code:string)=>{
    if(!dossier||busy||(code==="pts"&&!activity.trim())||!leave())return;
    setBusy(true);setError("");setMessage("");
    try{
      const d=await requestDraft(dossier,code);
      setDrafts(old=>[d,...old]);choose(d);if(code==="pts")setActivity("");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const prepareSelected=async()=>{
    if(!dossier||busy)return;
    const remaining=selected.filter(code=>!drafts.some(d=>d.code===code&&
      (code!=="pts"||activityKey(d.content.values["extra.activity"]||"")===activityKey(activity))));
    const ready=remaining.filter(code=>code!=="pts"||activity.trim());
    if(!ready.length){setMessage(remaining.includes("pts")?"Indica primero la actividad del PTS.":"Los tipos seleccionados ya tienen borrador. Puedes crear otros desde la lista.");return}
    if(!leave())return;
    setBusy(true);setError("");setMessage("");
    const created:Draft[]=[];const problems:string[]=[];
    for(const code of ready){
      try{created.push(await requestDraft(dossier,code))}
      catch(e){problems.push((catalog.find(c=>c.code===code)?.title||code)+": "+errorText(e))}
    }
    setDrafts(old=>[...created,...old]);if(created.length)choose(created[0]);
    if(created.some(d=>d.code==="pts"))setActivity("");
    setMessage(created.length+" borradores creados."+ (remaining.includes("pts")&&!activity.trim()?" Falta indicar la actividad del PTS.":""));
    if(problems.length)setError(problems.join(" · "));
    setBusy(false);
  };
  const save=async(background=false):Promise<Draft|null>=>{
    if(!current||!content||busy||fieldPaste)return null;
    setSavingBackground(background);
    setBusy(true);setError("");setMessage("");
    try{
      const d=await request<Draft>(root+"/drafts/"+encodeURIComponent(current.id),json("PUT",{expected_revision:current.revision,content}));
      if(current.status.is_issued)d.status.is_issued=true;
      setDrafts(old=>old.map(x=>x.id===d.id?d:x));
      setPrevious(old=>old.map(x=>x.id===d.id?d:x));
      setCurrent(d);
      // Keep edits made while the previous revision was being saved.
      setContent(latest=>latest===content?d.content:latest);
      if(!background)setMessage("Borrador guardado.");
      return d;
    }catch(e){
      setAutoSave(false);
      setError(errorText(e)+" Tus cambios siguen en esta pantalla.");
      return null;
    }finally{setBusy(false);setSavingBackground(false)}
  };
  useEffect(()=>{
    if(!autoSave||!dirty||busy||fieldPaste||error)return;
    const timer=window.setTimeout(()=>void save(true),2000);
    return()=>window.clearTimeout(timer);
  },[autoSave,dirty,busy,fieldPaste,error,current,content]);
  const preview=async()=>{
    if(!current||busy||generating)return;
    setGenerating("Generando vista previa");
    try{
      const d=dirty?await save():current;
      if(!d)return;
      setBusy(true);setError("");
      const response=await fetch("/api/v1"+root+"/drafts/"+encodeURIComponent(d.id)+"/pdf?expected_revision="+d.revision,{credentials:"include",cache:"no-store"});
      if(!response.ok||response.headers.get("Content-Type")?.split(";")[0]!=="application/pdf"){
        if(response.status===401)window.dispatchEvent(new Event("galant-session-ended"));
        const result=await response.json().catch(()=>null);
        throw new Error(typeof result?.detail==="string"?result.detail:"No se pudo generar el PDF. Revisa los datos y vuelve a intentarlo.");
      }
      const url=URL.createObjectURL(await response.blob());
      setPreviewPdf({url,title:d.content.title,filename:pdfName(d.content.title,activeDossier?.person_name||activeDossier?.company_name||""),issued:false});
    }catch(e){setError(errorText(e));}
    finally{setBusy(false);setGenerating("");}
  };
  const [batch,setBatch]=useState<string[]>([]);
  const [issued,setIssued]=useState("");
  const [issuedInfo,setIssuedInfo]=useState<{title:string;identity:string}|null>(null);
  const chosen=drafts.filter(d=>batch.includes(d.id));
  const emit=async(items:Draft[])=>{
    if(busy||fieldPaste!==null||!items.length)return;
    if(dirty){
      if(items.length!==1||items[0].id!==current?.id)return;
      const saved=await save();
      if(!saved?.status.can_issue)return;
      items=[saved];
    }
    setBusy(true);setGenerating(items.length>1?"Generando "+items.length+" documentos":"Emitiendo PDF");setError("");setMessage("");setIssued("");setIssuedInfo(null);
    try{
      const result=await request<{url:string;filename:string}>(root+"/dossiers/"+encodeURIComponent(dossier)+"/issue",
        json("POST",{documents:items.map(({id,revision})=>({id,revision}))}));
      const emitted=new Set(items.map(d=>d.id));
      const mark=(d:Draft)=>emitted.has(d.id)?{...d,status:{...d.status,is_issued:true}}:d;
      setDrafts(old=>old.map(mark));setPrevious(old=>old.map(mark));setCurrent(old=>old?mark(old):old);
      const displayTitle=items.length>1?"Paquete de documentos":items[0].content.title;
      const identity=items[0].content.values["worker.name"]||items[0].content.values["employer.name"]||activeDossier?.person_name||activeDossier?.company_name||"";
      setIssued(result.url);setIssuedInfo({title:displayTitle,identity});setMessage((items.length===1?"Documento emitido":"Paquete emitido")+(identity?" · "+identity:"")+".");
      setBatch([]);
      const file=await fetch(result.url,{credentials:"include",cache:"no-store"});
      if(!file.ok||!file.headers.get("content-type")?.includes("application/pdf")){
        throw new Error("PDF emitido. No se pudo descargar. Ábrelo desde el historial.");
      }
      const objectUrl=URL.createObjectURL(await file.blob());
      setPreviewPdf({url:objectUrl,title:displayTitle+(identity?" · "+identity:""),filename:result.filename||pdfName(displayTitle,identity),issued:true});
    }catch(e){setError(errorText(e))}
    finally{setBusy(false);setGenerating("")}
  };
  useEffect(()=>{setBatch([]);setIssued("");setIssuedInfo(null)},[dossier]);
  useEffect(()=>{
    setIssuedPts([]);
    if(!dossier||current?.code!=="pts_receipt")return;
    let active=true;
    request<{folio:string;label:string;role?:string;date?:string}[]>(root+"/dossiers/"+encodeURIComponent(dossier)+"/issued-pts?details=true")
      .then(rows=>{if(active)setIssuedPts(rows.filter(r=>(!r.role||searchKey(r.role)===searchKey(content?.values.role||""))&&(!r.date||r.date<=(content?.values["event.date"]||""))))})
      .catch(e=>{if(active)setError(errorText(e))});
    return()=>{active=false};
  },[dossier,current?.code,content?.values.role,content?.values["event.date"],issued]);
  return <div className="js-studio">
    <header className={"js-top jx-top jx-workspace-header"+(account?" jx-unified-account":"")}>
      <div className="jx-workspace-brand">{step==="worker"&&showReturn&&<button type="button" className="jx-back-icon" disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={18}/> <span>Volver</span></button>}<span className="jx-workspace-separator" aria-hidden="true"/><span className="jx-brand-mark"><FileText size={21}/></span><div className="jx-brand-copy"><span className="jx-creator">Creado por Control Contratistas</span><div className="jx-brand-title"><strong>Javiera</strong><span className="jx-workspace-label">Documentos</span></div></div></div>
      {step==="worker"&&canIssue&&<div className="jx-workspace-actions"><JavieraHistory/>{canFormats&&<button disabled={!catalog.length} onClick={()=>setStep("formats")}><Settings2 size={17}/> <span>Configurar formatos y matrices</span></button>}</div>}
      {account&&<div className="jx-account-inline"><div className="jx-account-text"><strong>GALANT · Prevencionista</strong><small title={account.email}>{account.email}</small></div><button type="button" onClick={()=>{if(batchLocked&&!window.confirm("Hay cambios o una operación en curso. ¿Cerrar sesión?"))return;if(leave())account.onLogout()}}>Cerrar sesión</button></div>}
    </header>
    <div className="js-page">
    {step==="induction"?<JavieraContractorInduction siteId={companyContext?.siteId||siteId} companyContext={companyContext||undefined} canEditWorksite={canFormats} onBack={()=>setStep(companyContext?"select":"worker")}/>:step==="regulation"?<JavieraCompanyRegulation siteId={companyContext?.siteId||siteId} companyContext={companyContext||undefined} onBack={()=>setStep(companyContext?"select":"worker")}/>:step==="formats"?<JavieraStudioFormats catalog={catalog.filter(d=>d.code!=="induction")} initialCode={initialCode} allowWorksiteCreate={allowWorksiteCreate} onBack={initialView==="formats"?onBack:()=>setStep("worker")}/>:<>
      {step!=="worker"&&<nav className="jx-breadcrumb" aria-label="Ruta de generación"><button disabled={busy||batchLocked} onClick={()=>{if(leave()){setStep("worker");setCompanyContext(null);setCurrent(null);setContent(null);setDossier("");setNewDossier(false)}}}>Inicio</button><span> / </span><button disabled={busy||batchLocked||!companyContext} onClick={()=>{if(leave()){setStep("company");setCompanyContext(null);setCurrent(null);setContent(null);setDossier("");setNewDossier(false);setSelected([])}}}>Contratista</button>{companyContext&&<><span> / </span><button disabled={busy||step==="select"} onClick={()=>{if(leave()){setStep("select");setCurrent(null);setContent(null);setNewDossier(false)}}}>Documentos</button></>}{(step==="dossier"||step==="edit")&&<><span> / </span><strong>{step==="dossier"?"Datos":"Revisión"}</strong></>}</nav>}
      <div className={"js-head jx-page-head"+(step==="worker"&&canIssue?" jx-home-intro":"")}><div><h1>{step==="worker"?(canIssue?"Generar documentos":"Documentos de JAVIERA"):step==="company"?"Seleccionar contratista":step==="select"?"Documentos del contratista":step==="dossier"?(companyOnly?"Datos de empresa":"Seleccionar trabajador"):"Revisar y generar documentos"}</h1>{step==="worker"&&<p>{canIssue?"Selecciona un contratista. Reutilizaremos los datos disponibles en GALANT.":"Consulta los documentos emitidos"+(canFormats?" y administra los formatos autorizados.":".")}</p>}</div></div>
      {step==="worker"&&canIssue&&<>
        <div className="jx-start-grid">
          <button className="jx-start-card" onClick={()=>start("new")}><span className="jx-start-icon"><Plus size={30}/></span><span className="jx-start-text"><strong>Nuevo contratista</strong><small>Crear una ficha y generar documentos para el primer ingreso.</small></span><ArrowRight size={21}/></button>
          <button className="jx-start-card jx-start-card-active" onClick={()=>start("active")}><span className="jx-start-icon"><Building2 size={30}/></span><span className="jx-start-text"><strong>Contratista activo</strong><small>Buscar una empresa de la obra y utilizar sus datos registrados.</small></span><ArrowRight size={21}/></button>
        </div>
      </>}
      {step==="worker"&&!canIssue&&<section className="js-panel"><h2>Consulta documental</h2><p>Tu cuenta puede revisar los documentos emitidos. La emisión de documentos no está habilitada.</p><div className="js-actions"><JavieraHistory/>{canFormats&&<button className="primary" disabled={!catalog.length} onClick={()=>setStep("formats")}><Settings2 size={17}/> Modificar formatos</button>}</div></section>}
      {step==="company"&&<JavieraCompanyPicker initialSite={companyContext?.siteId||siteId} mode={companyMode} onBack={()=>setStep("worker")} onChoose={chooseCompany}/>}
      {error&&<div className="js-error" role="alert"><AlertCircle size={17}/>{error}</div>}{message&&<div className="js-success" role="status"><Check size={17}/>{message}</div>}
      {step==="select"&&companyContext&&<>
        <div className="jx-company-context"><span className="jx-avatar"><Building2 size={23}/></span><div><strong>{companyContext.name}</strong><small>{companyContext.rut||"RUT pendiente"} · {companyContext.siteName}</small></div><button disabled={batchLocked} onClick={()=>{setStep("worker");setCompanyContext(null);setSelected([]);setActivity("")}}>Cambiar contratista</button></div>
      </>}
      {step==="select"&&companyContext&&<div className="jx-legacy-toggle"><button disabled={batchLocked} onClick={()=>{setLegacy(v=>!v);setSelected(old=>old.filter(isWorkerDocument));setBatchEdit(false)}}>{legacy?"Generación múltiple":"Edición avanzada"}</button></div>}
      {step==="select"&&companyContext&&legacy&&<>
        <div className="jx-document-groups">
          <section className="js-panel jx-document-group"><div className="jx-heading"><span className="jx-group-icon"><Building2 size={23}/></span><div><h2>Documentos de empresa</h2><p>Se preparan una vez para el contratista.</p></div></div>
            <div className="jx-document-list"><button onClick={()=>setStep("induction")}><FileText size={19}/><span><strong>Inducción de empresa contratista</strong><small>Antecedentes y condiciones de ingreso a la obra</small></span><ArrowRight size={17}/></button>
            <button onClick={()=>setStep("regulation")}><FileText size={19}/><span><strong>Reglamento interno de empresa</strong><small>Verificar que corresponda al régimen de la empresa</small></span><ArrowRight size={17}/></button>
            {catalog.some(d=>d.code==="pts")&&<button onClick={()=>{setSelected([]);setActivity("");setLegacy(false)}}><FileText size={19}/><span><strong>PTS</strong><small>Procedimiento de trabajo seguro de la empresa</small></span><ArrowRight size={17}/></button>}
            {catalog.some(d=>d.code==="sworn_declaration")&&<button onClick={()=>{setSelected(["sworn_declaration"]);setNewWorker(companyContext.mode==="new");setRoleOverride("");setNewDossier(true);setStep("dossier")}}><FileText size={19}/><span><strong>{catalog.find(d=>d.code==="sworn_declaration")?.title}</strong><small>Declaración de la empresa</small></span><ArrowRight size={17}/></button>}</div>
          </section>
          <section className="js-panel jx-document-group"><div className="jx-heading"><span className="jx-group-icon"><UserRound size={23}/></span><div><h2>Documentos de trabajador</h2><p>Selecciona uno o varios documentos para una persona.</p></div></div>
            <div className="jx-worker-mode"><button aria-pressed={newWorker} className={newWorker?"active":""} onClick={()=>{setNewWorker(true);setSelected(old=>old.filter(isWorkerDocument))}}><Plus size={16}/> Nuevo trabajador</button>{companyContext.mode==="active"&&<button aria-pressed={!newWorker} className={!newWorker?"active":""} onClick={()=>{setNewWorker(false);setSelected(old=>old.filter(isWorkerDocument))}}><UserRound size={16}/> Trabajador activo</button>}</div>
            <div className="jx-doc-shortcuts"><button onClick={()=>setSelected(catalog.filter(d=>["irl","ppe_delivery","internal_rules_receipt"].includes(d.code)).map(d=>d.code))}>Prevención e ingreso</button><button disabled={!selected.length} onClick={()=>setSelected([])}>Limpiar selección</button></div>
            {!catalog.length&&<p role="status">Cargando documentos…</p>}
            <div className="jx-document-list">{catalog.filter(d=>isWorkerDocument(d.code)).map(d=><label key={d.code} className={selected.includes(d.code)?"checked":""}><input type="checkbox" checked={selected.includes(d.code)} onChange={e=>setSelected(old=>e.target.checked?[...old.filter(isWorkerDocument),d.code]:old.filter(x=>x!==d.code))}/><span><strong>{d.title}</strong><small>{d.area}</small></span></label>)}</div>
            <div className="jx-selection-bar"><span>{selected.filter(isWorkerDocument).length} seleccionados</span><button className="primary" disabled={!selected.length||selected.some(code=>!isWorkerDocument(code))} onClick={()=>{setError("");setRoleOverride("");setNewDossier(true);setStep("dossier")}}>Continuar <ArrowRight size={17}/></button></div>
          </section>
        </div>

      </>}
      {step==="dossier"&&<>
        {busy?<JavieraLoading title="Preparando documentos" detail="Recuperando datos y formatos para esta selección."/>:<JavieraStudioNewDossier initialSite={companyContext?.siteId||siteId} companyContext={companyContext||undefined} newWorker={newWorker} selected={selected}
          needsRole={catalog.some(c=>selected.includes(c.code)&&c.fields.some(f=>f.key==="role"))}
          roles={catalog.find(c=>c.code===(selected.includes("irl")?"irl":"pts"))?.roles||[]}
          onCancel={()=>{setNewDossier(false);setStep("select")}}
          onOpen={(d,role)=>{setRoleOverride(role);setDossiers(old=>[d,...old.filter(x=>x.id!==d.id)]);void loadDrafts(d.id,role)}}/>}
      </>}
      {step==="edit"&&<>
      {issued&&<section className="jx-result"><Check size={21}/><div><strong>{issuedInfo?.title||"Documento emitido"}</strong><small>{issuedInfo?.identity||"PDF emitido"}</small></div><a className="jx-issued-link" target="_blank" rel="noopener noreferrer" href={issued}>Abrir PDF original</a></section>}

      {activeDossier&&<div className="js-context"><strong>{activeDossier.person_name||"Expediente de empresa"}</strong>
        <span>{activeDossier.company_name} · {activeDossier.site_name}{activeDossier.shared?.role?" · "+activeDossier.shared.role:""}</span></div>}
      {activeDossier&&current?.code==="internal_rules_receipt"&&<JavieraRegulation key={dossier} dossier={dossier} disabled={busy||dirty}/>}
      <div className={"js-editor"+(paper&&!invalid&&!current?.status.warnings?.length?" js-simple-paper":"")} aria-busy={busy}>
        <aside className="js-panel js-docs"><h2>Documentos</h2><small>Para esta selección</small><div className="js-side-list">{drafts.map(d=><button key={d.id} disabled={busy} aria-pressed={current?.id===d.id} className={current?.id===d.id?"active":""} onClick={()=>void openPreparedDocument(d)}><FileText size={16}/><span>{d.content.title}<small>{d.content.values["extra.activity"]|| (d.status.can_issue?"Listo para descargar":"Requiere revisión")}</small></span>{d.status.missing_fields.length>0&&<span className="js-pending-count">{d.status.missing_fields.length}</span>}</button>)}</div>
          {current&&drafts.length>1&&!!current.status.reusable_count&&<details><summary>Editar datos comunes en varios documentos</summary>
            {drafts.filter(d=>d.id!==current.id).map(d=><label key={d.id} className="js-checkbox"><input type="checkbox" checked={commonTargets.includes(d.id)} disabled={busy||(!commonTargets.includes(d.id)&&commonTargets.length>=9)} onChange={e=>setCommonTargets(old=>e.target.checked?[...old,d.id]:old.filter(id=>id!==d.id))}/>{d.content.title}</label>)}
            <button disabled={busy||dirty||!commonTargets.length} onClick={()=>void applyShared()}>Aplicar datos del documento actual ({commonTargets.length})</button>
          </details>}
          {drafts.length>1&&<details className="js-batch"><summary>Emitir varios PDF</summary>
            {drafts.map(d=><label className="js-checkbox" key={d.id}>
              <input type="checkbox" checked={batch.includes(d.id)}
                disabled={busy||dirty||!d.status.can_issue||(!batch.includes(d.id)&&chosen.length>=10)}
                onChange={e=>setBatch(e.target.checked?[...batch,d.id]:batch.filter(id=>id!==d.id))}/>
              {d.content.title}{d.content.values["extra.activity"]?" · "+d.content.values["extra.activity"]:""}
              {!d.status.can_issue&&" · Incompleto"}</label>)}
            <button className="primary" disabled={busy||!!equipment.trim()||dirty||fieldPaste!==null||chosen.length<2||chosen.some(d=>!d.status.can_issue)}
              onClick={()=>void emit(chosen)}>Emitir paquete ({chosen.length})</button>
          </details>}
          {previous.length>0&&<details><summary>Borradores anteriores ({previous.length})</summary>
            {previous.map(d=><button key={d.id} disabled={busy} onClick={()=>{if(leave()){choose(d);setAutoSave(false)}}}>{d.content.title}{d.code==="pts"&&d.content.values["extra.activity"]?" · "+d.content.values["extra.activity"]:""} · {d.content.values["event.date"]}</button>)}</details>}
          {!batchEdit&&<details open={!current||undefined}><summary>Crear otra copia</summary>{selected.includes("irl")&&<p className="js-note">El IRL se prepara automáticamente según el cargo.</p>}{selected.includes("pts")&&<label className="js-checkbox"><input type="checkbox" disabled={busy} checked={reference} onChange={e=>setReference(e.target.checked)}/> Cargar pauta técnica del cargo para PTS</label>}{selected.map(code=><div className="js-create" key={code}>{code==="pts"&&<label className="js-form-label">Actividad del PTS<input maxLength={180} disabled={busy} value={activity} onChange={e=>setActivity(e.target.value)} placeholder="Ej. Montaje de moldajes"/></label>}<button disabled={busy||(code==="pts"&&!activity.trim())} onClick={()=>void create(code)}><Plus size={15}/> {catalog.find(x=>x.code===code)?.title||code}</button></div>)}
          <button className="primary" disabled={busy} onClick={()=>void prepareSelected()} style={{width:"100%"}}>Preparar seleccionados</button></details>}
          <JavieraHistory key={dossier+issued} dossier={dossier}/>
          {allowWorksiteCreate&&newWorker&&activeDossier&&!issued&&![...drafts,...previous].some(d=>d.status.is_issued)&&<button className="js-delete-draft" disabled={busy} onClick={()=>void removeDossier()}>Eliminar ingreso</button>}
          <button className="js-back" disabled={busy} onClick={()=>{if(leave()){setStep(companyContext?"select":"worker");setSelected([]);setActivity("");setDossier("");setCurrent(null);setContent(null);setEquipment("");setFieldPaste(null);setMessage("");setError("")}}}>{batchEdit?"Volver al lote":"Volver a documentos"}</button>
        </aside>
        <main className="js-panel js-work">
          {!current||!content?<div className="js-empty"><FileText size={44}/><h2>Selecciona o crea un borrador</h2><p>Cada PTS puede ser un documento distinto para el mismo cargo y expediente.</p></div>:<>
            <div className="js-work-head"><div><h2>{content.title||config?.title}</h2><small role="status">{savingBackground?"Guardando borrador…":dirty?"Cambios sin guardar":"Guardado"}</small></div><div className="js-work-actions">{!current.status.is_issued&&<details className="jx-editor-options"><summary>Más opciones</summary><button className="js-delete-draft" disabled={busy} onClick={()=>void removeDraft(current)}>Eliminar borrador</button></details>}<details className="jx-editor-options"><summary>Guardado</summary><label className="js-checkbox"><input type="checkbox" checked={autoSave} disabled={busy} onChange={e=>setAutoSave(e.target.checked)}/> Autoguardar</label></details>{editable&&<button disabled={busy||fieldPaste!==null||!!equipment.trim()} onClick={()=>void preview()}><Eye size={16}/> Vista previa</button>}{(!autoSave||dirty)&&<button disabled={busy||fieldPaste!==null||!dirty} onClick={()=>void save()}><Save size={16}/> Guardar</button>}</div></div>
            <fieldset className="js-fieldset" disabled={busy&&!savingBackground}><div className="js-tabs"><button aria-pressed={mode==="data"} className={mode==="data"?"active":""} onClick={()=>setMode("data")}>Datos {current.code!=="irl"&&missing.length>0&&<span>{missing.length}</span>}</button><button aria-pressed={mode==="design"} className={mode==="design"?"active":""} disabled={!!fieldPaste} onClick={()=>setMode("design")}><Settings2 size={16}/> Editar documento</button></div>
            {mode==="data"?<>
              {(!paper||missing.length>0)&&<h3>{current.code==="irl"?(missing.length?"Configuración pendiente":invalid?"Revisa el IRL":"Datos completos"):missing.length?"Falta "+missing.length+(missing.length===1?" dato indispensable":" datos indispensables"):invalid?"Revisa los avisos del documento":"Datos completos"}</h3>}
              {current.code!=="irl"&&current.code!=="ppe_delivery"&&documentHelp[current.code]&&<p>{documentHelp[current.code]}</p>}
              {current.status.corrective_suggestion&&<details className="js-note"><summary>Propuesta para completar la matriz de carpintero</summary><p><strong>Riesgo:</strong> {current.status.corrective_suggestion.risk}</p><p><strong>Medida:</strong> {current.status.corrective_suggestion.control}</p><p>Propuesta técnica no aprobada. Debe revisarla el responsable de prevención según la faena real.</p><button disabled={busy} onClick={()=>{const proposed=current.status.corrective_suggestion;if(!proposed||!window.confirm("¿El responsable de prevención revisó y confirmó que esta propuesta corresponde a la faena?"))return;change(old=>({...old,blocks:old.blocks.map(b=>b.kind==="table"?{...b,rows:b.rows.map(r=>r.length===4&&r[0]===proposed.task&&r[1]===proposed.hazard&&!r[2].trim()&&!r[3].trim()?[r[0],r[1],proposed.risk,proposed.control]:r)}:b)}));setMode("design")}}>Incorporar propuesta revisada</button></details>}
              {current.code==="irl"&&<div className="js-note">
                <p>Contenido preventivo propuesto. Verifica cada actividad, producto y condición del frente antes de emitir.</p>
                <p>HDS: registra una línea por producto: Producto: … | Fabricante: … | Revisión: … | HDS: identificador o enlace. Si no se usan productos, registra Acta: … | Responsable: … | Fecha: AAAA-MM-DD | Frente: … y justifica la ausencia en el apartado de sustancias.</p>
                <button disabled={busy||dirty||!current.status.can_issue||current.status.is_issued} onClick={()=>void rememberPrevention()}>Guardar contexto preventivo revisado</button>
                <button onClick={()=>setMode("design")}>Revisar o editar contenido del IRL</button>
                {current.status.hds_suggestion&&current.status.errors.some(e=>e.startsWith("event.hds_reference:"))&&<button disabled={busy} onClick={()=>{const suggestion=current.status.hds_suggestion;if(suggestion)change(old=>({...old,blocks:old.blocks.map(b=>b.section==="Productos, sustancias y fichas de seguridad"?{...b,text:suggestion}:b)}))}}>Consultar referencia inicial (no acredita HDS)</button>}
              </div>}
              {current.code!=="irl"&&current.code!=="pts_receipt"&&(current.status.reusable_count||0)>0&&<details className="js-note"><summary>Guardar datos para próximos documentos</summary><button disabled={busy||dirty} onClick={()=>void rememberDefaults()}>Guardar antecedentes</button>{current.code==="labor_contract"&&<button disabled={busy||dirty||!current.status.can_issue} onClick={()=>void rememberDefaults(true)}>Guardar perfil laboral del cargo</button>}</details>}
              {current.code==="pts_receipt"&&<section className="js-note">
                <strong>{content.values["event.pts_folio"]?"PTS de GALANT vinculados":"Recepción de procedimientos del contratista"}</strong>
                <p>{content.values["event.pts_folio"]?content.values["event.pts_title"]||"Procedimientos vinculados": "Puedes emitir ahora. El PDF incluye espacio para identificar los procedimientos entregados antes de firmar."}</p>
                <details open={current.status.errors.some(e=>e.startsWith("event.pts_folio:"))||undefined}><summary>Vincular PTS de GALANT (opcional)</summary>
                  {issuedPts.length?<div className="js-fields">{issuedPts.map(pts=><label className="js-checkbox" key={pts.folio}><input type="checkbox" disabled={current.status.is_issued||(!(content.values["event.pts_folio"]||"").split("\n").includes(pts.folio)&&(content.values["event.pts_folio"]||"").split("\n").filter(Boolean).length>=20)} checked={(content.values["event.pts_folio"]||"").split("\n").includes(pts.folio)} onChange={e=>change(old=>({...old,values:{...old.values,"event.pts_folio":(e.target.checked?[...(old.values["event.pts_folio"]||"").split("\n").filter(Boolean),pts.folio]:(old.values["event.pts_folio"]||"").split("\n").filter(f=>f!==pts.folio)).join("\n")}}))}/>{pts.label}</label>)}</div>:<p>No hay PTS compatibles en GALANT. No necesitas crearlos para emitir esta recepción.</p>}
                  {content.values["event.pts_folio"]&&<button onClick={()=>change(old=>({...old,values:{...old.values,"event.pts_folio":"","event.pts_title":"","event.pts_code":"","event.pts_version":""}}))}>Usar procedimientos externos</button>}
                </details>
              </section>}
              {content.values["event.date"]&&<p>Fecha · {content.values["event.date"].split("-").reverse().join("/")} <button onClick={()=>inspect("event.date")}>Cambiar</button></p>}
              {paper&&<section className="js-paper">
                <h3>Equipos para marcar en papel</h3>
                <p>El trabajador marca solo lo que recibe y firma. Edita cualquier nombre o quita equipos con ×. Revisa la lista según los riesgos de la tarea.</p>
                <div className="js-equipment-grid">{items.map((name,index)=><div key={index} className="js-equipment">
                  <input aria-label={"Equipo "+(index+1)} maxLength={80} value={name} onChange={e=>updateItems(items.map((item,i)=>i===index?e.target.value:item))}/><button disabled={items.length===1} aria-label={"Quitar "+name} onClick={()=>updateItems(items.filter((_,i)=>i!==index))}>×</button>
                </div>)}</div>
                {items.length<30&&<div className="js-equipment"><input aria-label="Otro EPP" placeholder="Otro EPP, por ejemplo respirador P100" maxLength={80} value={equipment}
                  onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();addEquipment()}}} onChange={e=>setEquipment(e.target.value)}/>
                  <button disabled={!validEquipment} onClick={addEquipment}>Agregar</button></div>}
                {equipment.trim()&&<p role="status">{validEquipment?"Pulsa Agregar o Enter para incluirlo.":"Revisa el nombre. Debe ser específico y no estar repetido."}</p>}
              </section>}
              <div className="js-inline">{current.code!=="irl"&&<label className="js-checkbox"><input type="checkbox" checked={!onlyMissing} onChange={e=>{setPendingFilter(missing.map(f=>f.key));setOnlyMissing(!e.target.checked)}}/> Ver todos los datos</label>}{!paper&&!onlyMissing&&<button disabled={fieldPaste!==null} onClick={()=>setFieldPaste("")}>Pegar datos en bloque</button>}</div>{fieldPaste!==null&&<div className="js-paste"><strong>Pegar nombre de campo y valor</strong><p>Usa dos columnas separadas por tabulación, una fila por campo. Puedes utilizar el nombre mostrado o su clave. Los campos no reconocidos se rechazan.</p><textarea aria-label="Campos y valores" rows={5} value={fieldPaste} onChange={e=>setFieldPaste(e.target.value)}/><div className="js-actions"><button onClick={()=>setFieldPaste(null)}>Cancelar</button><button className="primary" onClick={()=>{const rows=fieldPaste.trim().split(/\r?\n/).filter(Boolean).map(x=>x.split("\t"));const values:Record<string,string>={};const unknown:string[]=[];for(const [key,...parts] of rows){const f=fields.find(f=>f.key===key.trim()||f.label.toLocaleLowerCase()===key.trim().toLocaleLowerCase());if(!f||locked(f.key)||parts.length!==1||f.key in values)unknown.push(key);else values[f.key]=parts.join("\t")}if(unknown.length){setError("Revisa las filas desconocidas, duplicadas, protegidas o con más de dos columnas. "+unknown.join(", "));return}if(Object.keys(values).length&&window.confirm("¿Actualizar "+Object.keys(values).length+" campos de este borrador?")){change(old=>({...old,values:{...old.values,...values}}));setFieldPaste(null);setError("")}}}>Aplicar datos</button></div></div>}<div className="js-fields">{fields.filter(f=>f.key!=="event.pts_folio"&&!(paper&&f.key==="event.epp_items")&&!(current.code==="irl"&&f.key!=="event.hds_reference"&&IRL_ADMIN_FIELDS.has(f.key)&&onlyMissing&&!missing.includes(f))&&(!onlyMissing||pendingFilter.includes(f.key)||missing.includes(f)||current.code==="irl"&&f.key==="event.hds_reference")).map(f=>{const v=content.values[f.key]||"";const bad=required(f)&&blank(v);const errors=errorsFor(f.key,f.type);const changeValue=(value:string)=>{if(!locked(f.key)){
                  if(onlyMissing&&!pendingFilter.includes(f.key))setPendingFilter(old=>[...old,f.key]);
                  if(paper&&f.key==="role"&&config?.equipment&&!content.equipment?.length){
                    const next=roleEquipment(value);
                    const keep=items;
                    const additions=next.filter(name=>!keep.some(item=>searchKey(item)===searchKey(name)));
                    if(keep.length+additions.length>0&&keep.length+additions.length<=30)updateItems([...keep,...additions]);
                  }
                  change(old=>{
                    const next={...old.values,[f.key]:value};
                    if(current.code==="irl"&&f.key==="event.work_front"&&value!==old.values[f.key]){
                      for(const key of ["event.risk_matrix","event.preventive_program","event.emergency_plan","event.hds_reference"])next[key]="";
                      return {...old,values:next,blocks:old.blocks.map(b=>b.section==="Productos, sustancias y fichas de seguridad"?{...b,text:""}:b)};
                    }
                    return {...old,values:next};
                  })
                }};return <label key={f.key} className={"js-form-label "+(bad?"pending":errors.length?"invalid":"")}>{f.label}{f.type==="textarea"?<textarea id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}/>:f.type==="select"?<select id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}>
                <option value="">Seleccionar</option>{Object.entries("options" in f?(f.options||{}):{}).map(([key,label])=><option key={key} value={key}>{label}</option>)}
              </select>:<input id={"studio-"+f.key} aria-invalid={!bad&&!!errors.length} aria-required={required(f)} readOnly={locked(f.key)} placeholder={f.key==="event.work_front"?"Ej. Torre B, piso 2":f.key==="contract.schedule"?"Ej. Lunes a viernes de 8:00 a 17:00":undefined} type={["date","month"].includes(f.type)&&!invalidDate(f.type,v)?f.type:"text"} value={v} onChange={e=>changeValue(e.target.value)}/>} {locked(f.key)&&<small>{f.key==="role"?"Cargo vinculado al contenido.":f.key==="extra.activity"?"Actividad vinculada al formato.":"Dato del expediente."}</small>}{!bad&&errors.map(e=><small key={e}>{e}</small>)}</label>})}</div>{(missingSections.length>0||missingBlocks.length>0||noBlocks)&&<div className="js-actions"><button disabled={!!fieldPaste} onClick={()=>setMode("design")}>Completar apartados pendientes →</button></div>}</>:<>
            {structuredInstrument&&<p className="js-note">Puedes cambiar la redacción de las cláusulas y añadir pactos. Los cambios se aplican solo a este borrador.</p>}
            <JavieraStudioLayout onField={inspect} config={config} key={current.id} content={content} onChange={next=>{setMessage("");setContent(next)}} requiredSections={config?.required_sections} allowFields/></>}</fieldset>
            <div className="js-issue">
              <span>{equipment.trim()?"Agrega el equipo pendiente":invalid?"Completa los datos señalados":dirty?"Se guardará al emitir":"Documento listo para imprimir"}</span>
              <button className="primary" disabled={busy||!!equipment.trim()||fieldPaste!==null||invalid||(!dirty&&!current.status.can_issue)}
                onClick={()=>void emit([current])}>Generar y emitir PDF</button>
            </div>

          </>}
        </main>
        {(!paper||invalid||!!current?.status.warnings?.length)&&<aside className="js-panel js-control"><h2>Estado del documento</h2>{content&&current?<><div role="status" className={"js-count "+(actualErrors?"red":invalid?"amber":dirty||!editable?"neutral":"green")}>
            {actualErrors?"Revisa los errores":invalid?"Datos pendientes":dirty?"Cambios sin guardar":"Listo para emitir"}
          </div>
          {missing.filter(f=>f.key!=="event.pts_folio").map(f=><button key={f.key} disabled={busy} className={"js-pending "+(!blank(content.values[f.key])&&errorsFor(f.key,f.type).length?"invalid":"")} onClick={()=>inspect(f.key)}>
            <AlertCircle size={15}/>{f.label}{blank(content.values[f.key])?"": " · "+errorsFor(f.key,f.type).join(" ")}
          </button>)}
          {current.code==="pts_receipt"&&current.status.errors.filter(e=>e.startsWith("event.pts_folio:")).map(e=><p role="alert" className="js-error" key={e}>{e.slice("event.pts_folio:".length).trim()}. Revisa los PTS vinculados o usa procedimientos externos.</p>)}
          {current.status.warnings?.map((w,i)=><p key={i} className="js-note">{w}</p>)}
          {generalErrors.map((e,i)=><button className="js-error js-pending" key={i} onClick={()=>setMode("design")}>{e} · Corregir contenido</button>)}
          {(noBlocks||blank(content.title)||missingBlocks.length>0)&&editable&&<button disabled={busy||!!fieldPaste} className="js-pending" onClick={()=>setMode("design")}>
            <AlertCircle size={15}/>{blank(content.title)?"Falta el título":noBlocks?"Agrega contenido al documento":missingBlocks.length+" apartados sin completar"}
          </button>}
          {missingSections.map(section=><button key={section} className="js-pending" disabled={busy||!!fieldPaste||content.blocks.length>=150}
            onClick={()=>{change(old=>({...old,blocks:[...old.blocks,{kind:"text",section,title:section,text:"",rows:[]}]}));setMode("design")}}>
            <Plus size={15}/>Agregar apartado obligatorio · {section}
          </button>)}
          <div className="js-note">La emisión no acredita firma ni entrega.</div>{current.code!=="irl"&&current.provenance.reference&&<div className="js-note">Datos del cargo {current.provenance.reference.role}. Comprueba que correspondan al cargo y actividad actuales.</div>}{current.provenance.historical_template_revision&&<div className="js-note">Texto histórico recuperado.</div>}</>:<p>Los faltantes aparecerán al seleccionar un documento.</p>}</aside>}
      </div></>}
    </>}
      {companyContext&&!legacy&&(step==="select"||step==="edit"||step==="induction"||step==="regulation")&&
        <JavieraBatch key={companyContext.companyId} company={companyContext} catalog={catalog} canEditWorksite={canFormats} active={step==="select"} onLocked={setBatchLocked}
          onEdit={(item,items)=>{
            setBatchEdit(true);setRoleOverride(item.role);setDossier(item.dossier.id);
            setDossiers(old=>[item.dossier,...old.filter(x=>x.id!==item.dossier.id)]);
            const selectedDrafts=items.filter(x=>x.dossier.id===item.dossier.id).map(x=>x.draft as Draft);
            setDrafts(selectedDrafts);setPrevious([]);setSelected(selectedDrafts.map(x=>x.code));
            setActivity(item.draft.content.values["extra.activity"]||"");setNewWorker(false);
            choose(item.draft as Draft,selectedDrafts);setAutoSave(true);setStep("edit");
          }}/>}
    </div>
    {generating&&<div className="jx-generation-overlay"><JavieraLoading title={generating}/></div>}
    {previewPdf&&<JavieraPdfViewer {...previewPdf} onClose={()=>setPreviewPdf(null)}/>}
  </div>
}




