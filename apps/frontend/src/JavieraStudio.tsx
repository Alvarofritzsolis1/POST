import {useEffect, useState} from "react";
import {ArrowLeft, Check, FileText, Plus, Save, Eye, AlertCircle, Settings2} from "lucide-react";
import {request} from "./api";
import "./javiera-studio.css";
import JavieraHistory from "./JavieraHistory";

import JavieraStudioLayout from "./JavieraStudioLayout";
import JavieraStudioFormats from "./JavieraStudioFormats";
import JavieraStudioNewDossier from "./JavieraStudioNewDossier";
import type {Catalog,Content} from "./javiera-studio-types";

type Draft = {id:string;code:string;revision:number;content:Content;provenance:{format?:{role:string;activity:string;revision:number}|null;historical_template_revision:number|null;reference:null|{imported_sections:number;status:string;role:string}};status:{can_issue:boolean;locked_fields?:string[];warnings?:string[];missing_sections?:string[];missing_fields:string[];errors:string[];missing_blocks:number[]}};
type Dossier = {id:string;site_id?:string;person_rut?:string;company_name:string;person_name:string|null;site_name:string;relationship?:string;shared?:{role?:string}};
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
  internal_rules_receipt: "Identifica la versión del reglamento que se entregará.",
  irl: "Completa los datos del frente y revisa los riesgos, medidas y sustancias de la tarea.",
  pts: "Ajusta la pauta a la actividad y a los controles de esta obra.",
  pts_receipt: "Revisa el PTS vinculado e indica quién instruye.",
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
export default function JavieraStudio({siteId="",onBack,initialView="select",initialCode}:{siteId?:string;onBack:()=>void;initialView?:"select"|"formats";initialCode?:string}){
  const [catalog,setCatalog]=useState<Catalog[]>([]);
  const [dossiers,setDossiers]=useState<Dossier[]>([]);
  const [dossier,setDossier]=useState("");
  const [issuedPts,setIssuedPts]=useState<{folio:string;label:string}[]>([]);
  const [selected,setSelected]=useState<string[]>([]);
  const [drafts,setDrafts]=useState<Draft[]>([]);
  const [current,setCurrent]=useState<Draft|null>(null);
  const [content,setContent]=useState<Content|null>(null);
  const [step,setStep]=useState<"worker"|"select"|"dossier"|"edit"|"formats">(initialView==="formats"?"formats":"worker");
  const [newWorker,setNewWorker]=useState(false);
  const [allSites,setAllSites]=useState(false);
  const [previous,setPrevious]=useState<Draft[]>([]);
  const [equipment,setEquipment]=useState("");
  const companyOnly=selected.includes("sworn_declaration");
  const start=(fresh:boolean)=>{
    setActivity("");setSelected([]);setNewWorker(fresh);setStep("select");setSearch("");setDossier("");setAllSites(false);
    setMessage("");setError("");
  };
  useEffect(()=>{document.querySelector(".js-studio")?.scrollIntoView({block:"start"})},[step]);
  const [mode,setMode]=useState<"data"|"design">("data");
  const [autoSave,setAutoSave]=useState(false);
  const [savingBackground,setSavingBackground]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [roleOverride,setRoleOverride]=useState("");
  const [activity,setActivity]=useState("");
  const [reference,setReference]=useState(true);
  const [search,setSearch]=useState("");
  const [newDossier,setNewDossier]=useState(false);
  const [focusField,setFocusField]=useState("");
  const [onlyMissing,setOnlyMissing]=useState(false);
  const [pendingFilter,setPendingFilter]=useState<string[]>([]);
  const [fieldPaste,setFieldPaste]=useState<string|null>(null);
  const visibleDossiers=dossiers.filter(d=>(companyOnly?!d.person_name:!!d.person_name)&&
    (allSites||!siteId||d.site_id===siteId)&&
    (searchKey([d.company_name,d.person_name,d.site_name,d.person_rut,d.shared?.role].join(" ")).includes(searchKey(search))||
      (!!d.person_rut&&!!search.trim()&&d.person_rut.replace(/[.-]/g,"").toLowerCase().includes(searchKey(search).replace(/[.-]/g,"")))));
  const activeDossier=dossiers.find(d=>d.id===dossier);
  const dirty=!!(current&&content&&JSON.stringify(current.content)!==JSON.stringify(content));
  useEffect(()=>{
    let active=true;
    Promise.all([request<Catalog[]>(root+"/catalog"),request<Dossier[]>("/javiera/v166/dossiers")])
      .then(([c,d])=>{if(active){setCatalog(c);setDossiers(d)}})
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
    f=>!f.key.startsWith("extra.direct_contractor")||activeDossier?.relationship==="subcontractor"||!!content?.values[f.key]);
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
    if(drafts.some(x=>x.id===d.id)){
      for(const key of Object.keys(values)){
        if(values[key]||!/^extra\.(employer_|worker_|representative_|site_address$|principal_)/.test(key))continue;
        const source=sources.find(x=>x.id!==d.id&&x.content.values[key]&&!x.status.errors.some(e=>e.startsWith(key+":")));
        if(source)values[key]=source.content.values[key];
      }
    }
    setCurrent(d);setContent({...d.content,values});setMode("data");setOnlyMissing(d.status.missing_fields.length>0);setPendingFilter(d.status.missing_fields.filter(key=>!values[key]));setEquipment("");setFieldPaste(null);setMessage("");setError("")};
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
  const leave=()=>!(dirty||fieldPaste||equipment.trim())||window.confirm("Hay cambios sin guardar. ¿Descartarlos y salir de esta edición?");
  const requestDraft=(id:string,code:string)=>request<Draft>(root+"/dossiers/"+encodeURIComponent(id)+"/drafts",
    json("POST",{code,guided:true,role:roleOverride.trim(),activity:code==="pts"?activity.trim():"",include_reference:reference}));
  const loadDrafts=async(id:string)=>{
    setBusy(true);setDossier(id);setError("");setMessage("");
    try{
      const existing=await readDrafts(id);
      const opened:Draft[]=[];
      const problems:string[]=[];
      for(const code of selected){
        if(code==="pts"&&!activity.trim())continue;
        try{opened.push(await requestDraft(id,code))}
        catch(e){problems.push(errorText(e))}
      }
      setPrevious(existing);setDrafts(opened);setAutoSave(true);setFieldPaste(null);
      setCurrent(null);setContent(null);setNewDossier(false);
      if(opened.length)choose(opened[0]);
      if(problems.length)setError(problems.join(" · "));
      setStep("edit");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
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
    if(!current||busy)return;
    // User initiated, open synchronously so popup blockers do not lose the result.
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite abrir una pestaña para ver el PDF.");return}
    tab.opener=null;
    const d=dirty?await save():current;
    if(!d){tab.close();return}
    setBusy(true);setError("");
    try{
      const response=await fetch("/api/v1"+root+"/drafts/"+encodeURIComponent(d.id)+"/pdf?expected_revision="+d.revision,
        {credentials:"include",cache:"no-store"});
      if(!response.ok||response.headers.get("Content-Type")?.split(";")[0]!=="application/pdf"){
        if(response.status===401)window.dispatchEvent(new Event("galant-session-ended"));
        const result=await response.json().catch(()=>null);
        throw new Error(typeof result?.detail==="string"?result.detail:"No se pudo generar el PDF. Revisa los datos y vuelve a intentarlo.");
      }
      if(tab.closed)return;
      const url=URL.createObjectURL(await response.blob());
      window.setTimeout(()=>URL.revokeObjectURL(url),120000);
      tab.location.replace(url);
    }catch(e){
      tab.close();setError(errorText(e));
    }finally{setBusy(false)}
  };
  const [batch,setBatch]=useState<string[]>([]);
  const [issued,setIssued]=useState("");
  const chosen=drafts.filter(d=>batch.includes(d.id));
  const emit=async(items:Draft[])=>{
    if(busy||fieldPaste!==null||!items.length)return;
    if(dirty){
      if(items.length!==1||items[0].id!==current?.id)return;
      const saved=await save();
      if(!saved?.status.can_issue)return;
      items=[saved];
    }
    setBusy(true);setError("");setMessage("");setIssued("");
    try{
      const result=await request<{url:string}>(root+"/dossiers/"+encodeURIComponent(dossier)+"/issue",
        json("POST",{documents:items.map(({id,revision})=>({id,revision}))}));
      setIssued(result.url);setMessage(items.length===1?"PDF emitido.":"Paquete emitido.");
      setBatch([]);
      const link=document.createElement("a");
      const file=await fetch(result.url,{credentials:"include",cache:"no-store"});
      if(!file.ok||!file.headers.get("content-type")?.includes("application/pdf")){
        throw new Error("PDF emitido. No se pudo descargar. Ábrelo desde el historial.");
      }
      const objectUrl=URL.createObjectURL(await file.blob());
      link.href=objectUrl;link.download="JAVIERA-"+(items.length>1?"paquete":items[0].code)+".pdf";
      link.click();window.setTimeout(()=>URL.revokeObjectURL(objectUrl),60000);
    }catch(e){setError(errorText(e))}
    finally{setBusy(false)}
  };
  useEffect(()=>{setBatch([]);setIssued("")},[dossier]);
  useEffect(()=>{
    setIssuedPts([]);
    if(!dossier||current?.code!=="pts_receipt")return;
    let active=true;
    request<{folio:string;label:string}[]>(root+"/dossiers/"+encodeURIComponent(dossier)+"/issued-pts")
      .then(rows=>{if(active)setIssuedPts(rows)})
      .catch(e=>{if(active)setError(errorText(e))});
    return()=>{active=false};
  },[dossier,current?.code,issued]);
  return <div className="js-studio">
    <header className="js-top">{step!=="formats"&&!newDossier&&<button type="button" disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver</button>}<div><strong>JAVIERA · Documentos</strong><small>Emisión individual y por lote</small></div></header>
    <div className="js-page">
    {step==="formats"?<JavieraStudioFormats catalog={catalog} initialCode={initialCode} onBack={initialView==="formats"?onBack:()=>setStep("worker")}/>:<>
      <div className="js-head">
        <h1>{step==="worker"?"¿Es un trabajador nuevo?":step==="select"?"¿Qué documentos necesitas?":step==="dossier"?(companyOnly?"Elige la empresa":newDossier?"Datos del trabajador":"Busca al trabajador"):"Revisa y descarga"}</h1>
        <div className="js-steps">{["worker","select","dossier","edit"].map((s,i)=><span aria-current={step===s?"step":undefined} className={step===s?"active":""} key={s}>{i+1}. {["Inicio","Documentos","Datos","PDF"][i]}</span>)}</div>
      </div>
      {step==="worker"&&<section className="js-panel">
        <div className="js-start">
          <button onClick={()=>start(true)}><Plus size={24}/><span>Sí, trabajador nuevo<small>Elige los documentos y completa su primera ficha.</small></span></button>
          <button onClick={()=>start(false)}><FileText size={24}/><span>No, ya está registrado<small>Recupera sus datos por nombre o RUT.</small></span></button>
        </div>
        <div className="js-actions"><JavieraHistory/><button disabled={!catalog.length} onClick={()=>setStep("formats")}><Settings2 size={16}/> Administrar formatos</button></div>
      </section>}
      {error&&<div className="js-error" role="alert"><AlertCircle size={17}/>{error}</div>}{message&&<div className="js-success" role="status"><Check size={17}/>{message}</div>}
      {step==="select"&&<section className="js-panel">
        <div className="js-work-head"><p>{newWorker?"Trabajador nuevo":"Trabajador registrado"} · Marca uno o varios documentos.</p>
          <div className="js-inline"><button onClick={()=>setSelected(catalog.filter(d=>["irl","ppe_delivery","induction","internal_rules_receipt"].includes(d.code)).map(d=>d.code))}>Prevención e ingreso</button>
          <button disabled={!selected.length} onClick={()=>setSelected([])}>Limpiar</button></div></div>
        <div className="js-doc-grid">{catalog.map(d=><label className={selected.includes(d.code)?"checked":""} key={d.code}><input type="checkbox" checked={selected.includes(d.code)} onChange={e=>setSelected(old=>e.target.checked?(d.code==="sworn_declaration"?[d.code]:[...old.filter(x=>x!=="sworn_declaration"),d.code]):old.filter(x=>x!==d.code))}/><FileText size={20}/><div><strong>{d.title}</strong><small>{d.area}</small></div></label>)}</div>
      {selected.includes("pts")&&<label className="js-form-label">¿Qué actividad cubre el PTS?
        <input value={activity} maxLength={180} placeholder="Ej. Montaje de moldajes" onChange={e=>setActivity(e.target.value)}/></label>}
      <div className="js-actions"><button onClick={()=>setStep("worker")}>Atrás</button>
        <button className="primary" disabled={!selected.length||(selected.includes("pts")&&!activity.trim())}
          onClick={()=>{setError("");setRoleOverride("");setNewDossier(newWorker&&!companyOnly);setStep("dossier")}}>Continuar {selected.length>0?"("+selected.length+")":""}</button></div></section>}
      {step==="dossier"&&<>
        {!newDossier?<section className="js-panel">
          <div className="js-work-head"><p>Elige {companyOnly?"la empresa":"una persona"} para preparar {selected.length===1?"el documento":"los documentos"} con fecha de hoy.</p>
            {siteId&&<label className="js-checkbox"><input type="checkbox" checked={allSites} disabled={busy} onChange={e=>setAllSites(e.target.checked)}/>Todas las obras</label>}</div>
          <label className="js-form-label">{companyOnly?"Empresa":"Nombre, RUT o empresa"}
            <input type="search" autoFocus disabled={busy} value={search} onChange={e=>setSearch(e.target.value)} placeholder={companyOnly?"Buscar empresa":"Buscar trabajador"}/></label>
          <label className="js-form-label">Cargo para estos borradores (opcional)
            <input list="studio-roles" disabled={busy} maxLength={160} placeholder="Usar el cargo del expediente"
              value={roleOverride} onChange={e=>setRoleOverride(e.target.value)}/>
            <datalist id="studio-roles">{[...new Set(catalog.filter(c=>selected.includes(c.code)).flatMap(c=>c.roles||[]))].map(r=><option key={r} value={r}/>)}</datalist>
          </label>
          <div className="js-dossier-list">{visibleDossiers.map(d=><button className="js-person" key={d.id} disabled={busy} onClick={()=>void loadDrafts(d.id)}>
            <span>{d.person_name||d.company_name}<small>{[d.person_rut,d.person_name&&d.company_name,d.site_name,d.shared?.role].filter(Boolean).join(" · ")}</small></span>
            {busy&&d.id===dossier?"Preparando…":"→"}</button>)}</div>
          {!visibleDossiers.length&&!busy&&<p role="status" className="js-note">Sin resultados. {siteId&&!allSites?"Prueba en todas las obras o agrega una ficha.":"Puedes agregar una ficha aquí."}</p>}
          <div className="js-actions"><button disabled={busy} onClick={()=>setStep("select")}>Atrás</button>
            <button disabled={busy} onClick={()=>{setRoleOverride("");setNewDossier(true)}}><Plus size={16}/>{companyOnly?"Agregar empresa":"Buscar en la obra o registrar trabajador"}</button></div>
        </section>:busy?<p role="status">Preparando documentos…</p>:<JavieraStudioNewDossier initialSite={siteId} newWorker={newWorker} selected={selected}
          needsRole={catalog.some(c=>selected.includes(c.code)&&c.fields.some(f=>f.key==="role"))}
          onCancel={()=>{setNewDossier(false);if(newWorker&&!companyOnly)setStep("select")}}
          onOpen={d=>{setSearch("");setDossiers(old=>[d,...old.filter(x=>x.id!==d.id)]);void loadDrafts(d.id)}}/>}
      </>}
      {step==="edit"&&<>
      {issued&&<a className="js-output" target="_blank" rel="noopener noreferrer" href={issued}>Abrir último PDF emitido</a>}

      {activeDossier&&<div className="js-context"><strong>{activeDossier.person_name||"Expediente de empresa"}</strong>
        <span>{activeDossier.company_name} · {activeDossier.site_name}{activeDossier.shared?.role?" · "+activeDossier.shared.role:""}</span></div>}
      <div className={"js-editor"+(paper&&!invalid&&!current?.status.warnings?.length?" js-simple-paper":"")} aria-busy={busy}>
        <aside className="js-panel js-docs"><h2>Documentos</h2><small>Para esta selección</small><div className="js-side-list">{drafts.map(d=><button key={d.id} disabled={busy} aria-pressed={current?.id===d.id} className={current?.id===d.id?"active":""} onClick={()=>void openPreparedDocument(d)}><FileText size={16}/><span>{d.content.title}<small>{d.content.values["extra.activity"]|| (d.status.can_issue?"Listo para descargar":"Requiere revisión")}</small></span>{d.status.missing_fields.length>0&&<span className="js-red">{d.status.missing_fields.length}</span>}</button>)}</div>
          {drafts.length>1&&<details className="js-batch"><summary>Emitir varios PDF</summary>
            {drafts.map(d=><label className="js-checkbox" key={d.id}>
              <input type="checkbox" checked={batch.includes(d.id)}
                disabled={busy||dirty||!d.status.can_issue||(!batch.includes(d.id)&&chosen.length>=10)}
                onChange={e=>setBatch(e.target.checked?[...batch,d.id]:batch.filter(id=>id!==d.id))}/>
              {d.content.title} · {d.content.values["extra.activity"]} v{d.revision}
              {!d.status.can_issue&&" · Incompleto"}</label>)}
            <button className="primary" disabled={busy||!!equipment.trim()||dirty||fieldPaste!==null||chosen.length<2||chosen.some(d=>!d.status.can_issue)}
              onClick={()=>void emit(chosen)}>Emitir paquete ({chosen.length})</button>
          </details>}
          {previous.length>0&&<details><summary>Borradores anteriores ({previous.length})</summary>
            {previous.map(d=><button key={d.id} disabled={busy} onClick={()=>{if(leave()){choose(d);setAutoSave(false)}}}>{d.content.title}{d.code==="pts"&&d.content.values["extra.activity"]?" · "+d.content.values["extra.activity"]:""} · {d.content.values["event.date"]} · v{d.revision}</button>)}</details>}
          <details open={!current||undefined}><summary>Crear otra copia</summary>{selected.includes("irl")&&<p className="js-note">IRL · DPR-IRL-03 v9.1 · Carta. Verifica la matriz y completa los datos del frente y de las sustancias.</p>}{selected.includes("pts")&&<label className="js-checkbox"><input type="checkbox" disabled={busy} checked={reference} onChange={e=>setReference(e.target.checked)}/> Cargar pauta técnica del cargo para PTS</label>}{selected.map(code=><div className="js-create" key={code}>{code==="pts"&&<label className="js-form-label">Actividad del PTS<input maxLength={180} disabled={busy} value={activity} onChange={e=>setActivity(e.target.value)} placeholder="Ej. Montaje de moldajes"/></label>}<button disabled={busy||(code==="pts"&&!activity.trim())} onClick={()=>void create(code)}><Plus size={15}/> {catalog.find(x=>x.code===code)?.title||code}</button></div>)}
          <button className="primary" disabled={busy} onClick={()=>void prepareSelected()} style={{width:"100%"}}>Preparar seleccionados</button></details>
          <JavieraHistory key={dossier+issued} dossier={dossier}/>
          <button className="js-back" disabled={busy} onClick={()=>{if(leave()){setStep("worker");setDossier("");setSearch("");setCurrent(null);setContent(null);setEquipment("");setFieldPaste(null);setMessage("");setError("")}}}>Volver al inicio</button>
        </aside>
        <main className="js-panel js-work">
          {!current||!content?<div className="js-empty"><FileText size={44}/><h2>Selecciona o crea un borrador</h2><p>Cada PTS puede ser un documento distinto para el mismo cargo y expediente.</p></div>:<>
            <div className="js-work-head"><div><h2>{content.title||config?.title}</h2>{current.provenance.format&&<small>Formato {current.provenance.format.role||"general"} · Versión {current.provenance.format.revision}</small>}<small role="status">{savingBackground?"Guardando borrador…":dirty?"Cambios sin guardar":"Versión "+current.revision+" · guardada"}</small></div><div className="js-work-actions"><label className="js-checkbox"><input type="checkbox" checked={autoSave} disabled={busy} onChange={e=>setAutoSave(e.target.checked)}/> Autoguardar</label>{editable&&<button disabled={busy||fieldPaste!==null||!!equipment.trim()} onClick={()=>void preview()}><Eye size={16}/> Vista previa</button>}{(!autoSave||dirty)&&<button disabled={busy||fieldPaste!==null||!dirty} onClick={()=>void save()}><Save size={16}/> Guardar</button>}</div></div>
            <fieldset className="js-fieldset" disabled={busy&&!savingBackground}><div className="js-tabs"><button aria-pressed={mode==="data"} className={mode==="data"?"active":""} onClick={()=>setMode("data")}>Datos {missing.length>0&&<span>{missing.length}</span>}</button><button aria-pressed={mode==="design"} className={mode==="design"?"active":""} disabled={!!fieldPaste} onClick={()=>setMode("design")}><Settings2 size={16}/> Editar documento</button></div>
            {mode==="data"?<>
              {(!paper||missing.length>0)&&<h3>{missing.length?"Completa "+missing.length+(missing.length===1?" dato":" datos"):invalid?"Revisa los avisos del documento":"Datos completos"}</h3>}
              {current.code!=="ppe_delivery"&&documentHelp[current.code]&&<p>{documentHelp[current.code]}</p>}
              {current.code==="pts_receipt"&&content.values["event.pts_folio"]&&<p>
                PTS · {content.values["event.pts_title"]||content.values["event.pts_folio"]} <button onClick={()=>inspect("event.pts_folio")}>Cambiar PTS</button>
              </p>}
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
              <div className="js-inline"><label className="js-checkbox"><input type="checkbox" checked={!onlyMissing} onChange={e=>{setPendingFilter(missing.map(f=>f.key));setOnlyMissing(!e.target.checked)}}/> Revisar datos precargados y opcionales</label>{!paper&&!onlyMissing&&<button disabled={fieldPaste!==null} onClick={()=>setFieldPaste("")}>Pegar datos en bloque</button>}</div>{fieldPaste!==null&&<div className="js-paste"><strong>Pegar nombre de campo y valor</strong><p>Usa dos columnas separadas por tabulación, una fila por campo. Puedes utilizar el nombre mostrado o su clave. Los campos no reconocidos se rechazan.</p><textarea aria-label="Campos y valores" rows={5} value={fieldPaste} onChange={e=>setFieldPaste(e.target.value)}/><div className="js-actions"><button onClick={()=>setFieldPaste(null)}>Cancelar</button><button className="primary" onClick={()=>{const rows=fieldPaste.trim().split(/\r?\n/).filter(Boolean).map(x=>x.split("\t"));const values:Record<string,string>={};const unknown:string[]=[];for(const [key,...parts] of rows){const f=fields.find(f=>f.key===key.trim()||f.label.toLocaleLowerCase()===key.trim().toLocaleLowerCase());if(!f||locked(f.key)||parts.length!==1||f.key in values)unknown.push(key);else values[f.key]=parts.join("\t")}if(unknown.length){setError("Revisa las filas desconocidas, duplicadas, protegidas o con más de dos columnas. "+unknown.join(", "));return}if(Object.keys(values).length&&window.confirm("¿Actualizar "+Object.keys(values).length+" campos de este borrador?")){change(old=>({...old,values:{...old.values,...values}}));setFieldPaste(null);setError("")}}}>Aplicar datos</button></div></div>}<div className="js-fields">{fields.filter(f=>!(paper&&f.key==="event.epp_items")&&(!onlyMissing||pendingFilter.includes(f.key)||missing.includes(f))).map(f=>{const v=content.values[f.key]||"";const bad=required(f)&&blank(v);const errors=errorsFor(f.key,f.type);const changeValue=(value:string)=>{if(!locked(f.key)){
                  if(onlyMissing&&!pendingFilter.includes(f.key))setPendingFilter(old=>[...old,f.key]);
                  if(paper&&f.key==="role"&&config?.equipment&&!content.equipment?.length){
                    const next=roleEquipment(value);
                    const keep=items;
                    const additions=next.filter(name=>!keep.some(item=>searchKey(item)===searchKey(name)));
                    if(keep.length+additions.length>0&&keep.length+additions.length<=30)updateItems([...keep,...additions]);
                  }
                  change(old=>({...old,values:{...old.values,[f.key]:value}}))
                }};return <label key={f.key} className={"js-form-label "+(bad||errors.length?"invalid":"")}>{f.label}{bad&&<small>Falta completar</small>}{f.key==="event.pts_folio"?<select id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}>
                <option value="">{issuedPts.length?"Seleccionar PTS emitido":"Emite primero el PTS de este expediente"}</option>
                {v&&!issuedPts.some(pts=>pts.folio===v)&&<option value={v}>{v}</option>}
                {issuedPts.map(pts=><option key={pts.folio} value={pts.folio}>{pts.label}</option>)}
              </select>:f.type==="textarea"?<textarea id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}/>:f.type==="select"?<select id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}>
                <option value="">Seleccionar</option>{Object.entries("options" in f?(f.options||{}):{}).map(([key,label])=><option key={key} value={key}>{label}</option>)}
              </select>:<input id={"studio-"+f.key} aria-invalid={bad||!!errors.length} aria-required={required(f)} readOnly={locked(f.key)} placeholder={f.key==="event.work_front"?"Ej. Torre B, piso 2":f.key==="contract.schedule"?"Ej. Lunes a viernes de 8:00 a 17:00":undefined} type={["date","month"].includes(f.type)&&!invalidDate(f.type,v)?f.type:"text"} value={v} onChange={e=>changeValue(e.target.value)}/>} {locked(f.key)&&<small>{f.key==="role"?"Cargo vinculado al contenido.":f.key==="extra.activity"?"Actividad vinculada al formato.":"Dato del expediente."}</small>}{errors.map(e=><small key={e}>{e}</small>)}</label>})}</div>{(missingSections.length>0||missingBlocks.length>0||noBlocks)&&<div className="js-actions"><button disabled={!!fieldPaste} onClick={()=>setMode("design")}>Completar apartados pendientes →</button></div>}</>:<>
            {structuredInstrument&&<p className="js-note">Puedes cambiar la redacción de las cláusulas y añadir pactos. Los cambios se aplican solo a este borrador.</p>}
            <JavieraStudioLayout onField={inspect} config={config} key={current.id} content={content} onChange={next=>{setMessage("");setContent(next)}} requiredSections={config?.required_sections} allowFields/></>}</fieldset>
            <div className="js-issue">
              <span>{equipment.trim()?"Agrega el equipo pendiente":invalid?"Completa los datos señalados":dirty?"Se guardará al emitir":"Documento listo para imprimir"}</span>
              <button className="primary" disabled={busy||!!equipment.trim()||fieldPaste!==null||invalid||(!dirty&&!current.status.can_issue)}
                onClick={()=>void emit([current])}>Emitir y descargar PDF</button>
            </div>

          </>}
        </main>
        {(!paper||invalid||!!current?.status.warnings?.length)&&<aside className="js-panel js-control"><h2>Control de datos</h2>{content&&current?<><div role="status" className={"js-count "+(invalid?"red":dirty||!editable?"neutral":"green")}>
            {invalid?"Datos pendientes":dirty?"Guarda para validar los cambios":"Listo para emitir"}
          </div>
          {missing.map(f=><button key={f.key} disabled={busy} className="js-pending" onClick={()=>inspect(f.key)}>
            <AlertCircle size={15}/>{f.label}{blank(content.values[f.key])?"": " · "+errorsFor(f.key,f.type).join(" ")}
          </button>)}
          {current.status.warnings?.map((w,i)=><p key={i} className="js-note">{w}</p>)}
          {generalErrors.map((e,i)=><div className="js-error" key={i}>{dirty?"Última revisión guardada · ":""}{e}</div>)}
          {(noBlocks||blank(content.title)||missingBlocks.length>0)&&editable&&<button disabled={busy||!!fieldPaste} className="js-pending" onClick={()=>setMode("design")}>
            <AlertCircle size={15}/>{blank(content.title)?"Falta el título":noBlocks?"Agrega contenido al documento":missingBlocks.length+" apartados sin completar"}
          </button>}
          {missingSections.map(section=><button key={section} className="js-pending" disabled={busy||!!fieldPaste||content.blocks.length>=150}
            onClick={()=>{change(old=>({...old,blocks:[...old.blocks,{kind:"text",section,title:section,text:"",rows:[]}]}));setMode("design")}}>
            <Plus size={15}/>Agregar apartado obligatorio · {section}
          </button>)}
          <div className="js-note">La emisión no acredita firma ni entrega.</div>{current.provenance.reference&&<div className="js-note">Datos del cargo {current.provenance.reference.role}. Comprueba que correspondan al cargo y actividad actuales.</div>}{current.provenance.historical_template_revision&&<div className="js-note">Texto histórico recuperado · revisión {current.provenance.historical_template_revision}.</div>}</>:<p>Los faltantes aparecerán al seleccionar un documento.</p>}</aside>}
      </div></>}
    </>}
    </div>
  </div>
}
