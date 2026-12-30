import {useEffect,useMemo,useRef,useState} from "react";
import {ArrowRight,Check,Download,FileText,Plus,Search,Users} from "lucide-react";
import {request,requestResponse} from "./api";
import {pdfName} from "./javiera-pdf-name";
import JavieraHistory from "./JavieraHistory";
import {rutValid,todayChile} from "./javiera-induction-state";
import type {CompanyContext} from "./JavieraCompanyPicker";
import type {Catalog} from "./javiera-studio-types";
import {categories,companyCodes,normalized,pendingGroups} from "./javiera-batch";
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
type PtsSelection={role:string;activity:string};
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
export default function JavieraBatch({company,catalog,active,initialCategory="prevencion",onEdit,onInduction,onRegulation,onLocked}:{company:CompanyContext;initialCategory?:"empresa"|"prevencion";catalog:Catalog[];active:boolean;onEdit:(item:BatchItem,items:BatchItem[])=>void;onInduction:()=>void;onRegulation:()=>void;onLocked:(locked:boolean)=>void}){
  const [people,setPeople]=useState<Person[]>([]);
  const [loading,setLoading]=useState(true);
  const [retry,setRetry]=useState(0);
  const [query,setQuery]=useState("");
  const [paste,setPaste]=useState<string|null>(null);
  const [workers,setWorkers]=useState<Worker[]>([]);
  const [codes,setCodes]=useState<string[]>([]);
  const [companyDocs,setCompanyDocs]=useState<string[]>([]);
  const [companyRole,setCompanyRole]=useState("");
  const [useContractProfile,setUseContractProfile]=useState(false);
  const [activity,setActivity]=useState("");
  const [category,setCategory]=useState<string>(initialCategory);
  const [ptsSelection,setPtsSelection]=useState<PtsSelection[]>([]);
  const [showPts,setShowPts]=useState(false);
  const [issuedFolios,setIssuedFolios]=useState<Record<string,string>>({});
  const [items,setItems]=useState<BatchItem[]>([]);
  const [tasks,setTasks]=useState<Task[]>([]);
  const [failed,setFailed]=useState<Record<string,string>>({});
  const [phase,setPhase]=useState<"select"|"review">("select");
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [edits,setEdits]=useState<Record<string,string>>({});
  const [results,setResults]=useState<Result[]>([]);
  const [downloading,setDownloading]=useState("");
  const [downloadError,setDownloadError]=useState("");
  const [expanded,setExpanded]=useState<string|null>(null);
  const serial=useRef(0);
  const roles=catalog.find(c=>c.code==="irl")?.roles||[];
  const ptsRoles=catalog.find(c=>c.code==="pts")?.roles||roles;
  const activityOptions=catalog.find(c=>c.code==="pts")?.activities||{};
  const offered=activityOptions[companyRole]||[];
  const effectivePts=companyDocs.includes("pts")?ptsSelection:[];
  const addPts=()=>{
    if(!companyRole||!activity.trim()||ptsSelection.some(p=>normalized(p.role)===normalized(companyRole)&&normalized(p.activity)===normalized(activity)))return;
    setPtsSelection(old=>[...old,{role:companyRole,activity:activity.trim()}]);setActivity("");
  };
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
    return next;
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
    setWorkers(old=>old.some(w=>w.key===key)?old.filter(w=>w.key!==key):old.length<MAX_WORKERS?[...old,{key,name:p.name,rut:p.rut,role:canonical(p.role||p.details?.role||"")||p.role||p.details?.role||"",person:p}]:old);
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
      const [name,rut,rawRole]=cols;const role=canonical(rawRole||"")||(!codes.includes("irl")?(rawRole||"").trim():"");
      if(cols.length!==3||!name||!rutValid(rut)||!role||seen.has(rutKey(rut))){invalid.push(i+1);continue;}
      const known=people.find(p=>rutKey(p.rut)===rutKey(rut));
      if(known&&normalized(name)!==normalized(known.name)){invalid.push(i+1);continue;}
      seen.add(rutKey(rut));
      added.push({key:known?personKey(known):"new:"+ ++serial.current,name:known?.name||name,rut:known?.rut||rut,role,person:known});
    }
    if(invalid.length||added.length+workers.length>MAX_WORKERS){setError(invalid.length?"Revisa las filas "+invalid.join(", ")+". Se requieren nombre, RUT válido y cargo, sin repetidos. Para IRL selecciona un cargo del catálogo.":"Máximo "+MAX_WORKERS+" trabajadores por lote.");return;}
    setWorkers(old=>[...old,...added]);setPaste(null);setError("");
  }
  const change=(key:string,patch:Partial<Worker>)=>setWorkers(old=>old.map(w=>w.key===key?{...w,...patch}:w));
  const roleRequired=codes.some(c=>["irl","pts_receipt","ppe_delivery","labor_contract","transfer_addendum"].includes(c));
  const workerProblems=workers.filter(w=>w.name.trim().length<2||!rutValid(w.rut)||((roleRequired||!w.person)&&!w.role.trim())||(codes.includes("irl")&&!canonical(w.role)));
  const duplicate=workers.some((w,i)=>!!rutKey(w.rut)&&workers.some((other,j)=>i!==j&&rutKey(other.rut)===rutKey(w.rut)));
  const count=codes.length*workers.length+companyDocs.filter(c=>c!=="pts").length+effectivePts.length;
  const ready=count>0&&(!codes.length||workers.length>0&&!workerProblems.length&&!duplicate)&&(!companyDocs.includes("pts")||effectivePts.length>0)&&(!companyDocs.includes("sworn_declaration")||workers.length===0);
  const pending=useMemo(()=>pendingGroups(items,catalog),[items,catalog]);
  const sections=[...new Set(pending.map(p=>p.scope))];
  const currentSection=expanded&&sections.includes(expanded)?expanded:sections[0];
  const dirty=Object.keys(edits).length>0;
  const plannedFor=(item:BatchItem)=>item.draft.code==="pts_receipt"?tasks.filter(t=>t.code==="pts"&&normalized(t.role)===normalized(item.role)):[];
  const awaitingPlanned=(item:BatchItem)=>plannedFor(item).length>0&&!item.draft.content.values["event.pts_folio"];
  const readyDocs=items.filter(x=>x.draft.status.can_issue&&!x.draft.status.is_issued&&(!awaitingPlanned(x)||plannedFor(x).every(t=>items.some(p=>p.key===t.key&&(p.draft.status.can_issue||p.draft.status.is_issued)))));
  const issuedCount=items.filter(x=>x.draft.status.is_issued).length;
  const blocked=items.filter(x=>!x.draft.status.is_issued&&!readyDocs.includes(x));
  const downloadable=items.flatMap(x=>{const folio=x.draft.status.issued_folio||issuedFolios[x.key];return x.draft.status.is_issued&&folio?[{item:x,folio}]:[]});
  const complete=!busy&&tasks.length>0&&issuedCount===tasks.length&&Object.keys(failed).length===0;
  const titleOf=(item:BatchItem)=>item.draft.code==="pts"?"PTS · "+(item.draft.content.values["extra.activity"]||item.draft.content.title):short[item.draft.code]||item.draft.content.title;
  function newLot(){
    setWorkers([]);setQuery("");setShowPts(false);setUseContractProfile(false);setExpanded(null);setCodes([]);setCompanyDocs([]);setPtsSelection([]);setCompanyRole("");setActivity("");setCategory("prevencion");
    setItems([]);setTasks([]);setResults([]);setIssuedFolios({});setFailed({});setEdits({});setError("");setDownloadError("");setPhase("select");
    document.querySelector(".jx-batch-workspace")?.scrollIntoView({block:"start"});
  }
  async function download(ids:string[],filename:string){
    if(!ids.length||downloading)return;
    const many=ids.length>1;
    setDownloading(many?"Descargando paquete…":"Descargando PDF…");setDownloadError("");
    try{
      const response=await requestResponse(many?base+"/issues/download":base+"/issues/"+encodeURIComponent(ids[0])+"/pdf",
        many?{method:"POST",body:JSON.stringify({ids})}:{});
      const mime=many?"application/zip":"application/pdf";
      if(!response.headers.get("content-type")?.includes(mime))throw new Error("El servidor no devolvió el archivo solicitado.");
      const url=URL.createObjectURL(await response.blob());
      const a=document.createElement("a");a.href=url;a.download=filename;document.body.appendChild(a);a.click();a.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url),30000);
    }catch(e){setDownloadError(msg(e))}finally{setDownloading("")}
  }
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
        let draft=saved||await post<BatchDraft>(root+"/dossiers/"+encodeURIComponent(dossier.id)+"/drafts",{code:task.code,guided:true,role:task.role,activity:task.activity||"",include_reference:true,use_contract_profile:task.code==="labor_contract"&&useContractProfile});
        if(task.code==="pts_receipt"&&plan.some(p=>p.code==="pts"&&normalized(p.role)===normalized(task.role))&&draft.content.values["event.pts_folio"]){
          draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(draft.id),{expected_revision:draft.revision,content:{...draft.content,values:{...draft.content.values,"event.pts_folio":""}}});
        }
        done.push({key:task.key,dossier,draft,label:task.label,role:task.role});
        setItems([...done]);
      }catch(e){problems[task.key]=msg(e);}
    }
    setFailed(problems);
    // Rehydrate an old unlinked receipt from a unique eligible procedure.
    // When multiple PTS exist, the user may optionally choose in the editor.
    const oldReceipts=done.filter(x=>x.draft.code==="pts_receipt"&&!x.draft.content.values["event.pts_folio"]&&!plan.some(t=>t.code==="pts"&&normalized(t.role)===normalized(x.role)));
    if(oldReceipts.length){
      try{
        const available=await readPts(oldReceipts);
        for(const item of oldReceipts){
          const matches=(available[item.dossier.id]||[]).filter(p=>normalized(p.role||"")===normalized(item.role)&&(!p.date||p.date<=item.draft.content.values["event.date"]));
          if(matches.length!==1)continue;
          const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(item.draft.id),{expected_revision:item.draft.revision,content:{...item.draft.content,values:{...item.draft.content.values,"event.pts_folio":matches[0].folio}}});
          done[done.findIndex(x=>x.key===item.key)]={...item,draft};
        }
        setItems([...done]);
      }catch(e){setError("La recepción externa sigue disponible. No se pudo vincular automáticamente un PTS: "+msg(e))}
    }
    setBusy("");
  }
  function start(){
    const plan:Task[]=[...effectivePts.map(p=>({key:"company:pts:"+normalized(p.role)+":"+normalized(p.activity),code:"pts",role:p.role,activity:p.activity,label:company.name})),...companyDocs.filter(c=>c!=="pts").map(code=>({key:"company:"+code,code,role:"",label:company.name})),...workers.flatMap(w=>codes.map(code=>({key:w.key+":"+code,worker:w,code,role:w.role,label:w.name})))];
    setTasks(plan);setItems([]);setFailed({});setResults([]);setEdits({});setIssuedFolios({});void prepare(plan);
  }
  async function savePending(reuse=false){
    if(!dirty)return;
    setBusy("Guardando datos pendientes…");setError("");
    const updates=new Map<string,Record<string,string>>();
    for(const p of pending){
      if(!(p.id in edits))continue;
      for(const item of p.targets){
        const v=updates.get(item.draft.id)||{};v[p.field.key]=edits[p.id];updates.set(item.draft.id,v);

      }
    }
    const next=[...items],problems:string[]=[];
    const completed=new Set<string>();
    for(const [id,values] of updates){
      const index=next.findIndex(x=>x.draft.id===id);if(index<0)continue;
      const x=next[index];
      try{
        const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(id),{expected_revision:x.draft.revision,content:{...x.draft.content,values:{...x.draft.content.values,...values}}});
        next[index]={...x,draft};completed.add(id);
        if(reuse){
          const requested=Object.keys(values);
          const stable=requested.some(k=>k.startsWith("extra.")||k.startsWith("contract.")&&!["contract.start","contract.end","contract.new_end","contract.transfer_date","contract.original_ref"].includes(k));
          // These existing endpoints save only allowed, validated stable fields.
          if(stable&&(draft.status as {reusable_count?:number}).reusable_count){
            try{await post(root+"/drafts/"+encodeURIComponent(id)+"/document-defaults",{expected_revision:draft.revision});}
            catch(e){problems.push(x.label+": datos guardados, no se pudo configurar reutilización: "+msg(e));}
          }
          if(draft.code==="irl"&&requested.some(k=>["event.risk_matrix","event.preventive_program","event.work_front","event.emergency_plan","event.hds_reference","event.instructor"].includes(k))){
            try{await post(root+"/drafts/"+encodeURIComponent(id)+"/prevention-context",{expected_revision:draft.revision});}
            catch(e){problems.push(x.label+": datos guardados, no se pudo configurar prevención: "+msg(e));}
          }
        }
      }catch(e){problems.push(x.label+" · "+x.draft.content.title+": "+msg(e));}
    }
    setItems(next);const remaining=new Set(pendingGroups(next,catalog).map(p=>p.id));setEdits(old=>Object.fromEntries(Object.entries(old).filter(([id])=>remaining.has(id)&&!pending.find(p=>p.id===id)?.targets.every(t=>completed.has(t.draft.id)))));setError(problems.join(" · "));setBusy("");
  }
  async function issueReady(){
    if(!readyDocs.length||dirty)return;
    setBusy("Emitiendo documentos…");setError("");
    const next=[...items],out=[...results],problems:string[]=[],folios={...Object.fromEntries(items.flatMap(x=>x.draft.status.issued_folio?[[x.key,x.draft.status.issued_folio]]:[])),...issuedFolios};
    // Issue company PTS first, then the receipts that depend on them.
    async function emitGroups(wave:BatchItem[]){
    for(const id of new Set(wave.map(x=>x.dossier.id))){
      const all=wave.filter(x=>x.dossier.id===id);
      for(let offset=0;offset<all.length;offset+=10){
        const group=all.slice(offset,offset+10);
        try{
          const r=await post<{url:string;filename:string;documents:{id:string;ok:boolean;code:string}[]}>(root+"/dossiers/"+encodeURIComponent(id)+"/issue",{documents:group.map(x=>({id:x.draft.id,revision:x.draft.revision}))});
          out.push({key:id+":"+group.map(x=>x.draft.id).join(","),label:group[0].label,url:r.url,filename:r.filename});
          for(const [index,x] of group.entries()){
            const issued=r.documents?.[index];if(!issued?.ok||!issued.id||issued.code!==x.draft.code){problems.push(x.label+": No se confirmó la emisión de "+titleOf(x)+".");continue;}
            const i=next.findIndex(n=>n.key===x.key);next[i]={...x,draft:{...x.draft,status:{...x.draft.status,is_issued:true,issued_folio:issued.id}}};folios[x.key]=issued.id;
          }
          setItems([...next]);setResults([...out]);setIssuedFolios({...folios});
        }catch(e){problems.push(group[0].label+": "+msg(e));}
      }
    }
    }
    await emitGroups(readyDocs.filter(x=>!awaitingPlanned(x)));
    const linked:BatchItem[]=[];
    try{
      const waiting=next.filter(x=>awaitingPlanned(x)&&!x.draft.status.is_issued);
      const available=await readPts(waiting);
      for(const item of waiting){
        const matches=(available[item.dossier.id]||[]).filter(p=>normalized(p.role||"")===normalized(item.role)&&(!p.date||p.date<=item.draft.content.values["event.date"]));
        const planned=tasks.filter(t=>t.code==="pts"&&normalized(t.role)===normalized(item.role));
        if(!planned.length)continue;
        const chosen=planned.map(t=>folios[t.key]).filter(Boolean);
        if(!chosen.length||planned.length&&chosen.length!==planned.length||!chosen.every(f=>matches.some(m=>m.folio===f)))continue;
        try{
          const draft=await put<BatchDraft>(root+"/drafts/"+encodeURIComponent(item.draft.id),{expected_revision:item.draft.revision,content:{...item.draft.content,values:{...item.draft.content.values,"event.pts_folio":chosen.join("\n")}}});
          const updated={...item,draft};
          next[next.findIndex(x=>x.key===item.key)]=updated;
          if(draft.status.can_issue&&readyDocs.some(x=>x.key===item.key))linked.push(updated);
        }catch(e){problems.push(item.label+": "+msg(e))}
      }
      setItems([...next]);
    }catch(e){problems.push(msg(e))}
    await emitGroups(linked);
    setError(problems.join(" · "));setBusy("");
  }
  const showPending=(p:Pending)=>{
    const value=edits[p.id]??p.value;
    const onChange=(v:string)=>setEdits(old=>({...old,[p.id]:v}));
    return <div className={"js-form-label "+(p.error?"invalid":"")} key={p.id}><label className="js-form-label">{p.field.key==="event.emergency_plan"?"Plan de emergencia de la obra (configurar una sola vez)":p.label}{p.targets.length>1&&<small>{p.targets.length} documentos</small>}
      {p.field.type==="select"?<select value={value} onChange={e=>onChange(e.target.value)}><option value="">Seleccionar</option>{Object.entries(p.field.options||{}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>:p.field.type==="textarea"?<textarea rows={2} value={value} onChange={e=>onChange(e.target.value)}/>:<input type={p.field.type==="date"||p.field.type==="month"?p.field.type:"text"} value={value} onChange={e=>onChange(e.target.value)}/>}
      {p.error&&<small>{p.error}</small>}</label>
      </div>;
  };
  return <div className="jx-batch-workspace" hidden={!active}>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {phase==="select"?<>
      <div className="jx-guide-banner"><strong>1. Selecciona qué necesitas preparar</strong><p>Elige documentos de la empresa o de los trabajadores. JAVIERA recuperará los datos ya registrados.</p></div>
      <div className="jx-batch-grid">
        <section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2><Users size={18}/> Trabajadores <small>{workers.length} seleccionados</small></h2><div className="jx-batch-heading-actions"><button disabled={workers.length>=MAX_WORKERS} onClick={()=>setPaste("")}>Pegar Excel</button><button disabled={workers.length>=MAX_WORKERS} onClick={add}><Plus size={15}/> Agregar</button></div></div>
          <label className="jx-search"><Search size={16}/><input aria-label="Buscar trabajador" type="search" value={query} placeholder="Nombre o RUT" onChange={e=>setQuery(e.target.value)}/></label>
          {paste!==null&&<div className="js-paste"><label className="js-form-label">Nombre, RUT y cargo (3 columnas)<textarea rows={4} value={paste} onChange={e=>setPaste(e.target.value)} placeholder={"Nombre\tRUT\tCargo"}/></label><button onClick={()=>setPaste(null)}>Cancelar</button><button className="primary" onClick={importWorkers}>Agregar filas</button></div>}
          {loading?<p role="status">Cargando trabajadores…</p>:<><div className="jx-batch-roster">
            {visible.map(p=><label key={personKey(p)}><input type="checkbox" checked={workers.some(w=>w.key===personKey(p))} disabled={workers.length>=MAX_WORKERS&&!workers.some(w=>w.key===personKey(p))} onChange={()=>toggle(p)}/><span>{p.name}<small>{p.rut||"RUT pendiente"}{p.role?" · "+p.role:""}</small></span></label>)}
            {!visible.length&&<small>No hay trabajadores para esta búsqueda.</small>}
          </div>{!!visible.length&&<button className="jx-text-button" onClick={()=>{setWorkers(old=>{const keys=new Set(old.map(w=>w.key));return [...old,...visible.filter(p=>!keys.has(personKey(p))).map(p=>({key:personKey(p),name:p.name,rut:p.rut,role:canonical(p.role||p.details?.role||"")||p.role||p.details?.role||"",person:p}))].slice(0,MAX_WORKERS);})}}>Seleccionar visibles (máx. {MAX_WORKERS})</button>}</>}
          {error&&<button onClick={()=>setRetry(n=>n+1)}>Recargar trabajadores</button>}
          {!!workers.length&&<div className="jx-batch-selected">
            {workers.map(w=><div className="jx-worker-row" key={w.key}>
              {w.person?<div><strong>{w.name}</strong><small>{w.rut||"Completa el RUT en GALANT"}</small></div>:<><input aria-label="Nombre completo" placeholder="Nombre completo" value={w.name} onChange={e=>change(w.key,{name:e.target.value})}/><input aria-label="RUT trabajador" placeholder="RUT" value={w.rut} onChange={e=>change(w.key,{rut:e.target.value})}/></>}
              <select aria-label={"Cargo de "+(w.name||"trabajador")} value={w.role} onChange={e=>change(w.key,{role:e.target.value})}><option value="">Cargo</option>{w.role&&!canonical(w.role)&&<option value={w.role}>{w.role} (cargo registrado)</option>}{roles.map(r=><option key={r}>{r}</option>)}</select>
              <button aria-label={"Quitar "+(w.name||"trabajador")} onClick={()=>setWorkers(old=>old.filter(x=>x.key!==w.key))}>×</button>
            </div>)}
          </div>}
          {duplicate&&<p role="alert" className="js-error">Hay trabajadores con el mismo RUT.</p>}
          {codes.length>0&&workerProblems.length>0&&<small className="jx-pending-note">{workerProblems.length} trabajador(es) con nombre, RUT o cargo pendiente.</small>}
        </section>
        <section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2><FileText size={18}/> Documentos</h2><div className="jx-batch-heading-actions"><button className="jx-text-button" onClick={()=>{setCategory("prevencion");setCodes(old=>[...new Set([...old,...catalog.filter(c=>["irl","ppe_delivery","internal_rules_receipt","pts_receipt"].includes(c.code)).map(c=>c.code)])]);}}>Ingreso habitual</button><button className="jx-text-button" onClick={()=>{setCodes([]);setCompanyDocs([])}}>Limpiar</button></div></div>
          <nav className="jx-doc-tabs" aria-label="Categorías de documentos">{categories.map(g=><button key={g.id} type="button" data-category={g.id} aria-pressed={category===g.id} onClick={()=>setCategory(g.id)}>{g.label}<span>{g.codes.filter(c=>codes.includes(c)||companyDocs.includes(c)).length}</span></button>)}</nav>
          <div className="jx-batch-docs" data-category={category}>{(categories.find(g=>g.id===category)?.codes||[]).map(code=>{
            const c=catalog.find(d=>d.code===code);if(!c)return null;
            const enterprise=companyCodes.includes(code), checked=(enterprise?companyDocs:codes).includes(code);
            return <label key={code} className={checked?"checked":""}><input type="checkbox" checked={checked} disabled={code==="sworn_declaration"&&workers.length>0&&!checked} onChange={e=>{
              const set=enterprise?setCompanyDocs:setCodes;set(old=>e.target.checked?[...old,code]:old.filter(x=>x!==code));
              if(code==="pts"&&e.target.checked)setShowPts(true);
            }}/>{short[code]||c.title}</label>;
          })}</div>
          {category==="subcontratos"&&codes.includes("labor_contract")&&<label className="jx-pts-option"><input type="checkbox" checked={useContractProfile} onChange={e=>setUseContractProfile(e.target.checked)}/>Aplicar perfiles laborales guardados a los nuevos contratos, si corresponden a lo pactado.</label>}
          {category==="empresa"&&<><div className="jx-company-actions"><button disabled={paste!==null} onClick={onInduction}>Inducción <ArrowRight size={14}/></button><button disabled={paste!==null} onClick={onRegulation}>Reglamento interno <ArrowRight size={14}/></button></div>{workers.length>0&&<small className="jx-pending-note">La declaración sin trabajadores exige una selección sin personal.</small>}</>}
          {category==="empresa"&&companyDocs.includes("pts")&&<div className="jx-pts-config">
            <button className="jx-text-button" aria-expanded={showPts} onClick={()=>setShowPts(v=>!v)}>{effectivePts.length} PTS · {new Set(effectivePts.map(p=>p.role)).size} cargos {showPts?"▴":"▾"}</button>
            {showPts&&<><div className="jx-pts-fields"><select aria-label="Cargo PTS" value={companyRole} onChange={e=>{setCompanyRole(e.target.value);setActivity("")}}><option value="">Cargo del PTS</option>{ptsRoles.map(r=><option key={r}>{r}</option>)}</select>{!offered.length&&<><input aria-label="Actividad PTS" maxLength={180} placeholder="Actividad específica" value={activity} onChange={e=>setActivity(e.target.value)}/><button disabled={!companyRole||!activity.trim()} onClick={addPts}><Plus size={14}/> Agregar</button></>}</div>
              {offered.map(a=><label className="jx-pts-option" key={a}><input type="checkbox" checked={ptsSelection.some(p=>p.role===companyRole&&p.activity===a)} onChange={e=>setPtsSelection(old=>e.target.checked?[...old,{role:companyRole,activity:a}]:old.filter(p=>p.role!==companyRole||p.activity!==a))}/>{a}</label>)}
              <div className="jx-pts-list">{effectivePts.map(p=><div key={p.role+":"+p.activity}><span>{p.activity}<small>{p.role}</small></span><button aria-label={"Quitar PTS "+p.activity} onClick={()=>setPtsSelection(old=>old.filter(x=>x!==p))}>×</button></div>)}</div></>}
          </div>}
        </section>
      </div>
      <div className="jx-batch-footer"><span><strong>{count} documentos</strong> · {workers.length} trabajadores</span><button className="primary" disabled={!ready||loading||!!busy||paste!==null} onClick={start}>Preparar documentos <ArrowRight size={16}/></button></div>
    </>:<>
      {!complete&&<>
      <div className={"jx-guide-banner "+(Object.keys(failed).length?"jx-guide-error":blocked.length?"jx-guide-pending":"jx-guide-success")} role="status">
        <strong>{Object.keys(failed).length?"No se pudieron preparar todos los documentos":blocked.length?"2. Completa lo que falta":readyDocs.length?"3. ¡Todo listo para emitir!":"3. Documentos emitidos"}</strong>
        <p>{Object.keys(failed).length?"Reintenta los documentos que no se pudieron preparar.":pending.length?`Completa ${pending.length} dato(s) compartidos. No necesitas revisar cada documento.`:blocked.length?"Abre el documento marcado para resolver su pendiente o vincular el PTS.":readyDocs.length?`Revisa y genera ${readyDocs.length} documento(s).`:"Descarga los archivos disponibles abajo."}</p>
      </div>
      <div className="jx-batch-footer jx-batch-summary"><span className="jx-status-summary"><strong>{items.length}/{tasks.length} preparados</strong><span className="jx-state jx-state-ready">{readyDocs.length} listos</span><span className="jx-state jx-state-pending">{blocked.length} pendientes</span><span className="jx-state jx-state-issued">{issuedCount} emitidos</span>{Object.keys(failed).length>0&&<span className="jx-state jx-state-error">{Object.keys(failed).length} errores</span>}</span><button disabled={!!busy||dirty} onClick={()=>setPhase("select")}>Cambiar selección</button></div>
      {busy&&<div className="jx-processing" role="status">{busy}</div>}
      {Object.keys(failed).length>0&&<section className="js-panel"><h2>No se pudieron preparar {Object.keys(failed).length}</h2>{tasks.filter(t=>failed[t.key]).map(t=><p className="js-error" key={t.key}>{t.label} · {short[t.code]||t.code}: {failed[t.key]}</p>)}<button disabled={!!busy||dirty} onClick={()=>void prepare(tasks,items)}>Reintentar pendientes</button></section>}
      <div className={"jx-batch-review "+(!blocked.length&&!pending.length?"jx-review-complete":"")}>
        {(!!blocked.length||!!pending.length)&&<section className="js-panel jx-batch-panel">
          <div className="jx-batch-heading"><h2>Datos pendientes <small>{pending.length}</small></h2></div>
          {!pending.length&&<p className="jx-batch-clear"><Check size={17}/> No hay campos pendientes de completar.</p>}
          <fieldset className="js-fieldset" disabled={!!busy}>{sections.map(s=><details key={s} open={currentSection===s} onToggle={e=>{if(e.currentTarget.open&&currentSection!==s)setExpanded(s);}}><summary>{s} · {pending.filter(p=>p.scope===s).length}</summary><div className="jx-batch-fields">{pending.filter(p=>p.scope===s).map(showPending)}</div></details>)}</fieldset>
          {dirty&&<div className="jx-batch-heading-actions"><button className="primary" disabled={!!busy} onClick={()=>void savePending(true)}>Guardar y continuar <ArrowRight size={16}/></button></div>}
          {items.filter(x=>awaitingPlanned(x)&&!x.draft.status.is_issued).map(item=><p className="jx-pending-note" key={item.key}>PTS de {item.label}: se vincularán y se emitirán las recepciones automáticamente después de los procedimientos seleccionados.</p>)}

        </section>}
        <section className="js-panel jx-batch-panel"><div className="jx-batch-heading"><h2>{blocked.length?"Estado de los documentos":"Documentos preparados"}</h2></div>
          <div className="jx-batch-status">{items.map(item=><div key={item.key}><span><strong>{item.draft.code==="pts"?(item.draft.content.values["extra.activity"]||"PTS"):short[item.draft.code]||item.draft.content.title}</strong><small>{item.label}{item.role?" · "+item.role:""}</small>{item.draft.code==="pts_receipt"&&!item.draft.content.values["event.pts_folio"]&&!plannedFor(item).length&&<small>Procedimientos externos · identifica antes de firmar.</small>}{!!item.draft.status.warnings?.length&&!item.draft.status.is_issued&&<details><summary>Avisos de revisión ({item.draft.status.warnings.length})</summary>{item.draft.status.warnings.map((w,i)=><small key={i}>{w}</small>)}</details>}</span><span className={"jx-state "+(item.draft.status.is_issued?"jx-state-issued":readyDocs.includes(item)?"jx-state-ready":"jx-state-pending")}>{item.draft.status.is_issued?"Emitido":readyDocs.includes(item)?(awaitingPlanned(item)?"Listo · vinculará PTS":item.draft.status.warnings?.length?"Listo · aviso":"Listo"):awaitingPlanned(item)?"En espera de PTS":"Revisar"}</span><button disabled={!!busy||dirty} onClick={()=>onEdit(item,items)}>{item.draft.status.is_issued||item.draft.status.can_issue?"Ver":"Corregir"}</button></div>)}</div>
        </section>
      </div>
      <div className="jx-batch-footer"><span>{blocked.length?blocked.length+" documento(s) necesitan revisión":"Sin documentos pendientes"}</span><button className={blocked.length?"":"primary"} disabled={!!busy||dirty||!readyDocs.length} onClick={()=>void issueReady()}>{blocked.length?`Emitir ${readyDocs.length} listos por ahora`:`Generar ${readyDocs.length} documentos`}</button></div>
      </>}
      {!!issuedCount&&<section className={"js-panel jx-download-panel "+(complete?"jx-download-complete":"")}>
        <div className="jx-download-intro"><span className="jx-download-mark"><Check size={25}/></span><div><h2>{complete?"¡Documentos generados!":"Documentos ya emitidos"}</h2><p>{issuedCount} PDF {complete?"listos para descargar.":"disponibles; puedes seguir completando los restantes."}</p></div></div>
        <div className="jx-download-actions">
          <button className="primary" disabled={!!downloading||!downloadable.length} onClick={()=>void download([...new Set(downloadable.map(x=>x.folio))],downloadable.length===1?pdfName(titleOf(downloadable[0].item),downloadable[0].item.label):"JAVIERA - Documentos.zip")}><Download size={18}/> {downloadable.length>1?"Descargar todos (ZIP)":"Descargar PDF"}</button>
          {complete&&<button disabled={!!downloading} onClick={newLot}><Plus size={18}/> Generar más documentos</button>}
        </div>
        {downloading&&<p role="status">{downloading}</p>}{downloadError&&<p role="alert" className="js-error">{downloadError}</p>}
        {downloadable.length<issuedCount&&<p className="js-note">Algunos archivos se pueden recuperar desde el historial.</p>}
        <details className="jx-download-list" open={!complete||downloadable.length<=6}>
          <summary>Descargar documentos individuales ({downloadable.length})</summary>
          {downloadable.map(({item,folio})=><div className="jx-batch-result" key={item.key}><span><strong>{titleOf(item)}</strong><small>{item.label}</small></span><button disabled={!!downloading} onClick={()=>void download([folio],pdfName(titleOf(item),item.label))} aria-label={"Descargar "+titleOf(item)+" de "+item.label}><Download size={16}/> Descargar PDF</button></div>)}
        </details>
        {!!results.length&&<details className="jx-download-list"><summary>Ver paquetes PDF por expediente</summary>{results.map(r=><div className="jx-batch-result" key={r.key}><span>{r.label}</span><a className="jx-issued-link" href={r.url} target="_blank" rel="noopener noreferrer">Ver paquete</a></div>)}</details>}
        <JavieraHistory/>
      </section>}
    </>}
  </div>;
}
