import {useEffect,useState} from "react";
import {ArrowLeft,Save} from "lucide-react";
import {request,requestResponse} from "./api";
import type {Catalog,Content} from "./javiera-studio-types";
import JavieraStudioLayout from "./JavieraStudioLayout";
import JavieraWorksiteSettings from "./JavieraWorksiteSettings";
import JavieraMasterMatrices from "./JavieraMasterMatrices";
import JavieraPdfViewer,{JavieraLoading} from "./JavieraPdfViewer";
import {pdfName} from "./javiera-pdf-name";
import {formatReview} from "./javiera-format-review";

type Scope={code:string;role:string;activity:string};
type Format=Scope&{revision:number;content:Content;inherited?:string;suggestions?:string[];requires_review:boolean};
const endpoint="/javiera/studio/formats/";
export default function JavieraStudioFormats({catalog,onBack,initialCode,allowWorksiteCreate=true}:{catalog:Catalog[];onBack:()=>void;initialCode?:string;allowWorksiteCreate?:boolean}){
  const [workspace,setWorkspace]=useState<"matrices"|"formats">(initialCode?"formats":"matrices");
  const [overview,setOverview]=useState<Record<string,Format|null>>({});
  const [overviewRevision,setOverviewRevision]=useState(0);
  const [filters,setFilters]=useState<Scope>({code:initialCode||catalog[0]?.code||"irl",role:"",activity:""});
  const {code,role,activity}=filters;
  // Keep the exact search as well as the canonical scope returned by the API.
  // The server may expand an alias, so comparing labels to the response is unsafe.
  const [opened,setOpened]=useState<{query:Scope;format:Format}|null>(null);
  const loaded=opened?.format;
  const [layout,setLayout]=useState<Content|null>(null);
  const [busy,setBusy]=useState(false);
  const [generating,setGenerating]=useState(false);
  const [pdf,setPdf]=useState<{url:string;title:string;filename:string}|null>(null);
  useEffect(()=>()=>{if(pdf)URL.revokeObjectURL(pdf.url)},[pdf]);
  const [bulk,setBulk]=useState<string[]>([]);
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
  useEffect(()=>{
    if(workspace!=="formats")return;
    let cancelled=false;
    void Promise.all(catalog.map(async c=>{try{return [c.code,await request<Format>(endpoint+encodeURIComponent(c.code))] as const}catch{return [c.code,null] as const}})).then(rows=>{if(!cancelled)setOverview(Object.fromEntries(rows));});
    return()=>{cancelled=true};
  },[workspace,catalog,overviewRevision]);
  const open=async(next:Scope=filters)=>{
    if(busy||(!next.role.trim()&&!!next.activity.trim())||!leave())return;
    setBusy(true);setError("");setMessage("");
    try{
      const qs=new URLSearchParams({role:next.role.trim(),activity:next.activity.trim()});
      const data=await request<Format>(endpoint+encodeURIComponent(next.code)+"?"+qs);
      if(data.code!==next.code||!!next.role.trim()!==!!data.role||!!next.activity.trim()!==!!data.activity)
        throw new Error("No se pudo confirmar el cargo o la actividad. Revisa la selección.");
      setFilters(next);setOpened({query:next,format:data});setLayout(data.content);setBulk([]);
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
    setBusy(true);setGenerating(true);setError("");
    try{
      const equipment=layout.equipment?.length?layout.equipment:loaded.suggestions;
      const response=await requestResponse(endpoint+encodeURIComponent(loaded.code)+"/preview",{
        method:"POST",body:JSON.stringify({...layout,equipment,values:{}})
      });
      if(!response.headers.get("Content-Type")?.startsWith("application/pdf"))throw new Error("No se recibió el PDF.");
      const url=URL.createObjectURL(await response.blob());
      setPdf({url,title:layout.title,filename:pdfName(layout.title,"Vista previa")});
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false);setGenerating(false)}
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
      if(!loaded.role&&!loaded.activity)setOverview(old=>({...old,[loaded.code]:result}));
      setMessage("Formato guardado. Se usará en los nuevos borradores.");
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const applyDesign=async()=>{
    if(!loaded||!layout||busy||stale||!bulk.length)return;
    if(!window.confirm("¿Aplicar encabezado, pie y estilo visual de este diseño a "+bulk.length+" formatos seleccionados? No se copiarán textos técnicos, riesgos ni datos personales."))return;
    setBusy(true);setError("");setMessage("");
    try{
      const targets=await Promise.all(bulk.map(async key=>{
        const [code,role]=JSON.parse(key) as [string,string];
        const target=await request<Format>(endpoint+encodeURIComponent(code)+"?"+new URLSearchParams({role,activity:""}));
        return {code:target.code,role:target.role,activity:target.activity,expected_revision:target.revision};
      }));
      const result=await request<{updated:number}>(endpoint+"bulk-design",{method:"POST",body:JSON.stringify({
        targets,style:layout.style||{},header:layout.header||"",footer:layout.footer||""
      })});
      setBulk([]);setOverviewRevision(n=>n+1);setMessage(result.updated+" formatos actualizados. Solo se modificó su apariencia.");
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  };
  const current=catalog.find(c=>c.code===loaded?.code);
  const applicable=catalog.find(c=>c.code===code);
  const options=loaded?[
    ...catalog.map(c=>({key:JSON.stringify([c.code,""]),name:c.title+" · General"})),
    ...(current?.roles||[]).map(role=>({key:JSON.stringify([loaded.code,role]),name:current?.title+" · "+role}))
  ].filter(o=>o.key!==JSON.stringify([loaded.code,loaded.role])):[];
  if(workspace==="matrices")return <JavieraMasterMatrices onBack={onBack} onFormats={()=>setWorkspace("formats")}/>;
  return <>
    <div className="js-head"><div>
      <button disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver a documentos</button>
      <h1 style={{marginTop:12}}>Configuración de documentos</h1>
      <p>Organiza el contenido, las tablas y los campos que se reutilizarán en nuevos borradores.</p>
    </div></div>
    <div className="jm-workspace"><div className="jm-tabs"><button disabled={busy} onClick={()=>{if(leave()){setOpened(null);setLayout(null);setWorkspace("matrices")}}}>Matrices y diagnóstico</button><button className="active" aria-current="page">Diseño de formatos</button></div>
    <div className="js-panel"><h2>Todos los formatos generales</h2><p>Selecciona un documento para editar su diseño. Los riesgos y datos de cargos se editan en matrices.</p><div className="jm-table-scroll"><table className="jm-table"><thead><tr><th>Documento</th><th>Revisión</th><th>Diagnóstico de estructura</th><th>Acción</th></tr></thead><tbody>{catalog.map(c=>{const f=overview[c.code];const problems=f?[...(!f.content.title.trim()?["Falta título"]:[]),...((f.content.extra_fields||[]).filter(x=>!x.label.trim()).map(()=> "Campo adicional sin nombre")),...((c.required_sections||[]).filter(s=>!f.content.blocks.some(b=>(b.section||b.title)===s)).map(s=>"Falta apartado: "+s))]:[];return <tr key={c.code}><th scope="row">{c.title}</th><td>{f?f.revision?"r"+f.revision:"Base":f===null?"No disponible":"Cargando…"}</td><td>{f?problems.length?problems.join(" · "):"Sin faltantes estructurales detectados":f===null?"No se pudo consultar":"Pendiente de consulta"}</td><td><button disabled={busy} onClick={()=>void open({code:c.code,role:"",activity:""})}>Editar</button></td></tr>})}</tbody></table></div><small>No equivale a revisión de contenido técnico ni a verificación PDF de impresión.</small></div></div>
    <details className="js-panel"><summary>Configuración de obra</summary><JavieraWorksiteSettings allowCreate={allowWorksiteCreate}/></details>
    <details className="js-panel js-format-source" aria-busy={busy}><summary>Formato específico por cargo o actividad (opcional)</summary>
      <div className="js-fields">
        <label className="js-form-label">Editar formato específico
          <select disabled={busy} value={code} onChange={e=>search({code:e.target.value,role:"",activity:""})}>
            {catalog.map(c=><option key={c.code} value={c.code}>{c.title}</option>)}
          </select>
        </label>
        <label className="js-form-label">Cargo (vacío para formato general)
          {applicable?.roles?.length?<select disabled={busy} value={role} onChange={e=>search({...filters,role:e.target.value})}><option value="">General</option>{applicable.roles.map(name=><option key={name} value={name}>{name}</option>)}</select>:<input disabled={busy} value={role} maxLength={160} aria-invalid={invalid} onChange={e=>search({...filters,role:e.target.value})} placeholder="Opcional"/>}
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
    </details>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {message&&<div className="js-success" role="status">{message}</div>}
    {loaded&&layout&&<div className="js-panel js-format-design">
      <div className="js-work-head">
        <div><h2>{current?.title} · {loaded.role||"General"} {loaded.activity&&" · "+loaded.activity}</h2>
          <small role="status">{dirty?"Cambios sin guardar":"Formato disponible"}</small>
        </div>
        <div className="js-inline">
          {loaded.revision>0&&<button disabled={busy||stale} onClick={()=>void readBase()}>Restaurar plantilla inicial</button>}
          <button disabled={busy||stale||missingTitle} onClick={()=>void preview()}>Vista previa PDF</button>
          <button className="primary" disabled={!canSave} onClick={()=>void save()}><Save size={16}/> Guardar formato</button>
        </div>
      </div>
      <>
        {loaded.inherited&&<p className="js-note">Partes de una copia de {loaded.inherited}. Al guardar, solo cambiará el formato de {loaded.role}.</p>}
        <details className="js-note">
          <summary>Aplicar apariencia a varios formatos</summary>
          <p>Selecciona documentos o cargos. Se reutilizan encabezado, pie y fuente; no se cambian riesgos, cláusulas ni datos personales.</p>
          <div className="js-inline"><button disabled={busy||stale} onClick={()=>setBulk(options.filter(o=>!["irl","induction"].includes(JSON.parse(o.key)[0])).map(o=>o.key))}>Seleccionar excepto IRL e inducción</button><button disabled={busy||stale} onClick={()=>setBulk([])}>Limpiar</button></div>
          <div style={{maxHeight:240,overflow:"auto"}}>{options.map(option=><label className="js-checkbox" key={option.key}><input type="checkbox" disabled={busy||stale} checked={bulk.includes(option.key)} onChange={e=>setBulk(old=>e.target.checked?[...old,option.key]:old.filter(key=>key!==option.key))}/>{option.name}</label>)}</div>
          <button disabled={busy||stale||!bulk.length} onClick={()=>void applyDesign()}>Aplicar a {bulk.length} formatos</button>
        </details>
        <div className="js-note">Escribe solo contenido reutilizable. Los nombres, RUT y otros datos personales se completan en cada borrador.</div>
        {(missingTitle||missingLabel)&&<div role="alert" className="js-error">Completa el título y los nombres de todos los datos adicionales.</div>}
        <fieldset className="js-fieldset" disabled={busy||stale}>
          <JavieraStudioLayout config={current} templateRole={loaded.role} suggestions={loaded.suggestions} key={JSON.stringify([loaded.code,loaded.role,loaded.activity,loaded.revision])}
            requiredSections={current?.required_sections} content={layout} onChange={setLayout} allowFields/>
        </fieldset>
      </>
    </div>}
    {generating&&<div className="jx-generation-overlay"><JavieraLoading title="Generando vista previa del formato"/></div>}
    {pdf&&<JavieraPdfViewer {...pdf} onClose={()=>setPdf(null)}/>}
  </>
}

