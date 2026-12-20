import {useEffect, useState} from "react";
import {ArrowLeft, Check, FileText, Plus, Save, Eye, ClipboardPaste, AlertCircle, Settings2} from "lucide-react";
import {request} from "./api";
import "./javiera-studio.css";

type Field = {key:string;label:string;type:string};
type Catalog = {code:string;area:string;title:string;fields:Field[]};
type Block = {kind:"text"|"table";title:string;text:string;rows:string[][]};
type Content = {title:string;header:string;footer:string;values:Record<string,string>;blocks:Block[]};
type Draft = {id:string;code:string;revision:number;content:Content;provenance:{historical_template_revision:number|null;reference:null|{imported_sections:number;status:string;role:string}};status:{missing_fields:string[];errors:string[];missing_blocks:number[]}};
type Dossier = {id:string;company_name:string;person_name:string|null;site_name:string;shared?:{role?:string}};
const root="/javiera/studio";
const json=(method:string,data:unknown):RequestInit=>({method,body:JSON.stringify(data)});
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
const textBlock=():Block=>({kind:"text",title:"Nuevo apartado",text:"",rows:[]});
const tableBlock=():Block=>({kind:"table",title:"Nueva tabla",text:"",rows:[["Actividad","Riesgo","Control"],["","",""]]});
const blank=(v:string|undefined)=>!v?.trim();
export function pasteTable(text:string):string[][]{
  const lines=text.replace(/\r\n/g,"\n").replace(/\n$/,"").split("\n");
  const parsed=lines.map(line=>line.split("\t"));
  const width=Math.max(...parsed.map(r=>r.length));
  if(width>12||parsed.length>200||parsed.some(row=>row.some(cell=>cell.length>5000)))throw new Error("Máximo 200 filas, 12 columnas y 5.000 caracteres por celda.");
  return parsed.map(row=>Array.from({length:width},(_,i)=>row[i]||""));
}

