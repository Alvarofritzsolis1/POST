import {useEffect, useState} from "react";
import {ArrowLeft, Check, FileText, Plus, Save, Eye, AlertCircle, Settings2} from "lucide-react";
import {request} from "./api";
import "./javiera-studio.css";
import JavieraStudioLayout from "./JavieraStudioLayout";
import JavieraStudioFormats from "./JavieraStudioFormats";
import JavieraStudioNewDossier from "./JavieraStudioNewDossier";
import type {Catalog,Content} from "./javiera-studio-types";

type Draft = {id:string;code:string;revision:number;content:Content;provenance:{historical_template_revision:number|null;reference:null|{imported_sections:number;status:string;role:string}};status:{missing_fields:string[];errors:string[];missing_blocks:number[]}};
type Dossier = {id:string;company_name:string;person_name:string|null;site_name:string;shared?:{role?:string}};
const root="/javiera/studio";
const json=(method:string,data:unknown):RequestInit=>({method,body:JSON.stringify(data)});
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
const blank=(v:string|undefined)=>!v?.trim();
export default function JavieraStudio({onBack}:{onBack:()=>void}){
  const [catalog,setCatalog]=useState<Catalog[]>([]);
  const [dossiers,setDossiers]=useState<Dossier[]>([]);
  const [dossier,setDossier]=useState("");
  const [selected,setSelected]=useState<string[]>([]);
  const [drafts,setDrafts]=useState<Draft[]>([]);
  const [current,setCurrent]=useState<Draft|null>(null);
  const [content,setContent]=useState<Content|null>(null);
  const [step,setStep]=useState<"select"|"dossier"|"edit"|"formats">("select");
  const [mode,setMode]=useState<"data"|"design">("data");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [activity,setActivity]=useState("");
  const [reference,setReference]=useState(true);
  const [search,setSearch]=useState("");
  const [newDossier,setNewDossier]=useState(false);
  const [focusField,setFocusField]=useState("");
  const [onlyMissing,setOnlyMissing]=useState(false);
  const [pendingFilter,setPendingFilter]=useState<string[]>([]);
  const [fieldPaste,setFieldPaste]=useState<string|null>(null);
  const dirty=!!(current&&content&&JSON.stringify(current.content)!==JSON.stringify(content));
  useEffect(()=>{
    let active=true;
    Promise.all([request<Catalog[]>(root+"/catalog"),request<Dossier[]>("/javiera/v166/dossiers")])
      .then(([c,d])=>{if(active){setCatalog(c);setDossiers(d)}})
      .catch(e=>{if(active)setError(errorText(e))});
    return()=>{active=false};
  },[]);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  useEffect(()=>{if(focusField&&mode==="data"){document.getElementById("studio-"+focusField)?.focus();setFocusField("")}},[focusField,mode,onlyMissing]);
  const config=catalog.find(c=>c.code===current?.code);
  const fields=[...(config?.fields||[]),...(content?.extra_fields||[])];
  const missing=fields.filter(f=>f.required!==false&&blank(content?.values[f.key]));
  const missingBlocks=content?.blocks.filter(b=>b.kind==="text"?blank(b.text):!b.rows.slice(1).some(r=>r.some(c=>!blank(c))))||[];
  const choose=(d:Draft)=>{setCurrent(d);setContent(d.content);setMode("data");setOnlyMissing(false);setFieldPaste(null);setMessage("");setError("")};
  const change=(f:(old:Content)=>Content)=>setContent(old=>old?f(old):old);
  const leave=()=>!dirty||window.confirm("Hay cambios sin guardar. ¿Salir de esta edición?");
  const loadDrafts=async(id:string)=>{
    setBusy(true);setError("");
    try{const existing=await request<Draft[]>(root+"/dossiers/"+encodeURIComponent(id)+"/drafts");setDrafts(existing);setCurrent(null);setContent(null);setStep("edit")}
    catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const create=async(code:string)=>{
    if(!dossier||busy||!leave())return;
    setBusy(true);setError("");setMessage("");
    try{
      const d=await request<Draft>(root+"/dossiers/"+encodeURIComponent(dossier)+"/drafts",json("POST",{code,activity:code==="pts"?activity:"",include_reference:reference}));
      setDrafts(old=>[d,...old]);choose(d);setActivity("");
    }catch(e){setError(errorText(e))}finally{setBusy(false)}
  };
  const prepareSelected=async()=>{
    if(!dossier||busy||!leave())return;
    const remaining=selected.filter(code=>!drafts.some(d=>d.code===code));
    const ready=remaining.filter(code=>code!=="pts"||activity.trim());
    if(!ready.length){setMessage(remaining.includes("pts")?"Indica primero la actividad del PTS.":"Los tipos seleccionados ya tienen borrador. Puedes crear otros desde la lista.");return}
    setBusy(true);setError("");setMessage("");
    const created:Draft[]=[];const problems:string[]=[];
    for(const code of ready){
      try{created.push(await request<Draft>(root+"/dossiers/"+encodeURIComponent(dossier)+"/drafts",json("POST",{code,activity:code==="pts"?activity:"",include_reference:reference})))}
      catch(e){problems.push((catalog.find(c=>c.code===code)?.title||code)+": "+errorText(e))}
    }
    setDrafts(old=>[...created,...old]);if(created.length)choose(created[0]);
    setMessage(created.length+" borradores creados."+ (remaining.includes("pts")&&!activity.trim()?" Falta indicar la actividad del PTS.":""));
    if(problems.length)setError(problems.join(" · "));
    setBusy(false);
  };
  const save=async():Promise<Draft|null>=>{
    if(!current||!content||busy)return null;
    setBusy(true);setError("");setMessage("");
    try{
      const d=await request<Draft>(root+"/drafts/"+encodeURIComponent(current.id),json("PUT",{expected_revision:current.revision,content}));
      setDrafts(old=>old.map(x=>x.id===d.id?d:x));setCurrent(d);setContent(d.content);setMessage("Borrador guardado.");return d;
    }catch(e){setError(errorText(e));return null}finally{setBusy(false)}
  };
  const preview=async()=>{
    if(!current||busy||current.code==="induction")return;
    // User initiated, open synchronously so popup blockers do not lose the result.
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite abrir una pestaña para ver el PDF.");return}
    tab.opener=null;
    const d=dirty?await save():current;
    if(d)tab.location.href="/api/v1"+root+"/drafts/"+encodeURIComponent(d.id)+"/pdf";
    else tab.close();
  };
  return <div className="js-studio">
    <header className="js-top">{step!=="formats"&&<button type="button" disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver a JAVIERA</button>}<div><strong>Centro de edición</strong><small>JAVIERA · motor documental nativo</small></div><span className="js-neutral">Piloto de migración</span></header>
    <div className="js-page">
    {step==="formats"?<JavieraStudioFormats catalog={catalog} onBack={()=>setStep("select")}/>:<>
      <div className="js-head"><div><h1>Prepara tus documentos</h1><p>Selecciona lo que necesitas, completa los datos pendientes y edita el contenido.</p></div><div className="js-steps">{["select","dossier","edit"].map((s,i)=><span className={step===s?"active":""} key={s}>{i+1}. {["Documentos","Expediente","Edición"][i]}</span>)}</div></div>
      {error&&<div className="js-error" role="alert"><AlertCircle size={17}/>{error}</div>}{message&&<div className="js-success" role="status"><Check size={17}/>{message}</div>}
      {step==="select"&&<section className="js-panel"><div className="js-work-head"><h2>¿Qué documentos necesitas?</h2><button disabled={!catalog.length} onClick={()=>setStep("formats")}><Settings2 size={17}/> Administrar formatos</button></div><p>Marca uno o varios. Solo se mostrarán sus datos correspondientes.</p><div className="js-doc-grid">{catalog.map(d=><label className={selected.includes(d.code)?"checked":""} key={d.code}><input type="checkbox" checked={selected.includes(d.code)} onChange={e=>setSelected(old=>e.target.checked?[...old,d.code]:old.filter(x=>x!==d.code))}/><FileText size={20}/><div><strong>{d.title}</strong><small>{d.area}</small></div></label>)}</div>
      <div className="js-actions"><span>{selected.length} seleccionados</span><button className="primary" disabled={!selected.length} onClick={()=>{if(selected.includes("sworn_declaration")&&selected.length>1){setError("Prepara la declaración de empresa en un expediente separado.");return}setError("");setNewDossier(false);setStep("dossier")}}>Continuar</button></div></section>}
      {step==="dossier"&&<><section className="js-panel"><div className="js-work-head"><h2>¿Para quién?</h2><button onClick={()=>setNewDossier(true)}><Plus size={16}/> Nuevo expediente</button></div><p>Recupera un expediente documental existente. Sus datos se copian al nuevo borrador sin modificar el original.</p><label className="js-form-label">Buscar por empresa, persona u obra<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar expediente…"/></label><div className="js-dossier-list">{dossiers.filter(d=>(selected.includes("sworn_declaration")?!d.person_name:!!d.person_name)&&[d.company_name,d.person_name,d.site_name].join(" ").toLocaleLowerCase().includes(search.toLocaleLowerCase())).map(d=><label key={d.id} className={dossier===d.id?"checked":""}><input type="radio" name="studio-dossier" checked={dossier===d.id} onChange={()=>setDossier(d.id)}/><div><strong>{d.person_name||d.company_name}</strong><small>{d.company_name} · {d.site_name} {d.shared?.role&&" · "+d.shared.role}</small></div></label>)}</div>
      {!dossiers.length&&<p className="js-note">No hay expedientes disponibles. Crea uno con el botón Nuevo expediente.</p>}
      <div className="js-actions"><button onClick={()=>{setDossier("");setStep("select")}}>Atrás</button><button className="primary" disabled={!dossier||busy} onClick={()=>void loadDrafts(dossier)}>Abrir centro de edición</button></div></section>{newDossier&&<JavieraStudioNewDossier selected={selected} needsRole={catalog.some(c=>selected.includes(c.code)&&c.fields.some(f=>f.key==="role"))} onCancel={()=>setNewDossier(false)} onOpen={d=>{setDossiers(old=>[d,...old.filter(x=>x.id!==d.id)]);setDossier(d.id);setNewDossier(false);void loadDrafts(d.id)}}/>}</>}
      {step==="edit"&&<div className="js-editor">
        <aside className="js-panel js-docs"><h2>Documentos</h2><small>Expediente seleccionado</small><div className="js-side-list">{drafts.map(d=><button key={d.id} disabled={busy} className={current?.id===d.id?"active":""} onClick={()=>{if(leave())choose(d)}}><FileText size={16}/><span>{d.content.title}<small>{d.content.values["extra.activity"]||"Borrador"} · rev. {d.revision}</small></span>{d.status.missing_fields.length>0&&<span className="js-red">{d.status.missing_fields.length}</span>}</button>)}</div>
          <h3>Crear documento</h3><button className="primary" disabled={busy} onClick={()=>void prepareSelected()} style={{width:"100%"}}>Preparar seleccionados</button>{selected.map(code=><div className="js-create" key={code}>{code==="pts"&&<label className="js-form-label">Actividad del PTS<input value={activity} onChange={e=>setActivity(e.target.value)} placeholder="Ej. Montaje de moldajes"/></label>}{["irl","pts"].includes(code)&&<label className="js-checkbox"><input type="checkbox" checked={reference} onChange={e=>setReference(e.target.checked)}/> Recuperar referencia del cargo</label>}<button disabled={busy||(code==="pts"&&!activity.trim())} onClick={()=>void create(code)}><Plus size={15}/> {catalog.find(x=>x.code===code)?.title||code}</button></div>)}
          <button className="js-back" disabled={busy} onClick={()=>{if(leave()){setStep("select");setDossier("");setCurrent(null);setContent(null)}}}>Cambiar selección</button>
        </aside>
        <main className="js-panel js-work">
          {!current||!content?<div className="js-empty"><FileText size={44}/><h2>Selecciona o crea un borrador</h2><p>Cada PTS puede ser un documento distinto para el mismo cargo y expediente.</p></div>:<>
            <div className="js-work-head"><div><h2>{config?.title}</h2><small>{dirty?"Cambios sin guardar":"Revisión "+current.revision+" · borrador"}</small></div><div className="js-work-actions"><button disabled={busy||current.code==="induction"} onClick={()=>void preview()}><Eye size={16}/> PDF</button><button className="primary" disabled={busy||!dirty} onClick={()=>void save()}><Save size={16}/> Guardar</button></div></div>
            <fieldset className="js-fieldset" disabled={busy}><div className="js-tabs"><button className={mode==="data"?"active":""} onClick={()=>setMode("data")}>Datos {missing.length>0&&<span>{missing.length}</span>}</button><button className={mode==="design"?"active":""} disabled={current.code==="induction"} onClick={()=>setMode("design")}><Settings2 size={16}/> Editar documento</button></div>
            {mode==="data"?<><h3>Completa los campos de este documento</h3><p className="js-muted">Los datos recuperados se pueden corregir en el borrador. No cambian la ficha operativa ni las emisiones anteriores.</p><div className="js-inline"><label className="js-checkbox"><input type="checkbox" checked={onlyMissing} onChange={e=>{setPendingFilter(missing.map(f=>f.key));setOnlyMissing(e.target.checked)}}/> Mostrar pendientes actuales</label><button onClick={()=>setFieldPaste("")}>Pegar datos en bloque</button></div>{fieldPaste!==null&&<div className="js-paste"><strong>Pegar nombre de campo y valor</strong><p>Usa dos columnas separadas por tabulación, una fila por campo. Puedes utilizar el nombre mostrado o su clave. Los campos no reconocidos se rechazan.</p><textarea rows={5} value={fieldPaste} onChange={e=>setFieldPaste(e.target.value)}/><div className="js-actions"><button onClick={()=>setFieldPaste(null)}>Cancelar</button><button className="primary" onClick={()=>{const rows=fieldPaste.trim().split(/\r?\n/).filter(Boolean).map(x=>x.split("\t"));const values:Record<string,string>={};const unknown:string[]=[];for(const [key,...parts] of rows){const f=fields.find(f=>f.key===key.trim()||f.label.toLocaleLowerCase()===key.trim().toLocaleLowerCase());if(!f||!parts.length||f.key in values)unknown.push(key);else values[f.key]=parts.join("\t")}if(unknown.length){setError("Filas no reconocidas o duplicadas: "+unknown.join(", "));return}if(Object.keys(values).length&&window.confirm("¿Actualizar "+Object.keys(values).length+" campos de este borrador?")){change(old=>({...old,values:{...old.values,...values}}));setFieldPaste(null);setError("")}}}>Aplicar datos</button></div></div>}<div className="js-fields">{fields.filter(f=>!onlyMissing||pendingFilter.includes(f.key)).map(f=>{const v=content.values[f.key]||"";const bad=f.required!==false&&blank(v);const errors=!dirty?current.status.errors.filter(e=>e.startsWith(f.key+":")):[];const changeValue=(value:string)=>change(old=>({...old,values:{...old.values,[f.key]:value}}));return <label key={f.key} className={"js-form-label "+(bad||errors.length?"invalid":"")}>{f.label}{bad&&<small>Falta completar</small>}{f.type==="textarea"?<textarea id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}/>:f.type==="select"?<select id={"studio-"+f.key} value={v} onChange={e=>changeValue(e.target.value)}><option value="">Seleccionar</option><option value="dependiente">Dependiente</option><option value="independiente">Independiente</option>{v&&!["dependiente","independiente"].includes(v)&&<option value={v}>{v}</option>}</select>:<input id={"studio-"+f.key} type={["date","month"].includes(f.type)&&(!v||/^\d{4}-\d{2}(-\d{2})?$/.test(v))?f.type:"text"} value={v} onChange={e=>changeValue(e.target.value)}/>} {errors.map(e=><small key={e}>{e.split(":").slice(1).join(":")}</small>)}</label>})}</div><div className="js-actions">{current.code==="induction"?<div className="js-note">La diagramación de inducción está protegida. Por ahora, emite únicamente desde el formato original de JAVIERA; los datos del borrador no se trasladan automáticamente al motor anterior.</div>:<button className="primary" onClick={()=>setMode("design")}>Editar contenido →</button>}</div></>:<>
            <JavieraStudioLayout key={current.id} content={content} onChange={setContent} allowFields/></>}</fieldset>
          </>}
        </main>
        <aside className="js-panel js-control"><h2>Control de datos</h2>{content&&current?<><div className={missing.length?"js-count red":"js-count green"}>{missing.length?missing.length+" datos pendientes":"Datos de formato completos"}</div>{missing.map(f=><button key={f.key} className="js-pending" onClick={()=>{setOnlyMissing(false);setFocusField(f.key);setMode("data")}}><AlertCircle size={15}/>{f.label}</button>)}{!dirty&&current.status.errors.map(e=><div className="js-error" key={e}>{e}</div>)}{missingBlocks.length>0&&current.code!=="induction"&&<button className="js-pending" onClick={()=>setMode("design")}><AlertCircle size={15}/>{missingBlocks.length} apartados sin contenido</button>}
          <div className="js-note">Revisión técnica pendiente. Estos requisitos son los del formato migrado y no certifican cumplimiento legal.</div>{current.provenance.reference&&<div className="js-note">Se recuperaron {current.provenance.reference.imported_sections} apartados de referencia de {current.provenance.reference.role}. Comprueba que correspondan al cargo y actividad actuales.</div>}{current.provenance.historical_template_revision&&<div className="js-note">Texto histórico recuperado · revisión {current.provenance.historical_template_revision}.</div>}</>:<p>Los faltantes aparecerán al seleccionar un documento.</p>}</aside>
      </div>}
    </>}
    </div>
  </div>
}
