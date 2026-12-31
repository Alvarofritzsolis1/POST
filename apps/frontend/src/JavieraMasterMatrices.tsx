import {useCallback,useEffect,useMemo,useState} from "react";
import type {ChangeEvent} from "react";
import {ArrowLeft,Download,Upload,AlertCircle,Check,Search,Save} from "lucide-react";
import {request} from "./api";
import "./javiera-master-matrices.css";

export const kinds=["IRL","PTS","PERFILES","PUESTOS","SUSTANCIAS"] as const;
type Kind=typeof kinds[number];
type Version={id:string;cargo:string;sections:string[];status:string;source:string;revision:number};
type Proposal={revision:string;status:string;sections:string[];requirements:string[];activity_coverage?:{activity:string;tasks:string[]}[]};
type Cell={kind:Kind;token:string;current:Version|null;approved:Version|null;variants:Version[];issues:string[];ambiguous:boolean;proposal?:Proposal|null};
type Role={cargo:string;display_name?:string;canonical_role?:string|null;source_only?:boolean;alias_note?:string|null;cells:Cell[]};
type Snapshot={schema:string;kinds:Kind[];labels:Record<Kind,string>;columns:Record<Kind,string[]>;roles:Role[]};
type Patch={cargo:string;kind:Kind;token:string;base_id:string|null;sections:string[]};
const endpoint="/javiera/v194/master-matrices";
const short:Record<Kind,string>={IRL:"IRL · riesgos",PTS:"PTS · procedimiento",PERFILES:"Descripción",PUESTOS:"Puesto y herramientas",SUSTANCIAS:"Sustancias / HDS"};
const id=(cargo:string,kind:Kind)=>JSON.stringify([cargo,kind]);
const riskTemplate="Tarea: \nPeligro: \nRiesgo: \nMedidas: ";
const riskLabels=["Tarea","Peligro","Riesgo","Medidas"];
function riskFields(value:string):string[]|null{
  const parts=value.split(/^(Tarea|Peligro|Riesgo|Medidas): ?/m);
  if(parts[0].trim()||parts.length!==9||riskLabels.some((label,i)=>parts[i*2+1]!==label))return null;
  return riskLabels.map((_,i)=>i<3?parts[i*2+2].replace(/\n$/,""):parts[i*2+2]);
}
function initial(cell:Cell,columns:string[]){
  return cell.current?.sections.length?[...cell.current.sections]:cell.kind==="IRL"?[riskTemplate]:columns.map(()=>"");
}
function status(cell:Cell){return cell.ambiguous?"Elegir fuente":!cell.current?"Sin datos":cell.issues.length?"Revisar":cell.current.status==="approved"?"Vigente":cell.current.status==="draft"?"Borrador":"Dato inicial";}
function download(name:string,value:unknown){
  const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export default function JavieraMasterMatrices({onBack,onFormats}:{onBack:()=>void;onFormats:()=>void}){
  const [data,setData]=useState<Snapshot|null>(null);
  const [patches,setPatches]=useState<Record<string,Patch>>({});
  const [filter,setFilter]=useState("");
  const [pending,setPending]=useState(false);
  const [historical,setHistorical]=useState(false);
  const [kind,setKind]=useState<Kind|"all">("all");
  const [column,setColumn]=useState(0);
  const [active,setActive]=useState<string|null>(null);
  const [checked,setChecked]=useState<string[]>([]);
  const [find,setFind]=useState("");
  const [replacement,setReplacement]=useState("");
  const [busy,setBusy]=useState(true);
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  const [review,setReview]=useState(false);
  const patchList=Object.values(patches);
  const dirty=patchList.length>0;
  const load=useCallback(async()=>{
    setBusy(true);setError("");
    try{setData(await request<Snapshot>(endpoint));}
    catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{setBusy(false);}
  },[]);
  useEffect(()=>{void load()},[load]);
  useEffect(()=>{
    if(!dirty)return;
    const unload=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue="";};
    const navigate=(e:Event)=>{if(!window.confirm("Hay cambios de matrices sin guardar. ¿Salir y descartarlos?"))e.preventDefault();};
    window.addEventListener("beforeunload",unload);window.addEventListener("galant-before-navigate",navigate);
    return()=>{window.removeEventListener("beforeunload",unload);window.removeEventListener("galant-before-navigate",navigate);};
  },[dirty]);
  const leave=(target:()=>void)=>{if(!dirty||window.confirm("Hay cambios sin guardar. ¿Descartarlos?"))target();};
  const entries=useMemo(()=>data?.roles.flatMap(r=>r.cells.map(cell=>({cargo:r.cargo,cell,key:id(r.cargo,cell.kind)})))||[],[data]);
  const byId=useMemo(()=>new Map(entries.map(e=>[e.key,e])),[entries]);
  const rows=(data?.roles||[]).filter(r=>(historical||!r.source_only)&&((r.display_name||r.cargo).toLocaleLowerCase("es").includes(filter.toLocaleLowerCase("es"))||r.cargo.toLocaleLowerCase("es").includes(filter.toLocaleLowerCase("es")))&&(!pending||r.cells.some(c=>(kind==="all"||c.kind===kind)&&c.issues.length)));
  useEffect(()=>{if(review)document.getElementById("jm-review")?.scrollIntoView({block:"nearest",behavior:"smooth"});},[review]);
  const visibleKeys=rows.flatMap(r=>r.cells.filter(c=>kind==="all"||c.kind===kind).map(c=>id(r.cargo,c.kind)));
  const selected=active?byId.get(active):undefined;
  useEffect(()=>{if(active&&!review)document.getElementById("jm-editor")?.scrollIntoView({block:"nearest",behavior:"smooth"});},[active,review]);
  const problems=entries.filter(e=>e.cell.issues.length);
  const referenceCount=entries.filter(e=>e.cell.current?.status==="reference").length;
  function stage(cargo:string,cell:Cell,sections:string[],baseId=cell.current?.id||null){
    const key=id(cargo,cell.kind);
    setPatches(old=>{
      const next={...old};
      if(cell.current&&baseId===cell.current.id&&JSON.stringify(sections)===JSON.stringify(cell.current.sections))delete next[key];
      else next[key]={cargo,kind:cell.kind,token:cell.token,base_id:baseId,sections};
      return next;
    });
  }
  const proposalEntries=entries.filter(e=>e.cell.proposal&&!e.cell.ambiguous&&!data?.roles.find(r=>r.cargo===e.cargo)?.source_only&&(!e.cell.current||e.cell.current.status==="reference")&&!patches[e.key]);
  function prepareProposals(){
    if(!proposalEntries.length||busy)return;
    if(!window.confirm("Preparar "+proposalEntries.length+" propuestas técnicas revisables. No se publican ni acreditan las condiciones de la obra. Se mantienen las revisiones existentes y no se generarán HDS. ¿Continuar?"))return;
    setPatches(old=>{
      const next={...old};
      for(const {cargo,cell,key} of proposalEntries){
        if(!next[key]&&cell.proposal)next[key]={cargo,kind:cell.kind,token:cell.token,base_id:cell.current?.id||null,sections:[...cell.proposal.sections]};
      }
      return next;
    });
    setReview(true);setMessage("Propuestas preparadas; compara cada cargo y guarda solo como borrador.");
  }
  function sectionChange(cargo:string,cell:Cell,index:number,value:string){
    if(!data)return;
    const key=id(cargo,cell.kind);
    const existing=patches[key];
    const sections=[...(existing?.sections||initial(cell,data.columns[cell.kind]))];
    while(sections.length<=index)sections.push("");
    sections[index]=value;
    stage(cargo,cell,sections,existing?.base_id??cell.current?.id??null);
  }
  function reset(key:string){setPatches(old=>{const next={...old};delete next[key];return next;})}
  function bulkReplace(){
    if(!find||busy)return;
    const staged={...patches};let count=0;
    for(const key of checked){
      const entry=byId.get(key);
      if(!entry||entry.cell.ambiguous||!entry.cell.current||data?.roles.find(r=>r.cargo===entry.cargo)?.source_only)continue;
      const {cargo,cell}=entry;
      const current=cell.current;
      if(!current)continue;
      const before=staged[key]?.sections||current.sections;
      const after=before.map(s=>s.split(find).join(replacement));
      if(JSON.stringify(before)===JSON.stringify(after))continue;
      if(JSON.stringify(after)===JSON.stringify(current.sections))delete staged[key];
      else staged[key]={cargo,kind:cell.kind,token:cell.token,base_id:current.id,sections:after};
      count++;
    }
    setPatches(staged);setMessage(count?count+" matrices preparadas. Revisa antes de guardar.":"No se encontraron coincidencias en la selección.");setReview(!!count);
  }
  async function importFile(e:ChangeEvent<HTMLInputElement>){
    const file=e.target.files?.[0];e.target.value="";
    if(!file||!data)return;
    setError("");setMessage("");
    try{
      if(file.size>4000000)throw new Error("Archivo demasiado grande.");
      const payload=JSON.parse(await file.text()) as {schema?:unknown;changes?:unknown};
      if(payload.schema!=="javiera-matrices-v1"||!Array.isArray(payload.changes)||!payload.changes.length||payload.changes.length>200)throw new Error("El archivo debe contener schema javiera-matrices-v1 y una lista changes de 1 a 200 cambios.");
      const imported:Record<string,Patch>={};
      for(const p of payload.changes){
        if(!p||typeof p.cargo!=="string"||!kinds.includes(p.kind)||typeof p.token!=="string"||!(typeof p.base_id==="string"||p.base_id===null)||!Array.isArray(p.sections)||p.sections.length<1||p.sections.length>1500||p.sections.some((s:unknown)=>typeof s!=="string"))throw new Error("Cambio inválido en el archivo.");
        const key=id(p.cargo,p.kind);const entry=byId.get(key);
        if(!entry||entry.cell.token!==p.token)throw new Error(p.cargo+" / "+p.kind+": fuente desactualizada. Exporta nuevamente.");
        if(entry.cell.ambiguous?!entry.cell.variants.some(v=>v.id===p.base_id):p.base_id!==(entry.cell.current?.id||null))throw new Error(p.cargo+" / "+p.kind+": base incorrecta.");
        if(imported[key])throw new Error("El archivo repite "+p.cargo+" / "+p.kind);
        imported[key]={cargo:p.cargo,kind:p.kind,token:p.token,base_id:p.base_id,sections:p.sections};
      }
      if(Object.keys(imported).some(k=>patches[k])&&!window.confirm("Hay cambios locales sobre las mismas matrices. ¿Reemplazarlos por el archivo?"))return;
      setPatches(old=>({...old,...imported}));setReview(true);setMessage("Cambios importados para revisión. Aún no se guardó nada.");
    }catch(err){setError(err instanceof Error?err.message:String(err));}
  }
  async function save(){
    if(!dirty||busy||!review)return;
    if(!window.confirm("Crear borradores para "+patchList.length+" matrices. No se publicarán ni sustituirán documentos emitidos. ¿Continuar?"))return;
    setBusy(true);setError("");setMessage("");
    try{
      const result=await request<{saved:unknown[]}>(endpoint,{method:"POST",body:JSON.stringify({changes:patchList})});
      setPatches({});setReview(false);setChecked([]);setActive(null);
      setMessage(result.saved.length+" nuevas revisiones guardadas como borradores.");
      await load();
    }catch(e){setError(e instanceof Error?e.message:String(e));setBusy(false);}
  }
  return <div className="jm-workspace">
    <div className="js-head"><div><button disabled={busy} onClick={()=>leave(onBack)}><ArrowLeft size={16}/> Volver a documentos</button><h1>Configuración de documentos</h1><p>Completa y corrige el contenido de todos los cargos, sin abrir los documentos uno a uno.</p><small>Los cambios crean borradores revisables. Las revisiones aprobadas se usan para nuevos documentos; los emitidos se conservan. No se requiere Excel.</small></div></div>
    <div className="jm-tabs"><button className="active" aria-current="page">Matrices y diagnóstico</button><button disabled={busy} onClick={()=>leave(onFormats)}>Diseño de formatos</button></div>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {message&&<div className="js-success" role="status">{message}</div>}
    {!data?<div className="js-panel"><p>{busy?"Cargando matrices y revisiones reales…":"No se pudo cargar la información."}</p><button disabled={busy} onClick={()=>void load()}>Reintentar</button></div>:<>
      <div className="jm-metrics"><button onClick={()=>setPending(false)}><small>Cargos</small><strong>{data.roles.filter(r=>!r.source_only).length}</strong></button><button onClick={()=>setPending(true)}><small>Matrices con datos por revisar</small><strong>{problems.length}</strong></button><div><small>Datos iniciales sin revisión</small><strong>{referenceCount}</strong></div><button onClick={()=>setReview(!review)}><small>Cambios sin guardar</small><strong>{patchList.length}</strong></button></div>
      <div className="js-panel jm-panel" aria-busy={busy}>
        <div className="jm-toolbar"><label className="jm-search"><Search size={16}/><input aria-label="Buscar cargo" placeholder="Buscar cargo…" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
          <label><input type="checkbox" checked={pending} onChange={e=>setPending(e.target.checked)}/> Mostrar solo problemas</label>
          <label><input type="checkbox" checked={historical} onChange={e=>setHistorical(e.target.checked)}/> Ver fuentes históricas</label>
          <button disabled={busy||!proposalEntries.length} onClick={prepareProposals}>Preparar propuestas ({proposalEntries.length})</button>
          <button disabled={busy||dirty} onClick={()=>void load()}>Actualizar</button>
          <button disabled={busy} onClick={()=>download("javiera-matrices-auditoria.json",{...data,changes:patchList})}><Download size={16}/> Exportar para revisión</button>
          <label className="jm-upload"><Upload size={16}/> Importar cambios<input aria-label="Importar cambios JSON" type="file" accept=".json,application/json" disabled={busy} onChange={e=>void importFile(e)}/></label>
        </div>
        <div className="jm-tabs jm-types">{(["all",...kinds] as const).map(k=><button key={k} className={kind===k?"active":""} aria-pressed={kind===k} onClick={()=>{setKind(k);setColumn(0);setChecked([]);}}>{k==="all"?"Todos los cargos":short[k]}</button>)}</div>
        {kind!=="all"&&kind!=="IRL"&&<label className="jm-field">Campo de edición rápida <select value={column} onChange={e=>setColumn(Number(e.target.value))}>{data.columns[kind].map((c,i)=><option key={i} value={i}>{c}</option>)}</select></label>}
        <div className="jm-table-scroll"><table className="jm-table"><thead><tr><th scope="col"><input aria-label="Seleccionar matrices visibles" type="checkbox" checked={visibleKeys.length>0&&visibleKeys.every(k=>checked.includes(k))} onChange={e=>setChecked(e.target.checked?Array.from(new Set([...checked,...visibleKeys])):checked.filter(k=>!visibleKeys.includes(k)))}/></th><th scope="col">Cargo</th>{(kind==="all"?kinds:[kind]).map(k=><th scope="col" key={k}>{short[k]}</th>)}{kind!=="all"&&kind!=="IRL"&&<th scope="col">{data.columns[kind][column]}</th>}</tr></thead>
        <tbody>{rows.map(role=><tr key={role.cargo}><td><input aria-label={"Seleccionar "+role.cargo} type="checkbox" checked={role.cells.filter(c=>kind==="all"||c.kind===kind).every(c=>checked.includes(id(role.cargo,c.kind)))} onChange={e=>{const keys=role.cells.filter(c=>kind==="all"||c.kind===kind).map(c=>id(role.cargo,c.kind));setChecked(old=>e.target.checked?Array.from(new Set([...old,...keys])):old.filter(k=>!keys.includes(k)));}}/></td><th scope="row">{role.display_name||role.cargo}{role.source_only&&<small> · Fuente histórica</small>}</th>
          {role.cells.filter(c=>kind==="all"||c.kind===kind).map(c=>{const key=id(role.cargo,c.kind);return <td key={key}><button className={"jm-cell "+(c.issues.length?"problem":c.current?.status==="reference"?"reference":c.current?.status==="draft"?"draft":"")+(active===key?" selected":"")} onClick={()=>{setActive(key);setReview(false);}} aria-label={role.cargo+" "+short[c.kind]+" "+status(c)}><span>{patches[key]?"Editado":status(c)}</span><small>{c.issues.length?c.issues.length+" hallazgos":c.current?c.current.sections.length+" apartados":"Sin datos"}</small>{c.approved&&c.current?.id!==c.approved.id&&<small>Vigente r{c.approved.revision}</small>}</button></td>;})}
          {kind!=="all"&&kind!=="IRL"&&(()=>{const c=role.cells.find(c=>c.kind===kind)!;const patch=patches[id(role.cargo,kind)];return <td className="jm-inline-edit">{c.ambiguous?<small>Selecciona una fuente antes de editar.</small>:<textarea rows={2} aria-label={role.cargo+" "+data.columns[kind][column]} disabled={busy||role.source_only} value={(patch?.sections||initial(c,data.columns[kind]))[column]||""} onChange={e=>sectionChange(role.cargo,c,column,e.target.value)}/>}</td>;})()}
        </tr>)}</tbody></table>{!rows.length&&<p>No hay cargos con este filtro.</p>}</div>
        <div className="jm-legend"><span><Check size={14}/> Sin errores estructurales no significa aprobación técnica.</span><span><AlertCircle size={14}/> Los datos con hallazgos requieren revisión.</span></div>
        <details className="jm-bulk"><summary>Corrección masiva de texto · {checked.length} matrices seleccionadas</summary><p>Selecciona las filas y prepara el reemplazo exacto. Los cambios se revisan antes de guardarlos; no se fusionan cargos ni fuentes ambiguas.</p><div className="jm-toolbar"><input aria-label="Buscar texto exacto" placeholder="Texto a buscar" value={find} onChange={e=>setFind(e.target.value)}/><input aria-label="Texto de reemplazo" placeholder="Reemplazar por" value={replacement} onChange={e=>setReplacement(e.target.value)}/><button disabled={!find||!checked.length||busy} onClick={bulkReplace}>Preparar reemplazo</button></div></details>
      </div>
      {selected&&(()=>{const {cargo,cell,key}=selected;const patch=patches[key];const sections=patch?.sections||initial(cell,data.columns[cell.kind]);const selectedBase=cell.variants.find(v=>v.id===patch?.base_id);const sourceOnly=!!data.roles.find(r=>r.cargo===cargo)?.source_only;const canEdit=!sourceOnly&&(!cell.ambiguous||!!selectedBase);return <div id="jm-editor" className="js-panel jm-panel jm-editor"><div className="jm-heading"><div><h2>{cargo} · {short[cell.kind]}</h2><p>{(selectedBase||cell.current)?.source||"No existe fuente vinculada."}</p></div><button onClick={()=>setActive(null)}>Cerrar</button></div>
        {sourceOnly&&<p className="jm-diagnosis">Fuente histórica: no constituye un cargo activo. No copiar su HDS por parecido del nombre.</p>}
        {cell.proposal&&!sourceOnly&&<div className="jm-diagnosis"><strong>Propuesta técnica · {cell.proposal.revision}</strong><ul>{cell.proposal.requirements.map(req=><li key={req}>{req}</li>)}</ul>{cell.proposal.activity_coverage&&<details><summary>{cell.proposal.sections.length} filas IRL · {cell.proposal.activity_coverage.length} PTS vinculados (catálogo)</summary><ul>{cell.proposal.activity_coverage.map(link=><li key={link.activity}><strong>{link.activity}</strong><ul>{link.tasks.map(task=><li key={task}>{task}</li>)}</ul></li>)}</ul></details>}<button disabled={busy||!canEdit} onClick={()=>{if(cell.proposal&&window.confirm("Cargar la propuesta como edición revisable; no sustituirá una matriz aprobada ni acreditará la obra. ¿Continuar?"))stage(cargo,cell,[...cell.proposal.sections],patch?.base_id??cell.current?.id??null);}}>Cargar propuesta editable</button></div>}
        {cell.issues.length>0&&<div className="jm-diagnosis"><strong>Qué falta en la matriz actual</strong><ul>{cell.issues.map((issue,i)=><li key={i}>{issue}</li>)}</ul></div>}
        {cell.ambiguous&&<label className="jm-field">Registro inicial (hay diferencias de contenido)<select value={patch?.base_id||""} disabled={busy} onChange={e=>{const v=cell.variants.find(v=>v.id===e.target.value);if(v)stage(cargo,cell,[...v.sections],v.id);else reset(key);}}><option value="">Selecciona un registro</option>{cell.variants.map(v=><option key={v.id} value={v.id}>{v.source} · {v.cargo}</option>)}</select></label>}
        {cell.ambiguous&&<details><summary>Comparar registros de origen sin perder datos</summary>{cell.variants.map(v=><details key={v.id}><summary>{v.source}</summary><pre className="jm-source">{v.sections.join("\n\n")}</pre></details>)}</details>}
        {canEdit&&<><div className="jm-sections">{sections.map((value,i)=>{const fields=cell.kind==="IRL"?riskFields(value):null;return <div key={i} className="jm-section"><div className="jm-heading"><strong>{cell.kind==="IRL"?"Tarea "+(i+1):data.columns[cell.kind][i]||"Apartado "+(i+1)}</strong>{cell.kind==="IRL"&&sections.length>1&&<button disabled={busy} onClick={()=>stage(cargo,cell,sections.filter((_,n)=>n!==i),patch?.base_id??cell.current?.id??null)}>Quitar tarea</button>}</div>
        {fields?<div className="jm-risk-grid">{fields.map((field,j)=><label key={j}>{riskLabels[j]}<textarea rows={3} disabled={busy} value={field} onChange={e=>{const next=[...fields];next[j]=e.target.value;sectionChange(cargo,cell,i,next.map((f,n)=>riskLabels[n]+": "+f).join("\n"));}}/></label>)}</div>:<textarea rows={cell.kind==="IRL"?6:4} aria-label={cell.kind==="IRL"?"Tarea "+(i+1):data.columns[cell.kind][i]||"Apartado "+(i+1)} value={value} disabled={busy} onChange={e=>sectionChange(cargo,cell,i,e.target.value)}/>}</div>;})}</div>
        {cell.kind==="IRL"&&<button disabled={busy} onClick={()=>stage(cargo,cell,[...sections,riskTemplate],patch?.base_id??cell.current?.id??null)}>Añadir tarea</button>}
        {cell.kind!=="IRL"&&sections.length<data.columns[cell.kind].length&&<button disabled={busy} onClick={()=>stage(cargo,cell,[...sections,...data.columns[cell.kind].slice(sections.length).map(()=> "")],patch?.base_id??cell.current?.id??null)}>Añadir apartados faltantes</button>}
        </>}
        {patch&&<button disabled={busy} onClick={()=>reset(key)}>Descartar cambios de esta matriz</button>}
      </div>;})()}
      {review&&<div id="jm-review" className="js-panel jm-panel"><h2>Revisión de cambios</h2>{!dirty?<p>No hay cambios preparados.</p>:<><p>Compara los textos antes de crear revisiones. Las fuentes originales y las matrices vigentes se conservan.</p>{patchList.map(p=>{const key=id(p.cargo,p.kind);const cell=byId.get(key)?.cell;const old=cell?.current?.sections||cell?.variants.find(v=>v.id===p.base_id)?.sections||[];return <details key={key} className="jm-diff"><summary>{p.cargo} · {short[p.kind]} ({p.sections.length} apartados)</summary><button disabled={busy} onClick={()=>reset(key)}>Descartar</button><div className="jm-compare"><div><strong>Antes</strong><pre>{old.join("\n\n")||"Sin datos"}</pre></div><div><strong>Después</strong><pre>{p.sections.join("\n\n")}</pre></div></div></details>;})}<button disabled={busy} onClick={()=>download("javiera-cambios.json",{schema:data.schema,changes:patchList})}>Exportar solo cambios</button></>}</div>}
      <div className="jm-savebar"><span>{dirty?patchList.length+" matrices con cambios preparados":"Sin cambios pendientes"}</span><button disabled={!dirty||busy} onClick={()=>setReview(!review)}>Revisar cambios</button><button className="primary" disabled={!dirty||busy||!review} onClick={()=>void save()}><Save size={16}/> Guardar borradores</button></div>
    </>}
  </div>;
}