export default function JavieraStudio({onBack}:{onBack:()=>void}){
  const [catalog,setCatalog]=useState<Catalog[]>([]);
  const [dossiers,setDossiers]=useState<Dossier[]>([]);
  const [dossier,setDossier]=useState("");
  const [selected,setSelected]=useState<string[]>([]);
  const [drafts,setDrafts]=useState<Draft[]>([]);
  const [current,setCurrent]=useState<Draft|null>(null);
  const [content,setContent]=useState<Content|null>(null);
  const [step,setStep]=useState<"select"|"dossier"|"edit">("select");
  const [mode,setMode]=useState<"data"|"design">("data");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [activity,setActivity]=useState("");
  const [reference,setReference]=useState(true);
  const [search,setSearch]=useState("");
  const [paste,setPaste]=useState<{index:number;value:string}|null>(null);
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
  const config=catalog.find(c=>c.code===current?.code);
  const fields=config?.fields||[];
  const missing=fields.filter(f=>blank(content?.values[f.key]));
  const missingBlocks=content?.blocks.filter(b=>b.kind==="text"?blank(b.text):!b.rows.slice(1).some(r=>r.some(c=>!blank(c))))||[];
  const choose=(d:Draft)=>{setCurrent(d);setContent(d.content);setMode("data");setMessage("");setError("");setPaste(null)};
  const change=(f:(old:Content)=>Content)=>setContent(old=>old?f(old):old);
  const editBlock=(i:number,patch:Partial<Block>)=>change(old=>({...old,blocks:old.blocks.map((b,j)=>i===j?{...b,...patch}:b)}));
  const move=(i:number,dir:number)=>change(old=>{const blocks=[...old.blocks];const j=i+dir;if(j<0||j>=blocks.length)return old;[blocks[i],blocks[j]]=[blocks[j],blocks[i]];return {...old,blocks}});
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
  const save=async():Promise<Draft|null>=>{
    if(!current||!content||busy)return null;
    setBusy(true);setError("");setMessage("");
    try{
      const d=await request<Draft>(root+"/drafts/"+encodeURIComponent(current.id),json("PUT",{expected_revision:current.revision,content}));
      setDrafts(old=>old.map(x=>x.id===d.id?d:x));setCurrent(d);setContent(d.content);setMessage("Borrador guardado.");return d;
    }catch(e){setError(errorText(e));return null}finally{setBusy(false)}
  };
  const preview=async()=>{
    if(!current||busy)return;
    // User initiated, open synchronously so popup blockers do not lose the result.
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite abrir una pestaña para ver el PDF.");return}
    tab.opener=null;
    const d=dirty?await save():current;
    if(d)tab.location.href="/api/v1"+root+"/drafts/"+encodeURIComponent(d.id)+"/pdf";
    else tab.close();
  };
  return <div className="js-studio">
    <header className="js-top"><button type="button" onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver a JAVIERA</button><div><strong>Centro de edición</strong><small>JAVIERA · motor documental nativo</small></div><span className="js-neutral">Piloto de migración</span></header>
    <div className="js-page">
      <div className="js-head"><div><h1>Prepara tus documentos</h1><p>Selecciona lo que necesitas, completa los datos pendientes y edita el contenido.</p></div><div className="js-steps">{["select","dossier","edit"].map((s,i)=><span className={step===s?"active":""} key={s}>{i+1}. {["Documentos","Expediente","Edición"][i]}</span>)}</div></div>
      {error&&<div className="js-error" role="alert"><AlertCircle size={17}/>{error}</div>}{message&&<div className="js-success" role="status"><Check size={17}/>{message}</div>}
      {step==="select"&&<section className="js-panel"><h2>¿Qué documentos necesitas?</h2><p>Marca uno o varios. Solo se mostrarán sus datos correspondientes.</p><div className="js-doc-grid">{catalog.map(d=><label className={selected.includes(d.code)?"checked":""} key={d.code}><input type="checkbox" checked={selected.includes(d.code)} onChange={e=>setSelected(old=>e.target.checked?[...old,d.code]:old.filter(x=>x!==d.code))}/><FileText size={20}/><div><strong>{d.title}</strong><small>{d.area}</small></div></label>)}</div>
      <div className="js-actions"><span>{selected.length} seleccionados</span><button className="primary" disabled={!selected.length} onClick={()=>{if(selected.includes("sworn_declaration")&&selected.length>1){setError("Prepara la declaración de empresa en un expediente separado.");return}setError("");setStep("dossier")}}>Continuar</button></div></section>}
      {step==="dossier"&&<section className="js-panel"><h2>¿Para quién?</h2><p>Recupera un expediente documental existente. Sus datos se copian al nuevo borrador sin modificar el original.</p><label className="js-form-label">Buscar por empresa, persona u obra<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar expediente…"/></label><div className="js-dossier-list">{dossiers.filter(d=>(selected.includes("sworn_declaration")?!d.person_name:!!d.person_name)&&[d.company_name,d.person_name,d.site_name].join(" ").toLocaleLowerCase().includes(search.toLocaleLowerCase())).map(d=><label key={d.id} className={dossier===d.id?"checked":""}><input type="radio" name="studio-dossier" checked={dossier===d.id} onChange={()=>setDossier(d.id)}/><div><strong>{d.person_name||d.company_name}</strong><small>{d.company_name} · {d.site_name} {d.shared?.role&&" · "+d.shared.role}</small></div></label>)}</div>
      {!dossiers.length&&<p className="js-note">No hay expedientes disponibles. Por ahora créalos en el flujo documental existente y vuelve al centro.</p>}
      <div className="js-actions"><button onClick={()=>setStep("select")}>Atrás</button><button className="primary" disabled={!dossier||busy} onClick={()=>void loadDrafts(dossier)}>Abrir centro de edición</button></div></section>}
      {step==="edit"&&<div className="js-editor">
        <aside className="js-panel js-docs"><h2>Documentos</h2><small>Expediente seleccionado</small><div className="js-side-list">{drafts.map(d=><button key={d.id} className={current?.id===d.id?"active":""} onClick={()=>{if(leave())choose(d)}}><FileText size={16}/><span>{d.content.title}<small>{d.content.values["extra.activity"]||"Borrador"} · rev. {d.revision}</small></span>{d.status.missing_fields.length>0&&<span className="js-red">{d.status.missing_fields.length}</span>}</button>)}</div>
          <h3>Crear documento</h3>{selected.map(code=><div className="js-create" key={code}>{code==="pts"&&<label className="js-form-label">Actividad del PTS<input value={activity} onChange={e=>setActivity(e.target.value)} placeholder="Ej. Montaje de moldajes"/></label>}{["irl","pts"].includes(code)&&<label className="js-checkbox"><input type="checkbox" checked={reference} onChange={e=>setReference(e.target.checked)}/> Recuperar referencia del cargo</label>}<button disabled={busy||(code==="pts"&&!activity.trim())} onClick={()=>void create(code)}><Plus size={15}/> {catalog.find(x=>x.code===code)?.title||code}</button></div>)}
          <button className="js-back" onClick={()=>{if(leave()){setStep("select");setDossier("");setCurrent(null);setContent(null)}}}>Cambiar selección</button>
        </aside>
        <main className="js-panel js-work">
          {!current||!content?<div className="js-empty"><FileText size={44}/><h2>Selecciona o crea un borrador</h2><p>Cada PTS puede ser un documento distinto para el mismo cargo y expediente.</p></div>:<>
            <div className="js-work-head"><div><h2>{config?.title}</h2><small>{dirty?"Cambios sin guardar":"Revisión "+current.revision+" · borrador"}</small></div><div className="js-work-actions"><button disabled={busy} onClick={()=>void preview()}><Eye size={16}/> PDF</button><button className="primary" disabled={busy||!dirty} onClick={()=>void save()}><Save size={16}/> Guardar</button></div></div>
            <div className="js-tabs"><button className={mode==="data"?"active":""} onClick={()=>setMode("data")}>Datos {missing.length>0&&<span>{missing.length}</span>}</button><button className={mode==="design"?"active":""} onClick={()=>setMode("design")}><Settings2 size={16}/> Editar documento</button></div>
            {mode==="data"?<><h3>Completa los campos de este documento</h3><p className="js-muted">Los datos recuperados se pueden corregir en el borrador. No cambian la ficha operativa ni las emisiones anteriores.</p><div className="js-fields">{fields.map(f=>{const v=content.values[f.key]||"";const bad=blank(v);const errors=!dirty?current.status.errors.filter(e=>e.startsWith(f.key+":")):[];const changeValue=(value:string)=>change(old=>({...old,values:{...old.values,[f.key]:value}}));return <label key={f.key} className={"js-form-label "+(bad||errors.length?"invalid":"")}>{f.label}{bad&&<small>Falta completar</small>}{f.type==="textarea"?<textarea value={v} onChange={e=>changeValue(e.target.value)}/>:f.type==="select"?<select value={v} onChange={e=>changeValue(e.target.value)}><option value="">Seleccionar</option><option value="dependiente">Dependiente</option><option value="independiente">Independiente</option>{v&&!["dependiente","independiente"].includes(v)&&<option value={v}>{v}</option>}</select>:<input type={["date","month"].includes(f.type)&&(!v||/^\d{4}-\d{2}(-\d{2})?$/.test(v))?f.type:"text"} value={v} onChange={e=>changeValue(e.target.value)}/>} {errors.map(e=><small key={e}>{e.split(":").slice(1).join(":")}</small>)}</label>})}</div><div className="js-actions"><button className="primary" onClick={()=>setMode("design")}>Editar contenido →</button></div></>:<>
            <div className="js-fields"><label className="js-form-label">Título<input value={content.title} onChange={e=>change(old=>({...old,title:e.target.value}))}/></label><label className="js-form-label">Encabezado<input value={content.header} onChange={e=>change(old=>({...old,header:e.target.value}))}/></label></div>
            {content.blocks.map((b,i)=><section className="js-block" key={i}><div className="js-block-header"><input aria-label={"Título apartado "+(i+1)} value={b.title} onChange={e=>editBlock(i,{title:e.target.value})}/><button aria-label="Subir apartado" disabled={i===0} onClick={()=>move(i,-1)}>↑</button><button aria-label="Bajar apartado" disabled={i===content.blocks.length-1} onClick={()=>move(i,1)}>↓</button><button className="danger" onClick={()=>{if(window.confirm("¿Quitar este apartado del borrador?"))change(old=>({...old,blocks:old.blocks.filter((_,j)=>i!==j)}))}}>Quitar</button></div>
              {b.kind==="text"?<textarea aria-label={b.title||"Contenido"} rows={Math.min(18,Math.max(4,Math.ceil(b.text.length/105)))} value={b.text} placeholder="Pega o escribe el contenido…" onChange={e=>editBlock(i,{text:e.target.value})}/>:<><div className="js-table-wrap"><table><tbody>{b.rows.map((row,r)=><tr key={r}>{row.map((cell,c)=><td key={c}><textarea aria-label={"Fila "+(r+1)+", columna "+(c+1)} rows={2} value={cell} onChange={e=>editBlock(i,{rows:b.rows.map((rr,ri)=>ri===r?rr.map((cc,ci)=>ci===c?e.target.value:cc):rr)})}/></td>)}</tr>)}</tbody></table></div><div className="js-inline"><button onClick={()=>setPaste({index:i,value:""})}><ClipboardPaste size={16}/> Pegar tabla completa</button><button disabled={b.rows.length>=200} onClick={()=>editBlock(i,{rows:[...b.rows,Array(b.rows[0]?.length||1).fill("")]})}>+ Fila</button><button disabled={!b.rows.length||b.rows[0].length>=12} onClick={()=>editBlock(i,{rows:b.rows.map(r=>[...r,""])})}>+ Columna</button><button disabled={b.rows.length<=1} onClick={()=>editBlock(i,{rows:b.rows.slice(0,-1)})}>− Última fila</button></div></>}
            </section>)}
            {paste&&<div className="js-paste"><strong>Pegar filas y columnas</strong><p>Copia una tabla como texto tabulado. Al aplicar, se reemplaza únicamente esta tabla del borrador.</p><textarea autoFocus rows={6} value={paste.value} onChange={e=>setPaste({...paste,value:e.target.value})}/><div className="js-actions"><button onClick={()=>setPaste(null)}>Cancelar</button><button className="primary" onClick={()=>{try{const rows=pasteTable(paste.value);if(window.confirm("¿Reemplazar las filas de esta tabla?")){editBlock(paste.index,{rows});setPaste(null)}}catch(e){setError(errorText(e))}}}>Aplicar tabla</button></div></div>}
            <div className="js-inline"><button onClick={()=>change(old=>({...old,blocks:[...old.blocks,textBlock()]}))}><Plus size={16}/> Apartado</button><button onClick={()=>change(old=>({...old,blocks:[...old.blocks,tableBlock()]}))}><Plus size={16}/> Tabla</button></div><label className="js-form-label">Pie del documento<input value={content.footer} onChange={e=>change(old=>({...old,footer:e.target.value}))}/></label></>}
          </>}
        </main>
        <aside className="js-panel js-control"><h2>Control de datos</h2>{content&&current?<><div className={missing.length?"js-count red":"js-count green"}>{missing.length?missing.length+" datos pendientes":"Datos de formato completos"}</div>{missing.map(f=><button key={f.key} className="js-pending" onClick={()=>setMode("data")}><AlertCircle size={15}/>{f.label}</button>)}{!dirty&&current.status.errors.map(e=><div className="js-error" key={e}>{e}</div>)}{missingBlocks.length>0&&<button className="js-pending" onClick={()=>setMode("design")}><AlertCircle size={15}/>{missingBlocks.length} apartados sin contenido</button>}
          <div className="js-note">Revisión técnica pendiente. Estos requisitos son los del formato migrado y no certifican cumplimiento legal.</div>{current.provenance.reference&&<div className="js-note">Se recuperaron {current.provenance.reference.imported_sections} apartados de referencia de {current.provenance.reference.role}. Comprueba que correspondan al cargo y actividad actuales.</div>}{current.provenance.historical_template_revision&&<div className="js-note">Texto histórico recuperado · revisión {current.provenance.historical_template_revision}.</div>}</>:<p>Los faltantes aparecerán al seleccionar un documento.</p>}</aside>
      </div>}
    </div>
  </div>
}
