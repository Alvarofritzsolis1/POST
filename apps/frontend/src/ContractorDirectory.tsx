import {useCallback, useEffect, useRef, useState} from "react";
import {Search, MessageCircle, Users, MapPin, BriefcaseBusiness} from "lucide-react";
import {net} from "./networkApi";
import {Drawer, errorText} from "./NetworkUI";
import RequirementCandidateChat from "./RequirementCandidateChat";
import DeleteContractorProfile from "./DeleteContractorProfile";
import "./requirement-workspace.css";
import "./contractor-directory.css";
type Person = {id:string;name:string;company:string;trades:string[];work_area:string;work_communes:string[];
  workers:number|null;experience:string;availability:string;interest:string;updated_at:string;phone:string;email:string;
  summary:string;missing:string[]};
type Directory = {rows:Person[];total:number;can_delete:boolean};
const PAGE=24;
export default function ContractorDirectory({userId, specialties, initialQuery = "", title = "Contratistas"}: {
  userId: string; specialties: string[]; initialQuery?: string; title?: string;
}) {
  const [q,setQ]=useState(initialQuery);
  const [trade,setTrade]=useState("");
  const [page,setPage]=useState(0);
  const [data,setData]=useState<Directory|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [selected,setSelected]=useState<Person|null>(null);
  const [chat,setChat]=useState(false);
  const [dirty,setDirty]=useState(false);
  const seq=useRef(0);
  const load=useCallback(async()=>{
    const id=++seq.current;
    setLoading(true);setError("");
    try {
      const result=await net<Directory>("/contractors-directory?"+new URLSearchParams({q,trade,offset:String(page*PAGE),limit:String(PAGE)}));
      if(id===seq.current){setData(result);if(page>0&&page*PAGE>=result.total)setPage(Math.max(0,Math.ceil(result.total/PAGE)-1));}
    } catch(err){if(id===seq.current){setError(errorText(err));setData(null);}}
    finally{if(id===seq.current)setLoading(false);}
  },[q,trade,page]);
  useEffect(()=>{++seq.current;setLoading(true);const t=window.setTimeout(()=>void load(),250);return()=>{window.clearTimeout(t);++seq.current;};},[load]);
  useEffect(()=>{
    const refresh=()=>{if(!document.hidden)void load();};
    const removed=(event:Event)=>{const id=(event as CustomEvent<string>).detail;setSelected(p=>p?.id===id?null:p);void load();};
    const timer=window.setInterval(refresh,30000);
    window.addEventListener("focus",refresh);
    window.addEventListener("galant-contractor-removed",removed);
    return()=>{window.clearInterval(timer);window.removeEventListener("focus",refresh);window.removeEventListener("galant-contractor-removed",removed);};
  },[load]);
  useEffect(()=>{
    window.dispatchEvent(new CustomEvent("galant-network-chat-draft",{detail:dirty}));
    return()=>{window.dispatchEvent(new CustomEvent("galant-network-chat-draft",{detail:false}));};
  },[dirty]);
  function close(){if(dirty&&!window.confirm("Hay un mensaje sin guardar. ¿Salir?"))return;setSelected(null);setChat(false);setDirty(false);}
  function open(person:Person, mode:boolean){setSelected(person);setChat(mode);setDirty(false);}
  return <section className="nw-directory">
    <div className="nw-directory-heading"><div><h2>{title}</h2><p>Busca por oficio, comuna o nombre y conversa directamente.</p></div>
      <span>{data?.total??"—"} fichas</span></div>
    <div className="nw-directory-filters">
      <label><Search size={18}/><input aria-label="Buscar contratistas" placeholder="Buscar pintor, gasfíter, comuna…" value={q} onChange={e=>{setQ(e.target.value);setPage(0);}}/></label>
      <select aria-label="Filtrar especialidad" value={trade} onChange={e=>{setTrade(e.target.value);setPage(0);}}>
        <option value="">Todas las especialidades</option><option value="__unclassified">Por clasificar</option>
        {[...new Set(specialties)].map(s=><option key={s}>{s}</option>)}
      </select>
      <button type="button" className="nw-btn" onClick={()=>void load()}>Actualizar</button>
    </div>
    {error&&<div role="alert" className="nw-error">{error} <button onClick={()=>void load()}>Reintentar</button></div>}
    {loading&&<p role="status">Actualizando contratistas…</p>}
    {!loading&&!error&&!data?.rows.length&&<p>No hay fichas con estos filtros.</p>}
    <div className="nw-directory-grid">
      {(data?.rows||[]).map(p=><article key={p.id}>
        <div className="nw-directory-name"><span className="nw-directory-icon"><Users size={22}/></span><div><h3>{p.name}</h3><small>{p.company||p.trades.join(" · ")||"Por clasificar"}</small></div></div>
        <div className="nw-directory-trades">{p.trades.map(t=><span key={t}>{t}</span>)}</div>
        <div className="nw-directory-facts"><span><MapPin size={15}/>{p.work_communes.join(", ")||p.work_area||"Comuna por confirmar"}</span><span><Users size={15}/>{p.workers===null?"Dotación por confirmar":p.workers+" personas"}</span><span><BriefcaseBusiness size={15}/>{p.experience||"Experiencia por confirmar"}</span></div>
        <small>Disponibilidad declarada: {p.availability||"Por confirmar"}</small>
        <div className="nw-directory-actions"><button className="nw-btn" onClick={()=>open(p,false)}>Ver ficha</button><button className="nw-btn nw-primary" onClick={()=>open(p,true)}><MessageCircle size={16}/> Conversar</button></div>
      </article>)}
    </div>
    <div className="nw-directory-pagination"><button className="nw-btn" disabled={page===0||loading} onClick={()=>setPage(v=>v-1)}>Anterior</button><span>Página {page+1} de {Math.max(1,Math.ceil((data?.total||0)/PAGE))}</span><button className="nw-btn" disabled={loading||(page+1)*PAGE>=(data?.total||0)} onClick={()=>setPage(v=>v+1)}>Siguiente</button></div>
    {selected&&<Drawer title={selected.name} onClose={close} wide>
      {chat?<RequirementCandidateChat key={selected.id} userId={userId} leadId={selected.id} name={selected.name} contactMissing={!selected.phone&&!selected.email} onDraftDirty={setDirty} onBack={()=>{if(!dirty||window.confirm("Hay un mensaje sin guardar. ¿Volver?")){setChat(false);setDirty(false);}}}/>
      :<div className="nw-directory-profile">
        <h3>Ficha inteligente</h3><p>{selected.summary}</p>
        <dl>{Object.entries({"Oficios":selected.trades.join(", "),"Comunas":selected.work_communes.join(", ")||selected.work_area,"Experiencia":selected.experience,"Dotación":selected.workers,"Disponibilidad declarada":selected.availability,"Teléfono":selected.phone,"Correo":selected.email}).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v===null||v===""?"Por confirmar":v}</dd></div>)}</dl>
        {!!selected.missing.length&&<p>Por confirmar: {selected.missing.join(" · ")}</p>}
        <div className="nw-row nw-wrap"><button className="nw-btn nw-primary" onClick={()=>setChat(true)}><MessageCircle size={16}/> Conversar</button>{selected.phone&&<a className="nw-btn" href={"tel:"+selected.phone}>Llamar</a>}{selected.email&&<a className="nw-btn" href={"mailto:"+selected.email}>Correo</a>}</div>
        {data?.can_delete&&<DeleteContractorProfile key={selected.id} id={selected.id} name={selected.name} onRemoved={()=>{setSelected(null);void load();}}/>}
      </div>}
    </Drawer>}
  </section>;
}
