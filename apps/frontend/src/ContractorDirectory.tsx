import {useCallback, useEffect, useRef, useState} from "react";
import {Search, MessageCircle, Users, MapPin, BriefcaseBusiness, Heart, Map, ArrowRight} from "lucide-react";
import {change, net, type Catalog} from "./networkApi";
import {Drawer, errorText} from "./NetworkUI";
import RequirementCandidateChat from "./RequirementCandidateChat";
import ContractorCommuneMap from "./ContractorCommuneMap";
import DirectoryProfessionalProfile from "./DirectoryProfessionalProfile";
import DeleteContractorProfile from "./DeleteContractorProfile";
import "./requirement-workspace.css";
import "./contractor-directory.css";
type Person = {id:string;name:string;company:string;trades:string[];work_area:string;work_communes:string[];
  workers:number|null;experience:string;availability:string;interest:string;updated_at:string;phone:string;email:string;
  summary:string;missing:string[]; interested?: boolean; is_available?: boolean; same_commune?: boolean;
  evaluation_score?: number | null; essential_completed?: number; essential_total?: number; essential_missing?: string[];
  matched_total?: number; matches?: {id:string;title:string;score:number}[];
  best_affinity?: {compatibility:number; reasons:string[]; missing:string[]} | null;
};
type Directory = {rows:Person[];total:number;can_delete:boolean; trade_counts?: Record<string,number>;
  communes?: Record<string,number>; without_commune?:number; available_count?:number; interested_count?:number; work_area?:string};
