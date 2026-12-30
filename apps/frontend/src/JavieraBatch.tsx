import {useEffect,useMemo,useRef,useState} from "react";
import {ArrowRight,Check,FileText,Plus,Search,Users} from "lucide-react";
import {request} from "./api";
import {rutValid,todayChile} from "./javiera-induction-state";
import type {CompanyContext} from "./JavieraCompanyPicker";
import type {Catalog} from "./javiera-studio-types";
import {normalized,pendingGroups} from "./javiera-batch";
import type {BatchDraft,BatchDossier,BatchItem,Pending} from "./javiera-batch";

type Person={id:string;name:string;rut:string;role?:string;details?:{role?:string};origin:"operational"|"documentary";source_worker_id?:string};
type Worker={key:string;name:string;rut:string;role:string;person?:Person};
type Task={key:string;worker?:Worker;code:string;role:string;activity?:string;label:string};
type Result={key:string;label:string;url:string;filename:string};
type Pts={folio:string;label:string;role:string;activity?:string;date?:string};
const base="/javiera/v166",root="/javiera/studio";
const post=<T,>(url:string,data:unknown)=>request<T>(url,{method:"POST",body:JSON.stringify(data)});
const put=<T,>(url:string,data:unknown)=>request<T>(url,{method:"PUT",body:JSON.stringify(data)});
const msg=(e:unknown)=>e instanceof Error?e.message:String(e);
const personKey=(p:Person)=>p.origin+":"+p.id;
const rutKey=(s:string)=>s.replace(/[^0-9k]/gi,"").toUpperCase();
const companyCodes=["pts","sworn_declaration"];
const MAX_WORKERS=30;
const short:Record<string,string>={irl:"IRL",ppe_delivery:"Entrega de EPP",pts_receipt:"Recepción de PTS",internal_rules_receipt:"Recepción de reglamento",labor_contract:"Contrato de trabajo",transfer_addendum:"Anexo de traslado",extension_addendum:"Anexo de prórroga",pts:"PTS",sworn_declaration:"Declaración jurada"};
async function draftsFor(id:string){
  const all=new Map<string,BatchDraft>();
  for(let offset=0;;offset+=100){
    const page=await request<BatchDraft[]>(root+"/dossiers/"+encodeURIComponent(id)+"/drafts?offset="+offset+"&limit=100");
    for(const draft of page){if(all.has(draft.id))throw new Error("La lista de borradores cambió. Reintenta.");all.set(draft.id,draft);}
    if(page.length<100)return [...all.values()];
  }
}
export default function JavieraBatch({company,catalog,active,onEdit,onInduction,onRegulation,onLocked}:{company:CompanyContext;catalog:Catalog[];active:boolean;onEdit:(item:BatchItem,items:BatchItem[])=>void;onInduction:()=>void;onRegulation:()=>void;onLocked:(locked:boolean)=>void}){
  const [people,setPeople]=useState<Person[]>([]);
  const [loading,setLoading]=useState(true);
  const [retry,setRetry]=useState(0);
  const [query,setQuery]=useState("");
  const [paste,setPaste]=useState<string|null>(null);
  const [workers,setWorkers]=useState<Worker[]>([]);
  const [codes,setCodes]=useState<string[]>([]);
  const [companyDocs,setCompanyDocs]=useState<string[]>([]);
  const [companyRole,setCompanyRole]=useState("");
  const [activity,setActivity]=useState("");
  const [items,setItems]=useState<BatchItem[]>([]);
  const [tasks,setTasks]=useState<Task[]>([]);
  const [failed,setFailed]=useState<Record<string,string>>({});
  const [phase,setPhase]=useState<"select"|"review">("select");
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [edits,setEdits]=useState<Record<string,string>>({});
  const [results,setResults]=useState<Result[]>([]);
  const [expanded,setExpanded]=useState<string|null>(null);
  const [pts,setPts]=useState<Record<string,Pts[]>>({});
  const serial=useRef(0);
  const roles=catalog.find(c=>c.code==="irl")?.roles||[];
  const ptsRoles=catalog.find(c=>c.code==="pts")?.roles||roles;
  const canonical=(role:string)=>roles.find(r=>normalized(r)===normalized(role))||"";
  useEffect(()=>{
    let live=true;setLoading(true);setError("");
    const q=new URLSearchParams({site_id:company.siteId,company_id:company.companyId,active_only:String(company.mode==="active")});
    type Sources={people:Person[];operational_people:Person[]};
    const source=request<Sources>(base+"/sources?"+q);
    // A worker created for documents is not automatically operational. Keep
    // those local fichas selectable next time, never include inactive linked staff.
    const local=company.mode==="active"?request<Sources>(base+"/sources?"+new URLSearchParams({site_id:company.siteId,company_id:company.companyId,active_only:"false"})):source;
    Promise.all([source,local]).then(([data,documentary])=>{
      if(!live)return;
      const op=data.operational_people;
      const identities=new Set(op.map(p=>rutKey(p.rut)).filter(Boolean));
      const ids=new Set(op.map(p=>p.id));
      setPeople([...op,...documentary.people.filter(p=>(company.mode!=="active"||!p.source_worker_id)&&!ids.has(p.source_worker_id||"")&&!identities.has(rutKey(p.rut)))]);
    }).catch(e=>{if(live)setError(msg(e))}).finally(()=>{if(live)setLoading(false)});
    return()=>{live=false};
  },[company.companyId,company.siteId,company.mode,retry]);
  const refresh=async(current:BatchItem[])=>{
    const ids=[...new Set(current.map(x=>x.dossier.id))];
    const fresh=new Map<string,BatchDraft>();
    for(const id of ids)for(const draft of await draftsFor(id))fresh.set(draft.id,draft);
    return current.filter(x=>fresh.has(x.draft.id)).map(x=>({...x,draft:fresh.get(x.draft.id)!}));
  };
  const readPts=async(current:BatchItem[])=>{
    const next:Record<string,Pts[]>={};
    for(const id of new Set(current.filter(x=>x.draft.code==="pts_receipt").map(x=>x.dossier.id))){
      next[id]=await request<Pts[]>(root+"/dossiers/"+encodeURIComponent(id)+"/issued-pts?details=true");
    }
    setPts(next);return next;
  };
  // Returning from the full editor preserves the selection and reloads server revisions.
  const wasInactive=useRef(false);
  useEffect(()=>{
    if(!active){wasInactive.current=true;return;}
    if(!wasInactive.current||phase!=="review")return;
    wasInactive.current=false;let live=true;setBusy("Actualizando borradores…");
    refresh(items).then(async next=>{if(live){const removed=items.filter(x=>!next.some(n=>n.key===x.key));setItems(next);if(removed.length)setFailed(old=>({...old,...Object.fromEntries(removed.map(x=>[x.key,"Borrador eliminado; vuelve a prepararlo."]))}));await readPts(next);}}).catch(e=>{if(live)setError(msg(e))}).finally(()=>{if(live)setBusy("")});
    return()=>{live=false};
  },[active]);
  const visible=people.filter(p=>normalized(p.name+" "+p.rut).includes(normalized(query)));
  const toggle=(p:Person)=>{
    const key=personKey(p);
    setWorkers(old=>old.some(w=>w.key===key)?old.filter(w=>w.key!==key):old.length<MAX_WORKERS?[...old,{key,name:p.name,rut:p.rut,role:canonical(p.role||p.details?.role||""),person:p}]:old);
  };
  const add=()=>setWorkers(old=>old.length<MAX_WORKERS?[...old,{key:"new:"+ ++serial.current,name:"",rut:"",role:""}]:old);
  function importWorkers(){
    if(paste===null)return;
    const lines=paste.trim().split(/\r?\n/).filter(Boolean);
    const added:Worker[]=[],invalid:number[]=[];
    const seen=new Set(workers.map(w=>rutKey(w.rut)).filter(Boolean));
    for(const [i,line] of lines.entries()){
      const cols=line.split("\t").map(v=>v.trim());
      if(i===0&&normalized(cols[0]).startsWith("nombre")&&normalized(cols[1]||"")==="rut")continue;
      const [name,rut,rawRole]=cols;const role=canonical(rawRole||"");
      if(cols.length!==3||!name||!rutValid(rut)||!role||seen.has(rutKey(rut))){invalid.push(i+1);continue;}
      const known=people.find(p=>rutKey(p.rut)===rutKey(rut));
      if(known&&normalized(name)!==normalized(known.name)){invalid.push(i+1);continue;}
      seen.add(rutKey(rut));
      added.push({key:known?personKey(known):"new:"+ ++serial.current,name:known?.name||name,rut:known?.rut||rut,role,person:known});
    }
    if(invalid.length||added.length+workers.length>MAX_WORKERS){setError(invalid.length?"Revisa las filas "+invalid.join(", ")+". Se requieren nombre, RUT válido y cargo del catálogo, sin repetidos.":"Máximo "+MAX_WORKERS+" trabajadores por lote.");return;}
    setWorkers(old=>[...old,...added]);setPaste(null);setError("");
  }
  const change=(key:string,patch:Partial<Worker>)=>setWorkers(old=>old.map(w=>w.key===key?{...w,...patch}:w));
  const roleRequired=codes.some(c=>["irl","pts_receipt","ppe_delivery","labor_contract","transfer_addendum"].includes(c));
  const workerProblems=workers.filter(w=>w.name.trim().length<2||!rutValid(w.rut)||((roleRequired||!w.person)&&!w.role));
  const duplicate=workers.some((w,i)=>!!rutKey(w.rut)&&workers.some((other,j)=>i!==j&&rutKey(other.rut)===rutKey(w.rut)));
  const count=codes.length*workers.length+companyDocs.length;
  const ready=count>0&&(!codes.length||workers.length>0&&!workerProblems.length&&!duplicate)&&(!companyDocs.includes("pts")||!!companyRole&&!!activity.trim());
  const pending=useMemo(()=>pendingGroups(items,catalog),[items,catalog]);
  const sections=[...new Set(pending.map(p=>p.scope))];
  const currentSection=expanded&&sections.includes(expanded)?expanded:sections[0];
  const dirty=Object.keys(edits).length>0;
  const readyDocs=items.filter(x=>x.draft.status.can_issue&&!x.draft.status.is_issued);
  const issuedCount=items.filter(x=>x.draft.status.is_issued).length;
  const blocked=items.filter(x=>!x.draft.status.can_issue&&!x.draft.status.is_issued);
  useEffect(()=>{onLocked(!!busy||dirty||paste!==null);return()=>onLocked(false)},[busy,dirty,paste,onLocked]);
  useEffect(()=>{
    if(!dirty&&!busy)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn);
  },[dirty,busy]);
  async function openDossier(task:Task){
    let person:Person|undefined;
    if(task.worker){
      const w=task.worker;
      person=await post<Person>(base+"/people",{company_id:company.companyId,active_only:w.person?.origin==="operational"&&company.mode==="active",origin:w.person?.origin||"new",source_id:w.person?.id||null,name:w.person?"":w.name.trim(),rut:w.person?"":w.rut.trim(),details:w.person?{}:{role:w.role}});
      if(rutKey(person.rut)!==rutKey(w.rut))throw new Error("El RUT registrado no coincide con la selección.");
    }
    const q=new URLSearchParams({site_id:company.siteId,company_id:company.companyId});
    if(person)q.set("person_id",person.id);
    const existing=await request<{found:boolean;dossier:BatchDossier|null}>(base+"/dossiers/lookup?"+q);
    if(existing.found&&existing.dossier){
      const oldRole=existing.dossier.shared?.role;
      if(person&&oldRole&&task.role&&normalized(oldRole)!==normalized(task.role))throw new Error("El cargo guardado es "+oldRole+". Revisa la ficha antes de generar con otro cargo.");
      return existing.dossier;
    }
    return post<BatchDossier>(base+"/dossiers",{site_id:company.siteId,company_id:company.companyId,person_id:person?.id||null,relationship:"contractor",selected_codes:[task.code],shared:person&&task.role?{role:task.role}:{},document_data:{}});
  }
  async function prepare(plan:Task[],existing:BatchItem[]=[]){
    setBusy("Preparando documentos…");setError("");setPhase("review");
    const done=[...existing],problems:Record<string,string>={};
    const dossiers=new Map<string,BatchDossier>();
    const history=new Map<string,BatchDraft[]>();
    for(const [i,task] of plan.entries()){
      if(done.some(x=>x.key===task.key))continue;
      setBusy("Preparando "+(i+1)+" de "+plan.length+"…");
      try{
        const scope=task.worker?.key||"company";
        let dossier=dossiers.get(scope);
        if(!dossier){dossier=await openDossier(task);dossiers.set(scope,dossier);}
        let old=history.get(dossier.id);
        if(!old){old=await draftsFor(dossier.id);history.set(dossier.id,old);}
        const saved=old.find(d=>!d.status.is_issued&&d.code===task.code&&d.content.values["event.date"]===todayChile()&&(!task.role||normalized(d.content.values.role||"")===normalized(task.role))&&(!task.activity||normalized(d.content.values["extra.activity"]||"")===normalized(task.activity)));
        const draft=saved||await post<BatchDraft>(root+"/dossiers/"+encodeURIComponent(dossier.id)+"/drafts",{code:task.code,guided:true,role:task.role,activity:task.activity||"",include_reference:true});
        done.push({key:task.key,dossier,draft,label:task.label,role:task.role});
        setItems([...done]);
      }catch(e){problems[task.key]=msg(e);}
    }
    setFailed(problems);
    try{await readPts(done)}catch(e){setError(msg(e))}
    setBusy("");
  }
  function start(){
    const plan:Task[]=[...companyDocs.map(code=>({key:"company:"+code,code,role:code==="pts"?companyRole:"",activity:code==="pts"?activity.trim():undefined,label:company.name})),...workers.flatMap(w=>codes.map(code=>({key:w.key+":"+code,worker:w,code,role:w.role,label:w.name})))];
    setTasks(plan);setItems([]);setFailed({});setResults([]);setEdits({});void prepare(plan);
  }
  async function savePending(){
    if(!dirty)return;
    setBusy("Guardando datos pendientes…");setError("");
    const updates=new Map<string,Record<string,string>>();
    for(const p of pending){
      if(!(p.id in edits))continue;
      for(const item of p.targets){const v=updates.get(item.draft.id)||{};v[p.field.key]=edits[p.id];updates.set(item.draft.id,v);}
    }
    const next=[...items],problems:string[]=[];
    const completed=new Set<string>();
    for(const [id,values] of updates){
      const index=next.findIndex(x=>x.draft.id===id);if(index<0)continue;
      const x=next[index];
      try{
        const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(id),{expected_revision:x.draft.revision,content:{...x.draft.content,values:{...x.draft.content.values,...values}}});
        next[index]={...x,draft};completed.add(id);
      }catch(e){problems.push(x.label+" · "+x.draft.content.title+": "+msg(e));}
    }
    setItems(next);const remaining=new Set(pendingGroups(next,catalog).map(p=>p.id));setEdits(old=>Object.fromEntries(Object.entries(old).filter(([id])=>remaining.has(id)&&!pending.find(p=>p.id===id)?.targets.every(t=>completed.has(t.draft.id)))));setError(problems.join(" · "));setBusy("");
  }
  async function linkPts(item:BatchItem,folio:string){
    if(!folio)return;
    setBusy("Vinculando PTS…");setError("");
    try{
      const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(item.draft.id),{expected_revision:item.draft.revision,content:{...item.draft.content,values:{...item.draft.content.values,"event.pts_folio":folio}}});
      setItems(old=>old.map(x=>x.key===item.key?{...x,draft}:x));
    }catch(e){setError(msg(e))}finally{setBusy("")}
  }
  async function issueReady(){
    if(!readyDocs.length||dirty)return;
    if(!window.confirm("¿Emitir "+readyDocs.length+" PDF revisados? Los documentos incompletos no se emitirán."))return;
    setBusy("Emitiendo documentos…");setError("");
    const next=[...items],out=[...results],problems:string[]=[];
    // The existing endpoint is atomic per dossier, not across dossiers.
    for(const id of new Set(readyDocs.map(x=>x.dossier.id))){
      const group=readyDocs.filter(x=>x.dossier.id===id);
      try{
        const r=await post<{url:string;filename:string}>(root+"/dossiers/"+encodeURIComponent(id)+"/issue",{documents:group.map(x=>({id:x.draft.id,revision:x.draft.revision}))});
        out.push({key:id+":"+group.map(x=>x.draft.id).join(","),label:group[0].label,url:r.url,filename:r.filename});
        for(const x of group){const i=next.findIndex(n=>n.key===x.key);next[i]={...x,draft:{...x.draft,status:{...x.draft.status,is_issued:true}}};}
        setItems([...next]);setResults([...out]);
      }catch(e){problems.push(group[0].label+": "+msg(e));}
    }
    try{
      const available=await readPts(next);
      for(const item of next.filter(x=>x.draft.code==="pts_receipt"&&!x.draft.status.is_issued&&!x.draft.content.values["event.pts_folio"])){
        const matches=(available[item.dossier.id]||[]).filter(p=>normalized(p.role||"")===normalized(item.role)&&(!p.date||p.date<=item.draft.content.values["event.date"]));
        if(matches.length!==1)continue;
        try{
          const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(item.draft.id),{expected_revision:item.draft.revision,content:{...item.draft.content,values:{...item.draft.content.values,"event.pts_folio":matches[0].folio}}});
          next[next.findIndex(x=>x.key===item.key)]={...item,draft};
        }catch(e){problems.push(item.label+": "+msg(e))}
      }
      setItems([...next]);
    }catch(e){problems.push(msg(e))}
    setError(problems.join(" · "));setBusy("");
  }
  const showPending=(p:Pending)=>{
    const value=edits[p.id]??p.value;
    const onChange=(v:string)=>setEdits(old=>({...old,[p.id]:v}));
    return <label className={"js-form-label "+(p.error?"invalid":"")} key={p.id}>{p.label}{p.targets.length>1&&<small>{p.targets.length} documentos</small>}
      {p.field.type==="select"?<select value={value} onChange={e=>onChange(e.target.value)}><option value="">Seleccionar</option>{Object.entries(p.field.options||{}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>:p.field.type==="textarea"?<textarea rows={2} value={value} onChange={e=>onChange(e.target.value)}/>:<input type={p.field.type==="date"||p.field.type==="month"?p.field.type:"text"} value={value} onChange={e=>onChange(e.target.value)}/>}
      {p.error&&<small>{p.error}</small>}</label>;
  };
  return <div className="jx-batch-workspace" hidden={!active}>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {phase==="select"?<>
      <div className="jx-batch-grid">
        <section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2><Users size={18}/> Trabajadores <small>{workers.length} seleccionados</small></h2><div className="jx-batch-heading-actions"><button disabled={workers.length>=MAX_WORKERS} onClick={()=>setPaste("")}>Pegar Excel</button><button disabled={workers.length>=MAX_WORKERS} onClick={add}><Plus size={15}/> Agregar</button></div></div>
          <label className="jx-search"><Search size={16}/><input aria-label="Buscar trabajador" type="search" value={query} placeholder="Nombre o RUT" onChange={e=>setQuery(e.target.value)}/></label>
          {paste!==null&&<div className="js-paste"><label className="js-form-label">Nombre, RUT y cargo (3 columnas)<textarea rows={4} value={paste} onChange={e=>setPaste(e.target.value)} placeholder={"Nombre\tRUT\tCargo"}/></label><button onClick={()=>setPaste(null)}>Cancelar</button><button className="primary" onClick={importWorkers}>Agregar filas</button></div>}
          {loading?<p role="status">Cargando trabajadores…</p>:<><div className="jx-batch-roster">
            {visible.map(p=><label key={personKey(p)}><input type="checkbox" checked={workers.some(w=>w.key===personKey(p))} disabled={workers.length>=MAX_WORKERS&&!workers.some(w=>w.key===personKey(p))} onChange={()=>toggle(p)}/><span>{p.name}<small>{p.rut||"RUT pendiente"}{p.role?" · "+p.role:""}</small></span></label>)}
            {!visible.length&&<small>No hay trabajadores para esta búsqueda.</small>}
          </div>{!!visible.length&&<button className="jx-text-button" onClick={()=>{setWorkers(old=>{const keys=new Set(old.map(w=>w.key));return [...old,...visible.filter(p=>!keys.has(personKey(p))).map(p=>({key:personKey(p),name:p.name,rut:p.rut,role:canonical(p.role||p.details?.role||""),person:p}))].slice(0,MAX_WORKERS);})}}>Seleccionar visibles (máx. {MAX_WORKERS})</button>}</>}
          {error&&<button onClick={()=>setRetry(n=>n+1)}>Recargar trabajadores</button>}
          {!!workers.length&&<div className="jx-batch-selected">
            {workers.map(w=><div className="jx-worker-row" key={w.key}>
              {w.person?<div><strong>{w.name}</strong><small>{w.rut||"Completa el RUT en GALANT"}</small></div>:<><input aria-label="Nombre completo" placeholder="Nombre completo" value={w.name} onChange={e=>change(w.key,{name:e.target.value})}/><input aria-label="RUT trabajador" placeholder="RUT" value={w.rut} onChange={e=>change(w.key,{rut:e.target.value})}/></>}
              <select aria-label={"Cargo de "+(w.name||"trabajador")} value={w.role} onChange={e=>change(w.key,{role:e.target.value})}><option value="">Cargo</option>{roles.map(r=><option key={r}>{r}</option>)}</select>
              <button aria-label={"Quitar "+(w.name||"trabajador")} onClick={()=>setWorkers(old=>old.filter(x=>x.key!==w.key))}>×</button>
            </div>)}
          </div>}
          {duplicate&&<p role="alert" className="js-error">Hay trabajadores con el mismo RUT.</p>}
          {codes.length>0&&workerProblems.length>0&&<small className="jx-pending-note">{workerProblems.length} trabajador(es) con nombre, RUT o cargo pendiente.</small>}
        </section>
        <section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2><FileText size={18}/> Documentos del trabajador</h2><button className="jx-text-button" onClick={()=>setCodes(codes.length?[]:catalog.filter(c=>["irl","ppe_delivery","internal_rules_receipt","pts_receipt"].includes(c.code)).map(c=>c.code))}>{codes.length?"Limpiar":"Ingreso habitual"}</button></div>
          <div className="jx-batch-docs">{catalog.filter(c=>!["induction",...companyCodes].includes(c.code)).sort((a,b)=>["irl","ppe_delivery","internal_rules_receipt","pts_receipt","labor_contract","transfer_addendum","extension_addendum"].indexOf(a.code)-["irl","ppe_delivery","internal_rules_receipt","pts_receipt","labor_contract","transfer_addendum","extension_addendum"].indexOf(b.code)).map(c=><label className={codes.includes(c.code)?"checked":""} key={c.code}><input type="checkbox" checked={codes.includes(c.code)} onChange={e=>setCodes(old=>e.target.checked?[...old,c.code]:old.filter(x=>x!==c.code))}/>{short[c.code]||c.title}</label>)}</div>
          <h2 className="jx-batch-subhead">Documentos de empresa</h2>
          <div className="jx-batch-docs">{catalog.filter(c=>companyCodes.includes(c.code)).map(c=><label key={c.code} className={companyDocs.includes(c.code)?"checked":""}><input type="checkbox" checked={companyDocs.includes(c.code)} onChange={e=>setCompanyDocs(old=>e.target.checked?[...old,c.code]:old.filter(x=>x!==c.code))}/>{short[c.code]}</label>)}</div>
          {companyDocs.includes("pts")&&<div className="jx-pts-fields"><select aria-label="Cargo PTS" value={companyRole} onChange={e=>setCompanyRole(e.target.value)}><option value="">Cargo del PTS</option>{ptsRoles.map(r=><option key={r}>{r}</option>)}</select><input aria-label="Actividad PTS" maxLength={180} placeholder="Actividad específica" value={activity} onChange={e=>setActivity(e.target.value)}/></div>}
          <div className="jx-company-actions"><button disabled={paste!==null} onClick={onInduction}>Inducción <ArrowRight size={14}/></button><button disabled={paste!==null} onClick={onRegulation}>Reglamento interno <ArrowRight size={14}/></button></div>
        </section>
      </div>
      <div className="jx-batch-footer"><span><strong>{count} documentos</strong> · {workers.length} trabajadores</span><button className="primary" disabled={!ready||loading||!!busy||paste!==null} onClick={start}>Revisar pendientes <ArrowRight size={16}/></button></div>
    </>:<>
      <div className="jx-batch-footer jx-batch-summary"><span className="jx-status-summary"><strong>{items.length}/{tasks.length} preparados</strong><span className="jx-state jx-state-ready">{readyDocs.length} listos</span><span className="jx-state jx-state-pending">{blocked.length} pendientes</span><span className="jx-state jx-state-issued">{issuedCount} emitidos</span>{Object.keys(failed).length>0&&<span className="jx-state jx-state-error">{Object.keys(failed).length} errores</span>}</span><button disabled={!!busy||dirty} onClick={()=>{if(window.confirm("Volver a la selección conserva los borradores guardados. ¿Continuar?"))setPhase("select")}}>Cambiar selección</button></div>
      {busy&&<div className="jx-processing" role="status">{busy}</div>}
      {Object.keys(failed).length>0&&<section className="js-panel"><h2>No se pudieron preparar {Object.keys(failed).length}</h2>{tasks.filter(t=>failed[t.key]).map(t=><p className="js-error" key={t.key}>{t.label} · {short[t.code]||t.code}: {failed[t.key]}</p>)}<button disabled={!!busy||dirty} onClick={()=>void prepare(tasks,items)}>Reintentar pendientes</button></section>}
      <div className="jx-batch-review">
        <section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2>Datos pendientes <small>{pending.length}</small></h2></div>
          {!pending.length&&<p className="jx-batch-clear"><Check size={17}/> No hay campos pendientes de completar.</p>}
          <fieldset className="js-fieldset" disabled={!!busy}>{sections.map(s=><details key={s} open={currentSection===s} onToggle={e=>{if(e.currentTarget.open&&currentSection!==s)setExpanded(s);}}><summary>{s} · {pending.filter(p=>p.scope===s).length}</summary><div className="jx-batch-fields">{pending.filter(p=>p.scope===s).map(showPending)}</div></details>)}</fieldset>
          {dirty&&<button className="primary" disabled={!!busy} onClick={()=>void savePending()}>Guardar datos pendientes</button>}
          {items.filter(x=>x.draft.code==="pts_receipt"&&(!x.draft.content.values["event.pts_folio"]||x.draft.status.errors.some(e=>e.startsWith("event.pts_folio:")))&&!x.draft.status.is_issued).map(item=><label className="js-form-label" key={item.key}>PTS de {item.label}<select disabled={!!busy||dirty} value="" onChange={e=>void linkPts(item,e.target.value)}><option value="">Seleccionar PTS emitido</option>{(pts[item.dossier.id]||[]).filter(p=>normalized(p.role||"")===normalized(item.role)).map(p=><option value={p.folio} key={p.folio}>{p.activity||p.label}</option>)}</select>{!(pts[item.dossier.id]||[]).some(p=>normalized(p.role||"")===normalized(item.role))&&<small>Emite primero el PTS de la empresa para este cargo.</small>}</label>)}
        </section>
        <section className="js-panel jx-batch-panel"><div className="jx-batch-heading"><h2>Documentos</h2></div>
          <div className="jx-batch-status">{items.map(item=><div key={item.key}><span><strong>{short[item.draft.code]||item.draft.content.title}</strong><small>{item.label}{item.role?" · "+item.role:""}</small>{!!item.draft.status.warnings?.length&&!item.draft.status.is_issued&&<details><summary>Avisos de revisión ({item.draft.status.warnings.length})</summary>{item.draft.status.warnings.map((w,i)=><small key={i}>{w}</small>)}</details>}</span><span className={"jx-state "+(item.draft.status.is_issued?"jx-state-issued":item.draft.status.can_issue?"jx-state-ready":"jx-state-pending")}>{item.draft.status.is_issued?"Emitido":item.draft.status.can_issue?"Listo":"Revisar"}</span><button disabled={!!busy||dirty} onClick={()=>onEdit(item,items)}>Abrir</button></div>)}</div>
        </section>
      </div>
      <div className="jx-batch-footer"><span>{blocked.length?blocked.length+" documentos necesitan revisión":"Sin documentos pendientes"}</span><button className="primary" disabled={!!busy||dirty||!readyDocs.length} onClick={()=>void issueReady()}>Emitir {readyDocs.length} listos</button></div>
      {!!results.length&&<section className="js-panel jx-batch-panel"><h2>PDF emitidos</h2>{results.map(r=><div className="jx-batch-result" key={r.key}><span>{r.label}</span><a className="jx-issued-link" href={r.url} target="_blank" rel="noopener noreferrer">Abrir PDF</a></div>)}</section>}
    </>}
  </div>;
}
