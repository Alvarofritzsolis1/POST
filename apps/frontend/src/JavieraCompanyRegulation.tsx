import {useEffect,useState} from "react";
import {ArrowLeft,CheckCircle2,FileText} from "lucide-react";
import {request,requestResponse} from "./api";
import {filterContractors,inductionFieldProblem} from "./javiera-induction-state";
import type {InductionContractor,InductionValues} from "./javiera-induction-state";
import {pdfName} from "./javiera-pdf-name";
import type {CompanyContext} from "./JavieraCompanyPicker";
import JavieraPdfViewer,{JavieraLoading} from "./JavieraPdfViewer";

const endpoint="/javiera/studio/contractor-induction";
const fields=[["name","Razón social"],["rut","RUT empresa"],["specialty","Especialidad"],
  ["address","Dirección de la empresa"],["email","Correo electrónico"],["administrator","Organismo administrador Ley 16.744"],["complaint_contact","Persona designada para prevención y recepción de denuncias"]] as const;
type Values=Record<typeof fields[number][0],string>;
type Sources={sites:{id:string;name:string}[];contractors:InductionContractor[]};
const empty=():Values=>({name:"",rut:"",specialty:"",address:"",email:"",administrator:"",complaint_contact:""});
const message=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraCompanyRegulation({siteId,onBack,companyContext}:{siteId:string;onBack:()=>void;companyContext?:CompanyContext}){
  const [site,setSite]=useState(siteId);
  const [sources,setSources]=useState<Sources>({sites:[],contractors:[]});
  const [contractor,setContractor]=useState(companyContext?.operationalId||"");
  const [query,setQuery]=useState("");
  const [values,setValues]=useState<Values>(empty);
  const [otherMeasures,setOtherMeasures]=useState("");
  const [confirmed,setConfirmed]=useState(false);
  const [loading,setLoading]=useState(true);
  const [loadingIdentity,setLoadingIdentity]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [url,setUrl]=useState("");
  const [archived,setArchived]=useState(false);
  const [showPdf,setShowPdf]=useState(false);
  const selected=sources.contractors.find(c=>c.id===contractor)||(companyContext?{id:companyContext.operationalId,name:companyContext.name,rut:companyContext.rut}:undefined);
  const ready=!!site&&confirmed&&otherMeasures.trim().length>=2&&values.administrator.trim()&&values.complaint_contact.trim().length>=2&&fields.every(([key])=>
    key==="administrator"||key==="complaint_contact"||!inductionFieldProblem(key,values[key]));
  useEffect(()=>{
    let active=true;setLoading(true);setError("");setContractor(companyContext?.operationalId||"");setQuery("");setConfirmed(false);setOtherMeasures("");setUrl("");
    request<Sources>(endpoint+"/sources?site_id="+encodeURIComponent(site))
      .then(data=>{if(active)setSources(data)})
      .catch(e=>{if(active)setError(message(e))})
      .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[site]);
  useEffect(()=>{
    let active=true;setValues({...empty(),name:companyContext?.name||"",rut:companyContext?.rut||""});setConfirmed(false);setOtherMeasures("");setUrl("");
    if(!site||(!contractor&&!companyContext?.companyId)){setLoadingIdentity(false);return;}
    setLoadingIdentity(true);setError("");
    request<Partial<InductionValues>&{administrator?:string;complaint_contact?:string}>(endpoint+"/defaults?site_id="+encodeURIComponent(site)+"&contractor_id="+encodeURIComponent(contractor)+"&documentary_company_id="+encodeURIComponent(companyContext?.companyId||""))
      .then(data=>{if(active)setValues({name:data.name||selected?.name||"",rut:data.rut||selected?.rut||"",specialty:data.specialty||"",address:data.address||"",email:data.email||"",administrator:data.administrator||"",complaint_contact:data.complaint_contact||""})})
      .catch(e=>{if(active){setValues({...empty(),name:selected?.name||"",rut:selected?.rut||""});setError(message(e))}})
      .finally(()=>{if(active)setLoadingIdentity(false)});
    return()=>{active=false};
  },[site,contractor,companyContext?.companyId]);
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url]);
  async function generate(){
    if(!ready||busy||loading||loadingIdentity)return;
    setBusy(true);setError("");setUrl("");
    try{
      const response=await requestResponse(endpoint+"/regulation/pdf",{method:"POST",body:JSON.stringify({
        site_id:site,contractor_id:contractor||null,documentary_company_id:companyContext?.companyId||null,...values,other_measures:otherMeasures,fewer_than_ten:confirmed})});
      if(!response.headers.get("content-type")?.includes("application/pdf"))throw new Error("No se recibió el PDF.");
      setArchived(!!response.headers.get("X-Javiera-Issue-Id"));setUrl(URL.createObjectURL(await response.blob()));setShowPdf(true);
    }catch(e){setError(message(e))}
    finally{setBusy(false)}
  }
  return <section className="js-panel js-induction">
    <div className="js-work-head"><h1>Reglamento interno de empresa</h1><button disabled={busy} onClick={onBack}><ArrowLeft size={16}/> Volver</button></div>
    {error&&<div role="alert" className="js-error">{error}</div>}
    <form noValidate onSubmit={e=>{e.preventDefault();void generate()}}>
      <fieldset className="js-fieldset" disabled={busy||loading||loadingIdentity}>
        <label className="js-form-label">Obra<select aria-label="Obra" value={site} disabled={!!companyContext} onChange={e=>setSite(e.target.value)}>
          <option value="">Seleccionar obra</option>{sources.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
        </select></label>
        {!!site&&<>
          {!companyContext&&<>{sources.contractors.length>0&&<label className="js-form-label">Buscar contratista<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Nombre o RUT"/></label>}
          <label className="js-form-label">Contratista<select value={contractor} onChange={e=>{setContractor(e.target.value);setQuery("")}}>
            <option value="">Nuevo contratista</option>{filterContractors(sources.contractors,query,contractor).map(c=><option key={c.id} value={c.id}>{c.name} · {c.rut}</option>)}
          </select></label></>}
          {companyContext&&<p className="js-note">{companyContext.name} · {companyContext.rut||"RUT pendiente"}</p>}
          <div className="js-fields">{fields.map(([key,label])=><label className="js-form-label" key={key}>{label}
            <input value={values[key]} maxLength={key==="rut"?14:key==="complaint_contact"?120:240} type={key==="email"?"email":"text"}
              readOnly={!!selected&&(key==="name"||(key==="rut"&&!!selected.rut))}
              onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));setConfirmed(false);setUrl("")}}/>
          </label>)}</div>
          <label className="js-form-label">Otras medidas de prevención del acoso y violencia<input maxLength={60} aria-invalid={otherMeasures.trim().length<2} value={otherMeasures} placeholder="Ej. Canal confidencial; o Ninguna adicional" onChange={e=>{setOtherMeasures(e.target.value);setUrl("")}}/></label>
          <label className="js-checkbox"><input type="checkbox" checked={confirmed} onChange={e=>{setConfirmed(e.target.checked);setUrl("")}}/>
            Confirmo que la empresa tiene menos de diez trabajadores y que este reglamento y la persona designada le corresponden.</label>
          <div className="js-actions"><button className="primary" disabled={!ready} type="submit"><FileText size={16}/> Generar reglamento completo</button></div>
        </>}
      </fieldset>
    </form>
    {(loading||loadingIdentity)&&<p role="status">Cargando datos…</p>}
    {busy&&<div className="jx-generation-overlay"><JavieraLoading title="Generando reglamento interno"/></div>}
    {url&&<section className="jx-result"><CheckCircle2 size={22}/><div><strong>{archived?"Reglamento emitido":"Reglamento generado"}</strong><small>{values.name}{archived?" · Guardado en documentos emitidos":""}</small></div><button className="primary" onClick={()=>setShowPdf(true)}>Ver PDF</button><button onClick={()=>setUrl("")}>Editar datos</button></section>}
    {url&&showPdf&&<JavieraPdfViewer issued={archived} url={url} title={"Reglamento interno de empresa · "+values.name} filename={pdfName("Reglamento interno",values.name)} onClose={()=>setShowPdf(false)}/>}
  </section>
}