const PAGE=24;
export default function ContractorDirectory({userId, specialties, initialQuery = "", initialCommune = "", smart = false, works = [], openRequirement, openMap, openCards}: {
  userId: string; specialties: string[]; initialQuery?: string; initialCommune?: string;
  smart?: boolean; works?: Catalog["sites"]; openRequirement?: (id:string) => void;
  openMap: (query:string, commune:string) => void; openCards:(query:string, commune:string)=>void;
}) {
  const [q,setQ]=useState(initialQuery);
  const [trade,setTrade]=useState("");
  const [site,setSite]=useState("");
  const work = works.find(item => item.id === site) ?? works[0];
  const workId = work?.id ?? "";
  const [commune,setCommune]=useState(initialCommune);
  const [availability,setAvailability]=useState("all");
  const [interested,setInterested]=useState(false);
  const [sort,setSort]=useState("affinity");

  const [savingInterest,setSavingInterest]=useState("");
  const [interestError,setInterestError]=useState("");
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
      const params = new URLSearchParams({q,trade,offset:String(page*PAGE),limit:String(PAGE)});
      Object.entries({smart:"true",site_id:smart ? workId : "",commune,availability_state:availability,interested:String(interested),sort:smart ? sort : "recent"})
        .forEach(([key,value]) => params.set(key,value));
      const result=await net<Directory>("/contractors-directory?"+params);
      if(id===seq.current){setData(result);if(page>0&&page*PAGE>=result.total)setPage(Math.max(0,Math.ceil(result.total/PAGE)-1));}
    } catch(err){if(id===seq.current){setError(errorText(err));setData(null);}}
    finally{if(id===seq.current)setLoading(false);}
  },[q,trade,page,smart,workId,commune,availability,interested,sort]);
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
  async function saveInterest(person: Person) {
    setSavingInterest(person.id);
    setInterestError("");
    try {
      const result = await change<{interested:boolean}>("/contractors-directory/"+person.id+"/interest",
        {site_id:workId, interested:!person.interested},"PUT");
      setSelected(previous => previous?.id === person.id ? {...previous,interested:result.interested} : previous);
      await load();
    } catch (err) { setInterestError(errorText(err)); }
    finally { setSavingInterest(""); }
  }
  function clearFilters() {
    setQ(""); setTrade(""); setCommune(""); setAvailability("all"); setInterested(false); setPage(0);
  }
  return <section className={"nw-directory" + (smart ? " nw-directory-smart" : "")}>
    {smart ? <>
      <div className="nw-directory-heading"><h2>Encuentra contratistas</h2>
        <button type="button" className="nw-btn" onClick={() => openMap(q,commune)}><Map size={16}/> Ver mapa</button>
      </div>
      <section className="nw-smart-filters" aria-label="Buscar contratistas">
        <form className="nw-directory-filters" onSubmit={event => {event.preventDefault(); void load();}}>
          <label><Search size={18}/><input type="search" aria-label="Buscar contratistas"
            placeholder="¿Qué oficio necesitas? Ej. pintor" value={q} onChange={event => {setQ(event.target.value);setPage(0);}}/></label>
          <button type="button" className="nw-btn" onClick={clearFilters}>Limpiar</button>
          <button type="submit" className="nw-btn nw-primary">Buscar <ArrowRight size={16}/></button>
        </form>
        <div className="nw-smart-chips" aria-label="Oficios">
          {Array.from(new Set(["", ...Object.keys(data?.trade_counts ?? {}), trade])).map(value =>
            <button key={value} type="button" className="nw-btn" aria-pressed={trade === value}
              onClick={() => {setTrade(value);setPage(0);}}>{value || "Todos"} <small>{data ? data.trade_counts?.[value] ?? 0 : "—"}</small></button>)}
        </div>
        <div className="nw-smart-chips">
          <button className="nw-btn" type="button" aria-pressed={interested} disabled={!workId}
            onClick={() => {setInterested(!interested);setPage(0);}}><Heart size={15}/> Me interesan ({data?.interested_count ?? "—"})</button>
          <button className="nw-btn" type="button" aria-pressed={availability === "available"}
            onClick={() => {setAvailability(availability === "available" ? "all" : "available");setPage(0);}}>Disponibles</button>
          {data?.work_area && <button className="nw-btn" type="button" aria-pressed={commune === data.work_area}
            onClick={() => {setCommune(commune === data.work_area ? "" : data.work_area ?? "");setPage(0);}}><MapPin size={15}/> En {data.work_area}</button>}
          {commune && commune !== data?.work_area && <button type="button" className="nw-btn" aria-pressed={true} aria-label={"Quitar filtro de comuna: " + commune} onClick={() => {setCommune("");setPage(0);}}><MapPin size={15}/> {commune} · Quitar filtro</button>}
          <details><summary>Más filtros</summary><div className="nw-smart-chips">
            <label>Comuna <select aria-label="Comuna de contratistas" value={commune}
              onChange={event => {setCommune(event.target.value);setPage(0);}}>
              <option value="">Todas las comunas</option>
              {Array.from(new Set([...Object.keys(data?.communes ?? {}), ...(commune ? [commune] : [])])).sort()
                .map(value => <option key={value}>{value}</option>)}
            </select></label>
            <label>Disponibilidad <select value={availability} onChange={event => {
              setAvailability(event.target.value);setPage(0);
            }}><option value="all">Toda disponibilidad</option><option value="available">Disponible declarado</option>
              <option value="future">Desde una fecha futura</option><option value="unknown">Por confirmar</option></select></label>
            {!!works.length && <label>Obra de referencia <select value={workId} onChange={event => {
              setSite(event.target.value);setCommune("");setPage(0);
            }}>{works.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
          </div></details>
        </div>
      </section>
      <div className="nw-smart-results"><div><strong>{data?.total ?? "—"} contratistas</strong>
        <small>{data?.available_count ?? "—"} con disponibilidad declarada</small></div>
        <select aria-label="Ordenar contratistas" value={sort} onChange={event => {setSort(event.target.value);setPage(0);}}>
          <option value="affinity">Mejor afinidad</option><option value="experience">Más experiencia</option>
          <option value="availability">Disponibilidad</option>
          <option value="recent">Actualizados recientemente</option>
        </select>
      </div>
      {interestError && <p role="alert" className="nw-error">{interestError}</p>}
    </> : <>
      <div className="nw-directory-heading"><h2>Contratistas</h2>
        <button type="button" className="nw-btn" onClick={()=>openCards(q,commune)}>Fichas <ArrowRight size={16}/></button>
      </div>
      <div className="nw-directory-filters nw-map-filters">
        <label><Search size={16}/><input aria-label="Buscar contratistas" placeholder="Buscar por oficio o nombre"
          value={q} onChange={e=>{setQ(e.target.value);setPage(0);}}/></label>
        <select aria-label="Filtrar especialidad" value={trade} onChange={e=>{setTrade(e.target.value);setPage(0);}}>
          <option value="">Todos los oficios</option><option value="__unclassified">Por clasificar</option>
          {Array.from(new Set([...specialties,...Object.keys(data?.trade_counts ?? {})])).filter(Boolean).map(value=><option key={value}>{value}</option>)}
        </select>
        <select aria-label="Comuna de contratistas" value={commune} onChange={e=>{setCommune(e.target.value);setPage(0);}}>
          <option value="">Todas las comunas</option>
          {Array.from(new Set([...Object.keys(data?.communes ?? {}),...(commune ? [commune] : [])])).sort().map(value=><option key={value}>{value}</option>)}
        </select>
        <select aria-label="Disponibilidad de contratistas" value={availability}
          onChange={e=>{setAvailability(e.target.value);setPage(0);}}>
          <option value="all">Toda disponibilidad</option><option value="available">Disponible declarado</option>
          <option value="future">Desde una fecha futura</option><option value="unknown">Por confirmar</option>
        </select>
        <button type="button" className="nw-btn" onClick={clearFilters}>Limpiar</button>
      </div>
    </>}
    {error&&<div role="alert" className="nw-error">{error} <button onClick={()=>void load()}>Reintentar</button></div>}
    {loading&&<p className="v1501-refresh-status" role="status">Actualizando contratistas…</p>}
    {!loading&&!error&&!data?.rows.length&&<p>No hay fichas con estos filtros.</p>}
    <div className={smart ? "" : "nw-contractor-map-layout"}>
    {!smart && <ContractorCommuneMap communes={data?.communes ?? {}} selected={commune}
      select={value=>{setCommune(value);setPage(0);}} withoutCommune={data?.without_commune ?? 0}/>}
    <div className={smart ? "nw-directory-grid" : "nw-contractor-map-list"} aria-label={smart ? "Fichas inteligentes" : "Resultados del mapa"}>
      {!smart && <h3>{data?.total ?? "—"} fichas</h3>}
      {(data?.rows||[]).map(p=>smart ? <article key={p.id} className="nw-smart-card">
        <div className="nw-directory-name"><span className="nw-directory-icon"><BriefcaseBusiness size={19}/></span>
          <div><h3>{p.trades[0] || "Por clasificar"}</h3><small>{p.company || p.name}</small></div></div>
        <div className="nw-smart-details"><span className={p.is_available ? "nw-smart-available" : ""}>
          {p.is_available ? "● Disponible declarado" : p.availability || "Disponibilidad por confirmar"}</span>
          {p.same_commune && <small><MapPin size={13}/> Misma comuna</small>}</div>
        <div className="nw-smart-details"><span><strong>{p.best_affinity ? p.best_affinity.compatibility + "%" : "—"}</strong> Afinidad estimada
          <small>{work?.name || "Elige una obra"}{p.matches?.[0] ? " · " + p.matches[0].title : ""}</small></span>
          <small>{p.evaluation_score != null ? "Evaluación " + p.evaluation_score + "/100" : "Por evaluar"}<br/>{p.essential_completed}/{p.essential_total} datos esenciales</small></div>
        <div className="nw-smart-details nw-smart-evidence"><span><Users size={15}/> {p.workers ? p.workers+" personas" : "Dotación por confirmar"}</span>
          <span>{p.experience || "Experiencia por confirmar"}</span></div>
        <div className="nw-smart-details">
          <small>{p.matched_total || 0} solicitudes compatibles</small>
          <button type="button" className="nw-btn nw-smart-heart" aria-pressed={p.interested}
            disabled={!workId || !!savingInterest} onClick={() => void saveInterest(p)}><Heart size={14} fill={p.interested ? "currentColor" : "none"}/> Me interesa</button>
        </div>
        <small><MapPin size={13}/> {p.work_communes.join(", ") || p.work_area || "Comuna por confirmar"}</small>
        <button type="button" className="nw-btn nw-primary nw-smart-open" onClick={() => open(p,false)}>Ver ficha <ArrowRight size={16}/></button>
      </article> : <article key={p.id} className="nw-contractor-map-result">
        <div className="nw-directory-name"><span className="nw-directory-icon"><MapPin size={18}/></span><div>
          <h3>{p.company || p.name}</h3><small>{p.trades.join(" · ") || "Por clasificar"}</small>
          <small>{p.work_communes.join(", ") || p.work_area || "Comuna por confirmar"}</small>
          {p.is_available && <small className="nw-smart-available">Disponible declarado</small>}
        </div></div>
        <button className="nw-btn" onClick={()=>open(p,false)} aria-label="Ver ficha">Ficha <ArrowRight size={15}/></button>
      </article>)}
    </div>
    <div className="nw-directory-pagination"><button className="nw-btn" disabled={page===0||loading} onClick={()=>setPage(v=>v-1)}>Anterior</button><span>Página {page+1} de {Math.max(1,Math.ceil((data?.total||0)/PAGE))}</span><button className="nw-btn" disabled={loading||(page+1)*PAGE>=(data?.total||0)} onClick={()=>setPage(v=>v+1)}>Siguiente</button></div>
    </div>
    {selected&&<Drawer title={selected.name} onClose={close} wide>
      <div className={"nw-directory-dossier" + (chat ? " with-chat" : "")}>
        <div className="nw-directory-dossier-profile">
          <DirectoryProfessionalProfile key={selected.id} leadId={selected.id} trades={selected.trades} summary={selected.summary}
            onSaved={name => { setSelected(previous => previous ? { ...previous, name } : previous); void load(); }} />
          {smart && <section className="nw-smart-filters" aria-label="Afinidad y solicitudes">
            <h3>Afinidad con {work?.name || "la obra"}</h3>
            {selected.best_affinity && <ul>{[...selected.best_affinity.reasons,...selected.best_affinity.missing].map(value => <li key={value}>{value}</li>)}</ul>}
            {!!selected.essential_missing?.length && <p>Datos pendientes · {selected.essential_missing.join(", ")}</p>}
            {selected.matches?.length ? <ul>{selected.matches.map(match => <li key={match.id}>
              <button type="button" className="nw-btn" onClick={() => {
                if (dirty && !window.confirm("Hay un mensaje sin guardar. ¿Salir?")) return;
                setSelected(null);setChat(false);setDirty(false);openRequirement?.(match.id);
              }}>{match.title} · {match.score}%</button></li>)}</ul> : <p>Sin solicitudes compatibles para esta obra.</p>}
          </section>}
          <div className="nw-row nw-wrap nw-directory-dossier-actions">
            {!chat && <button className="nw-btn nw-primary" onClick={()=>setChat(true)}><MessageCircle size={16}/> Conversar</button>}
            {data?.can_delete&&<DeleteContractorProfile key={selected.id} id={selected.id} name={selected.name} onRemoved={()=>{setSelected(null);void load();}}/>}
          </div>
        </div>
        {chat&&<RequirementCandidateChat key={selected.id} userId={userId} leadId={selected.id} name={selected.name}
          contactMissing={!selected.phone&&!selected.email} onDraftDirty={setDirty}
          onBack={()=>{if(!dirty||window.confirm("Hay un mensaje sin guardar. ¿Volver?")){setChat(false);setDirty(false);}}}/>}
      </div>
    </Drawer>}
  </section>;
}
