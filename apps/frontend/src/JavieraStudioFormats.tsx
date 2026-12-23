import {useEffect,useState} from "react";
import {ArrowLeft,Save} from "lucide-react";
import {request,requestResponse} from "./api";
import type {Catalog,Content} from "./javiera-studio-types";
import JavieraStudioLayout from "./JavieraStudioLayout";
import {formatReview} from "./javiera-format-review";

type Scope={code:string;role:string;activity:string};
type Format=Scope&{revision:number;content:Content;inherited?:string;suggestions?:string[];requires_review:boolean};
const endpoint="/javiera/studio/formats/";
export default function JavieraStudioFormats({catalog,onBack,initialCode}:{catalog:Catalog[];onBack:()=>void;initialCode?:string}){
  const [filters,setFilters]=useState<Scope>({code:initialCode||catalog[0]?.code||"irl",role:"",activity:""});
  const {code,role,activity}=filters;
  // Keep the exact search as well as the canonical scope returned by the API.
  // The server may expand an alias, so comparing labels to the response is unsafe.
  const [opened,setOpened]=useState<{query:Scope;format:Format}|null>(null);
  const loaded=opened?.format;
  const [layout,setLayout]=useState<Content|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const dirty=!!(loaded&&layout&&JSON.stringify(loaded.content)!==JSON.stringify(layout));
  const stale=!!opened&&(opened.query.code!==code||opened.query.role!==role||opened.query.activity!==activity);

  const invalid=!!activity.trim()&&!role.trim();
  const missingTitle=!!layout&&!layout.title.trim();
  const missingLabel=layout?.extra_fields?.some(f=>!f.label.trim());
  const leave=()=>!dirty||window.confirm("El diseño tiene cambios sin guardar. ¿Descartarlos?");
  const search=(next:Scope)=>{setFilters(next);setError("");setMessage("")};
  useEffect(()=>{
    if(!dirty)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  const open=async()=>{
    if(busy||invalid||!leave())return;
    setBusy(true);setError("");setMessage("");
    try{
      const qs=new URLSearchParams({role:role.trim(),activity:activity.trim()});
      const data=await request<Format>(endpoint+encodeURIComponent(code)+"?"+qs);
      if(data.code!==code||!!role.trim()!==!!data.role||!!activity.trim()!==!!data.activity)
        throw new Error("No se pudo confirmar el cargo o la actividad. Revisa la selección.");
      setOpened({query:filters,format:data});setLayout(data.content);
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const readBase=async()=>{
    if(!loaded||busy||stale||!leave())return;
    setBusy(true);setError("");setMessage("");
    try{
      const qs=new URLSearchParams({role:loaded.role,activity:loaded.activity,base:"true"});
      const base=await request<Format>(endpoint+encodeURIComponent(loaded.code)+"?"+qs);
      if(base.revision!==loaded.revision)throw new Error("El formato cambió. Vuelve a abrir el diseño.");
      setLayout(base.content);
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const canSave=dirty&&!busy&&!stale&&!invalid&&!missingTitle&&!missingLabel;
  const preview=async()=>{
    if(!loaded||!layout||busy||stale)return;
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite abrir una pestaña para ver el PDF.");return}
    tab.opener=null;
    setBusy(true);setError("");
    try{
      const equipment=layout.equipment?.length?layout.equipment:loaded.suggestions;
      const response=await requestResponse(endpoint+encodeURIComponent(loaded.code)+"/preview",{
        method:"POST",body:JSON.stringify({...layout,equipment,values:{}})
      });
      if(!response.headers.get("Content-Type")?.startsWith("application/pdf"))throw new Error("No se recibió el PDF.");
      const url=URL.createObjectURL(await response.blob());
      window.setTimeout(()=>URL.revokeObjectURL(url),120000);
      tab.location.replace(url);
    }catch(e){tab.close();setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const save=async()=>{
    if(!canSave||!loaded||!layout||!opened)return;
    setBusy(true);setError("");setMessage("");
    try{
      const result=await request<Format>(endpoint+encodeURIComponent(loaded.code),{method:"PUT",body:JSON.stringify({
        role:loaded.role,activity:loaded.activity,expected_revision:loaded.revision,content:{...layout,values:{}}
      })});
      if(result.code!==loaded.code||result.role!==loaded.role||result.activity!==loaded.activity||result.revision!==loaded.revision+1)
        throw new Error("No se pudo confirmar la revisión guardada. Conservamos tus cambios en pantalla.");
      setOpened({query:opened.query,format:{...result,suggestions:loaded.suggestions}});setLayout(result.content);
      setMessage("Versión guardada. Se usará en los nuevos borradores de este formato.");
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const current=catalog.find(c=>c.code===loaded?.code);
  const applicable=catalog.find(c=>c.code===code);
  return <>
    <div className="js-head"><div>
      <button disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver a documentos</button>
      <h1 style={{marginTop:12}}>Centro de formatos</h1>
      <p>Organiza el contenido, las tablas y los campos que se reutilizarán en nuevos borradores.</p>
    </div></div>
    <div className="js-panel js-format-source" aria-busy={busy}>
      <div className="js-fields">
        <label className="js-form-label">Documento
          <select disabled={busy} value={code} onChange={e=>search({code:e.target.value,role,activity:""})}>
            {catalog.map(c=><option key={c.code} value={c.code}>{c.title}</option>)}
          </select>
        </label>
        <label className="js-form-label">Cargo (vacío para formato general)
          <input list="studio-format-roles" disabled={busy} value={role} maxLength={160} aria-invalid={invalid} onChange={e=>search({...filters,role:e.target.value})} placeholder="Ej. Carpintero"/>
          <datalist id="studio-format-roles">{applicable?.roles?.map(name=><option key={name} value={name}/>)}</datalist>
        </label>
        {code==="pts"&&<label className="js-form-label">Actividad (opcional)
          <input disabled={busy} maxLength={180} value={activity} onChange={e=>search({...filters,activity:e.target.value})} placeholder="Ej. Montaje de moldajes"/>
        </label>}
      </div>
      {invalid&&<p role="alert" className="js-error">Indica el cargo para usar una actividad específica.</p>}
      <div className="js-format-open">
       <span>{applicable?.title||"Elige un documento"}{role.trim()?" · "+role.trim():""}{activity.trim()?" · "+activity.trim():""}</span>
       <button className="primary" disabled={busy||invalid||!catalog.length} onClick={()=>void open()}>{busy?"Abriendo diseño…":"Abrir diseño"}</button>
      </div>
      {formatReview[code]&&<details className="javiera-content-review"><summary>Qué revisar en el contenido</summary><p>{formatReview[code]}</p></details>}
      {stale&&opened&&<div className="js-note" role="status">
        La selección cambió. Abre el nuevo diseño o vuelve al anterior para continuar editándolo.{" "}
        <button disabled={busy} onClick={()=>search(opened.query)}>Volver al diseño abierto</button>
      </div>}
    </div>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {message&&!dirty&&<div className="js-success" role="status">{message}</div>}
    {loaded&&layout&&<div className="js-panel js-format-design">
      <div className="js-work-head">
        <div><h2>{current?.title} · {loaded.role||"General"} {loaded.activity&&" · "+loaded.activity}</h2>
          <small role="status">Versión {loaded.revision} · {dirty?"Cambios sin guardar":"Formato disponible"}</small>
        </div>
        <div className="js-inline">
          {loaded.revision>0&&<button disabled={busy||stale} onClick={()=>void readBase()}>Restaurar plantilla inicial</button>}
          <button disabled={busy||stale||missingTitle} onClick={()=>void preview()}>Vista previa PDF</button>
          <button className="primary" disabled={!canSave} onClick={()=>void save()}><Save size={16}/> Guardar formato</button>
        </div>
      </div>
      <>
        {loaded.inherited&&<p className="js-note">Partes de una copia de {loaded.inherited}. Al guardar, solo cambiará el formato de {loaded.role}.</p>}
        <div className="js-note">Escribe solo contenido reutilizable. Los nombres, RUT y otros datos personales se completan en cada borrador.</div>
        {(missingTitle||missingLabel)&&<div role="alert" className="js-error">Completa el título y los nombres de todos los datos adicionales.</div>}
        <fieldset className="js-fieldset" disabled={busy||stale}>
          <JavieraStudioLayout config={current} templateRole={loaded.role} suggestions={loaded.suggestions} key={JSON.stringify([loaded.code,loaded.role,loaded.activity,loaded.revision])}
            requiredSections={current?.required_sections} content={layout} onChange={setLayout} allowFields/>
        </fieldset>
      </>
    </div>}
  </>
}
