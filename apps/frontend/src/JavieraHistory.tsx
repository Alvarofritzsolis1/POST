import {useEffect,useMemo,useRef,useState} from "react";
import {Archive,ArrowDownWideNarrow,ChevronLeft,ChevronRight,Download,Eye,FileText,Files,Search,X} from "lucide-react";
import {request,requestResponse} from "./api";
import JavieraPdfViewer,{JavieraLoading} from "./JavieraPdfViewer";
import {pdfName} from "./javiera-pdf-name";

type Identity={person_name?:string;person_rut?:string;company_name?:string;company_rut?:string;site_name?:string};
type Actor={issued_by?:string;issued_by_name?:string};
type Entry=Identity&Actor&{id:string;code:string;issued_at:string};
type Batch=Identity&Actor&{id:string;codes:string[];created_at:string;has_pdf:boolean};
type History={scope?:"mine"|"all";issues:Entry[];legacy_issues:Entry[];batches:Batch[];has_more?:boolean};
type Row=Identity&Actor&{key:string;path:string;codes:string[];date:string;kind:"document"|"batch"|"legacy"};
const labels:Record<string,string>={labor_contract:"Contrato individual de trabajo",transfer_addendum:"Anexo de traslado",extension_addendum:"Anexo de prórroga de contrato",sworn_declaration:"Declaración jurada",internal_rules_receipt:"Recepción de reglamento interno",ppe_delivery:"Entrega de equipos de protección personal (EPP)",irl:"Información de riesgos laborales (IRL)",pts:"Procedimiento de trabajo seguro (PTS)",pts_receipt:"Recepción del PTS",induction:"Inducción",contractor_induction:"Inducción de empresa contratista",company_regulation:"Reglamento interno de empresa"};
const label=(code:string)=>labels[code.toLowerCase()]||code.replace(/_/g," ").replace(/^./,v=>v.toUpperCase());
const key=(s:string)=>s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
const stamp=(v:string)=>{const d=new Date(v);return Number.isNaN(d.getTime())?"Fecha sin registro":d.toLocaleDateString("es-CL",{day:"2-digit",month:"short",year:"numeric"})};
const time=(v:string)=>{const d=new Date(v);return Number.isNaN(d.getTime())?"":d.toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit"})};
const title=(r:Row)=>r.kind==="batch"?"Paquete de documentos ("+r.codes.length+")":label(r.codes[0]||"documento");
function rows(data:History,scoped:boolean):Row[]{
  return [...data.issues.map(r=>({...r,key:"native:"+r.id,path:"v166/issues/"+encodeURIComponent(r.id),codes:[r.code],date:r.issued_at,kind:"document" as const})),
    ...data.batches.filter(b=>b.has_pdf).map(b=>({...b,key:"batch:"+b.id,path:"v166/batches/"+encodeURIComponent(b.id),date:b.created_at,kind:"batch" as const})),
    ...(!scoped?data.legacy_issues:[]).map(r=>({...r,key:"legacy:"+r.id,path:"issued/"+encodeURIComponent(r.id),codes:[r.code],date:r.issued_at,kind:"legacy" as const}))];
}
const PAGE_SIZE=15;
export default function JavieraHistory({dossier=""}:{dossier?:string}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [open,setOpen]=useState(false);
  const [records,setRecords]=useState<Row[]>([]);
  const [admin,setAdmin]=useState(false);
  const [section,setSection]=useState("documents");
  const [actor,setActor]=useState("");
  const [error,setError]=useState("");
  const [fileError,setFileError]=useState("");
  const [busy,setBusy]=useState(false);
  const [retry,setRetry]=useState(0);
  const [search,setSearch]=useState("");
  const [kind,setKind]=useState("all");
  const [type,setType]=useState("");
  const [sort,setSort]=useState("recent");
  const [page,setPage]=useState(1);
  const [opening,setOpening]=useState("");
  const [view,setView]=useState<{url:string;title:string;filename:string}|null>(null);
  const blob=useRef("");
  const fileRequest=useRef<AbortController|null>(null);
  function closeViewer(){if(blob.current)URL.revokeObjectURL(blob.current);blob.current="";setView(null)}
  function closeLibrary(){fileRequest.current?.abort();setOpening("");closeViewer();setOpen(false)}
  useEffect(()=>()=>{fileRequest.current?.abort();if(blob.current)URL.revokeObjectURL(blob.current)},[]);
  useEffect(()=>{
    const node=dialog.current;if(!open||!node)return;
    node.showModal();return()=>{if(node.open)node.close()};
  },[open]);
  useEffect(()=>{
    if(!open)return;
    const controller=new AbortController();
    setRecords([]);setAdmin(false);setBusy(true);setError("");
    void(async()=>{
      try{
        let current=1;const seen=new Map<string,Row>();
        do{
          const result=await request<History>("/javiera/v166/history?dossier_id="+encodeURIComponent(dossier)+"&page="+current,{signal:controller.signal});
          if(controller.signal.aborted)return;
          setAdmin(result.scope==="all");
          rows(result,!!dossier).forEach(r=>seen.set(r.key,r));
          setRecords([...seen.values()]);
          if(!result.has_more)break;
          current++;
        }while(!controller.signal.aborted);
      }catch{if(!controller.signal.aborted)setError("No se pudieron cargar todos los documentos. Puedes volver a intentarlo.")}
      finally{if(!controller.signal.aborted)setBusy(false)}
    })();
    return()=>controller.abort();
  },[open,dossier,retry]);
  const types=useMemo(()=>[...new Set(records.flatMap(r=>r.codes))].sort((a,b)=>label(a).localeCompare(label(b),"es")),[records]);
  const actors=useMemo(()=>{
    const grouped=new Map<string,{id:string;name:string;count:number;last:string}>();
    for(const row of records){
      if(row.kind==="batch"||!row.issued_by)continue;
      const entry=grouped.get(row.issued_by)||{id:row.issued_by,name:row.issued_by_name||"Usuario sin correo registrado",count:0,last:row.date};
      entry.count++;
      if(Date.parse(row.date)>Date.parse(entry.last))entry.last=row.date;
      grouped.set(entry.id,entry);
    }
    return [...grouped.values()].sort((a,b)=>Date.parse(b.last)-Date.parse(a.last));
  },[records]);
  const filtered=useMemo(()=>records.filter(r=>{
    if(kind==="batch"&&r.kind!=="batch"||kind==="document"&&r.kind==="batch")return false;
    if(type&&!r.codes.includes(type))return false;
    if(actor&&r.issued_by!==actor)return false;
    const text=key([title(r),...r.codes.map(label),...r.codes,r.person_name,r.person_rut,r.company_name,r.company_rut,r.site_name,r.issued_by_name,stamp(r.date),r.date].filter(Boolean).join(" "));
    return key(search).trim().split(/\s+/).every(word=>text.includes(word));
  }).sort((a,b)=>{const delta=(Date.parse(b.date)||0)-(Date.parse(a.date)||0);return sort==="old"?-delta:sort==="name"?title(a).localeCompare(title(b),"es")||delta:delta}),[records,kind,type,sort,search,actor]);
  const maxPage=Math.max(1,Math.ceil(filtered.length/PAGE_SIZE));
  const activePage=Math.min(page,maxPage);
  const visible=filtered.slice((activePage-1)*PAGE_SIZE,activePage*PAGE_SIZE);
  function reset(){setActor("");setSearch("");setType("");setKind("all");setSort("recent");setPage(1)}
  function launch(){reset();setSection("documents");setAdmin(false);setFileError("");setOpen(true)}
  async function openPdf(row:Row,download=false){
    if(opening)return;
    const controller=new AbortController();fileRequest.current=controller;
    setOpening(row.key);setFileError("");
    try{
      const response=await requestResponse("/javiera/"+row.path+"/pdf",{signal:controller.signal});
      if(!response.headers.get("content-type")?.includes("application/pdf"))throw new Error("El servidor no devolvió un archivo PDF.");
      const file=await response.blob();if(controller.signal.aborted)return;
      const filename=pdfName(title(row),row.person_name||row.company_name||stamp(row.date));
      const url=URL.createObjectURL(file);
      if(download){const a=document.createElement("a");a.href=url;a.download=filename;a.click();window.setTimeout(()=>URL.revokeObjectURL(url),30000)}
      else{if(blob.current)URL.revokeObjectURL(blob.current);blob.current=url;setView({url,title:title(row)+(row.person_name||row.company_name?" · "+(row.person_name||row.company_name):""),filename})}
    }catch(e){if(!controller.signal.aborted)setFileError(e instanceof Error?e.message:"No se pudo abrir el PDF.")}
    finally{if(!controller.signal.aborted){setOpening("");fileRequest.current=null}}
  }
  return <>
    <button className="jx-library-trigger" type="button" onClick={launch}><Archive size={17}/> Historial de emisiones</button>
    {open&&<dialog ref={dialog} className="jx-library" aria-label="Biblioteca de documentos emitidos" onCancel={e=>{if(e.target!==e.currentTarget)return;e.preventDefault();closeLibrary()}}>
      <header className="jx-library-head"><span className="jx-library-mark"><Archive size={24}/></span><div><h2>{admin?"Documentos emitidos":"Mis documentos"}</h2><p>{admin?"Historial de toda la organización.":"Solo los documentos emitidos por tu cuenta."}</p></div><button type="button" aria-label="Cerrar biblioteca" onClick={closeLibrary}><X size={21}/></button></header>
      {admin&&<nav className="jx-history-nav" aria-label="Historial de administración"><button aria-pressed={section==="documents"} onClick={()=>setSection("documents")}>Documentos</button><button aria-pressed={section==="activity"} onClick={()=>setSection("activity")}>Actividad por usuario</button></nav>}
      {admin&&section==="activity"?<div className="jx-library-body">
        <div className="jx-activity-summary"><span><strong>{actors.length}</strong> usuarios emisores</span><span><strong>{actors.reduce((sum,a)=>sum+a.count,0)}</strong> documentos emitidos</span>{busy&&<span role="status">Cargando historial…</span>}</div>
        {error&&<div className="js-error" role="alert">{error}<button onClick={()=>setRetry(n=>n+1)}>Reintentar</button></div>}
        {actors.length?<table className="jx-library-table"><thead><tr><th>Usuario</th><th>Documentos</th><th>Última emisión</th><th>Acciones</th></tr></thead><tbody>{actors.map(a=><tr key={a.id}><td data-label="Usuario"><strong>{a.name}</strong></td><td data-label="Documentos"><span className="jx-state jx-state-issued">{a.count}</span></td><td data-label="Última emisión">{stamp(a.last)}<small>{time(a.last)}</small></td><td><button onClick={()=>{reset();setActor(a.id);setSection("documents")}}>Ver documentos</button></td></tr>)}</tbody></table>:<div className="jx-library-empty">{busy?"Cargando actividad…":"Todavía no hay emisiones registradas."}</div>}
      </div>:<>
      <div className="jx-library-controls">
        <label className="jx-library-search"><Search size={18}/><input aria-label="Buscar documentos" placeholder="Buscar por documento, persona, RUT, empresa u obra" value={search} onChange={e=>{setSearch(e.target.value);setPage(1)}}/>{search&&<button aria-label="Limpiar búsqueda" onClick={()=>{setSearch("");setPage(1)}}><X size={16}/></button>}</label>
        <div className="jx-library-filters">
          <div className="jx-library-tabs" aria-label="Clase de archivo">{[["all","Todos"],["document","Documentos"],["batch","Paquetes"]].map(([value,name])=><button key={value} aria-pressed={kind===value} onClick={()=>{setKind(value);setPage(1)}}>{name}</button>)}</div>
          <label><span>Tipo</span><select aria-label="Tipo de documento" value={type} onChange={e=>{setType(e.target.value);setPage(1)}}><option value="">Todos los tipos</option>{types.map(c=><option key={c} value={c}>{label(c)}</option>)}</select></label>
          <label><ArrowDownWideNarrow size={16}/><select aria-label="Orden de documentos" value={sort} onChange={e=>{setSort(e.target.value);setPage(1)}}><option value="recent">Más recientes</option><option value="old">Más antiguos</option><option value="name">Nombre A–Z</option></select></label>
          {admin&&<label><span>Emisor</span><select aria-label="Filtrar por emisor" value={actor} onChange={e=>{setActor(e.target.value);setPage(1)}}><option value="">Todos los usuarios</option>{actors.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
          {(search||type||actor||kind!=="all")&&<button onClick={reset}>Quitar filtros</button>}
        </div>
        <div className="jx-library-count" role="status">{filtered.length} {filtered.length===1?"archivo":"archivos"}{busy?" · Buscando en todo el historial…":""}</div>
        {error&&<div className="js-error" role="alert">{error}<button onClick={()=>setRetry(n=>n+1)}>Reintentar</button></div>}
        {fileError&&<div className="js-error" role="alert">{fileError}</div>}
      </div>
      <div className="jx-library-body" aria-busy={busy&&!records.length}>
        {busy&&!records.length?<JavieraLoading title="Cargando documentos" detail="Consultando el historial de emisiones."/>:!visible.length?<div className="jx-library-empty"><Files size={34}/><strong>{records.length?"No encontramos archivos":"No hay documentos emitidos"}</strong><p>{records.length?"Prueba otro nombre o elimina los filtros.":error?"Reintenta la carga.":"Los archivos guardados aparecerán aquí."}</p>{records.length>0&&<button onClick={reset}>Quitar filtros</button>}</div>:<table className="jx-library-table"><thead><tr><th scope="col">Documento</th><th scope="col">Titular y empresa</th><th scope="col">Obra</th><th scope="col">Fecha de emisión</th>{admin&&<th scope="col">Emitido por</th>}<th scope="col">Acciones</th></tr></thead><tbody>{visible.map(r=><tr key={r.key}><td data-label="Documento"><div className="jx-library-document"><span className={"jx-library-file "+(r.kind==="batch"?"batch":"")}>{r.kind==="batch"?<Files size={21}/>:<FileText size={21}/>}<small>PDF</small></span><div><strong>{title(r)}</strong><small>{r.kind==="batch"?r.codes.map(label).join(" · "):r.kind==="legacy"?"Emisión histórica":"Documento emitido"}</small></div></div></td><td data-label="Titular y empresa"><strong>{r.person_name||r.company_name||"Sin identificación guardada"}</strong>{r.person_name&&r.company_name&&<small>{r.company_name}</small>}{(r.person_rut||r.company_rut)&&<small>{r.person_rut||r.company_rut}</small>}</td><td data-label="Obra">{r.site_name||"Sin registro"}</td><td data-label="Fecha de emisión"><strong>{stamp(r.date)}</strong><small>{time(r.date)}</small></td>{admin&&<td data-label="Emitido por">{r.issued_by_name||"Sin correo registrado"}</td>}<td><div className="jx-library-row-actions"><button className="primary" disabled={!!opening} onClick={()=>void openPdf(r)}><Eye size={16}/>{opening===r.key?"Cargando…":"Ver PDF"}</button><button title="Descargar PDF" aria-label={"Descargar "+title(r)} disabled={!!opening} onClick={()=>void openPdf(r,true)}><Download size={17}/></button></div></td></tr>)}</tbody></table>}
      </div>
      <footer className="jx-library-footer"><span>{filtered.length?((activePage-1)*PAGE_SIZE+1)+"–"+Math.min(activePage*PAGE_SIZE,filtered.length)+" de "+filtered.length:"0 archivos"}</span><div><button aria-label="Página anterior del historial" disabled={activePage===1} onClick={()=>setPage(activePage-1)}><ChevronLeft size={18}/></button><span>Página {activePage} de {maxPage}</span><button aria-label="Página siguiente del historial" disabled={activePage>=maxPage} onClick={()=>setPage(activePage+1)}><ChevronRight size={18}/></button></div></footer>
      </>}
      {view&&<JavieraPdfViewer url={view.url} title={view.title} filename={view.filename} issued onClose={closeViewer}/>}
    </dialog>}
  </>
}

