import {useEffect,useState} from "react";
import {ArrowLeft,ArrowRight,Building2,Plus,Search,Loader2} from "lucide-react";
import {request} from "./api";
import {rutValid} from "./javiera-induction-state";

export type CompanyContext={siteId:string;siteName:string;companyId:string;operationalId:string;name:string;rut:string;mode:"new"|"active"};
type Identity={id:string;name:string;rut:string;source_contractor_id?:string|null};
type Sources={sites:{id:string;name:string}[];companies:Identity[];operational_companies:Identity[]};
const endpoint="/javiera/v166";
const message=(e:unknown)=>e instanceof Error?e.message:String(e);
const normalized=(v:string)=>v.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();

export default function JavieraCompanyPicker({initialSite,mode,onBack,onChoose}:{initialSite:string;mode:"new"|"active";onBack:()=>void;onChoose:(context:CompanyContext)=>void}){
  const [site,setSite]=useState(initialSite);
  const [sources,setSources]=useState<Sources>({sites:[],companies:[],operational_companies:[]});
  const [query,setQuery]=useState("");
  const [name,setName]=useState("");
  const [rut,setRut]=useState("");
  const [loading,setLoading]=useState(true);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    let alive=true;setLoading(true);setError("");setQuery("");
    const q=new URLSearchParams({active_only:String(mode==="active"),...(site?{site_id:site}:{})});
    request<Sources>(endpoint+"/sources?"+q).then(data=>{
      if(!alive)return;
      if(!site&&data.sites.length===1){setSite(data.sites[0].id);return;}
      setSources(data);
    }).catch(e=>{if(alive)setError(message(e))}).finally(()=>{if(alive)setLoading(false)});
    return()=>{alive=false};
  },[site,mode,retry]);
  const list=(mode==="active"?sources.operational_companies:sources.companies.filter(c=>!c.source_contractor_id)).filter(c=>normalized(c.name+" "+c.rut).includes(normalized(query)));
  async function choose(origin:"operational"|"documentary"|"new",item?:Identity){
    if(!site||loading||saving)return;
    if(origin==="new"&&rut.trim()&&!rutValid(rut)){setError("Revisa el RUT de la empresa.");return;}
    setSaving(true);setError("");
    try{
      const result=await request<Identity>(endpoint+"/companies",{method:"POST",body:JSON.stringify({site_id:site,active_only:mode==="active",origin,source_id:item?.id||null,name:origin==="new"?name.trim():"",rut:origin==="new"?rut.trim():"",details:{}})});
      if(mode==="new"&&result.source_contractor_id)throw new Error("Esta ficha está vinculada a una empresa de obra. Selecciona Contratista activo.");
      if(mode==="active"&&(!item||result.source_contractor_id!==item.id))throw new Error("No se pudo verificar la identidad de la empresa activa.");
      onChoose({siteId:site,siteName:sources.sites.find(s=>s.id===site)?.name||"",companyId:result.id,operationalId:mode==="active"?item!.id:"",name:result.name,rut:result.rut,mode});
    }catch(e){setError(message(e))}finally{setSaving(false)}
  }
  return <section className="js-panel jx-picker" aria-busy={loading||saving}>
    <div className="jx-heading"><div><h2>{mode==="active"?"Selecciona un contratista activo":"Identifica al nuevo contratista"}</h2><p>{mode==="active"?"Recuperaremos los datos existentes en la obra.":"Crea o recupera una ficha documental. No modifica el padrón operativo."}</p></div><button disabled={saving} onClick={onBack}><ArrowLeft size={16}/> Volver</button></div>
    {error&&<div className="js-error" role="alert">{error}<button disabled={saving||loading} onClick={()=>setRetry(n=>n+1)}>Reintentar</button></div>}
    <label className="js-form-label">Obra<select aria-label="Obra" value={site} disabled={saving||loading} onChange={e=>setSite(e.target.value)}><option value="">Selecciona una obra</option>{sources.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
    {loading?<div className="jx-skeleton" role="status"><span/><span/><span/><small>Cargando contratistas…</small></div>:site&&<>
      {mode==="new"&&<form onSubmit={e=>{e.preventDefault();void choose("new")}} className="jx-new-form"><div className="js-fields">
        <label className="js-form-label">Razón social<input autoComplete="organization" required minLength={2} maxLength={240} value={name} disabled={saving} onChange={e=>setName(e.target.value)} placeholder="Nombre de la empresa"/></label>
        <label className="js-form-label">RUT de la empresa<input maxLength={14} value={rut} disabled={saving} onChange={e=>setRut(e.target.value)} placeholder="12.345.678-9"/></label>
      </div><button className="primary" disabled={saving||name.trim().length<2} type="submit">{saving?<Loader2 className="jx-spin" size={17}/>:<Plus size={17}/>} Continuar</button></form>}
      {(mode==="active"||sources.companies.some(c=>!c.source_contractor_id))&&<div className="jx-company-list">
        <h3>{mode==="active"?"Empresas activas de la obra":"Fichas documentales existentes"}</h3>
        <label className="jx-search"><Search size={18}/><input type="search" aria-label="Buscar contratista" placeholder="Buscar razón social o RUT" disabled={saving} value={query} onChange={e=>setQuery(e.target.value)}/></label>
        <div className="jx-list">{list.map(c=><button className="jx-company-row" key={c.id} disabled={saving} onClick={()=>void choose(mode==="active"?"operational":"documentary",c)}><span className="jx-avatar"><Building2 size={20}/></span><span><strong>{c.name}</strong><small>{c.rut||"RUT pendiente"}</small></span><ArrowRight size={18}/></button>)}</div>
        {!list.length&&<p className="js-note">No hay empresas que coincidan con la búsqueda.</p>}
      </div>}
    </>}
    {saving&&<p className="jx-inline-busy" role="status"><Loader2 className="jx-spin" size={18}/> Preparando ficha de empresa…</p>}
  </section>;
}
