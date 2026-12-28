import {useEffect, useState} from "react";
import {ArrowLeft, FileText, Download, Eye} from "lucide-react";
import {request, requestResponse} from "./api";

const endpoint="/javiera/studio/contractor-induction";
const fields=[
  ["name","Razón social","text"],["rut","RUT empresa","text"],
  ["representative_name","Nombre del representante legal","text"],
  ["representative_rut","RUT del representante legal","text"],
  ["address","Dirección de la empresa","text"],["email","Correo electrónico","email"],
  ["phone","Teléfono","tel"],["specialty","Especialidad","text"],
] as const;
type Field=typeof fields[number][0];
type Values=Record<Field,string>;
type Defaults=Values & {contract_start_date?:string;special_representative?:"same"|"different"|"manual";special_name?:string;special_rut?:string};
const empty=():Values=>({name:"",rut:"",representative_name:"",representative_rut:"",
  address:"",email:"",phone:"",specialty:""});
type Sources={sites:{id:string;name:string}[];site_address:string;induction_issue?:string;site_context?:{principal_company?:string;principal_rut?:string};
  contractors:{id:string;name:string;rut:string}[]};
const blankSources:Sources={sites:[],site_address:"",contractors:[]};
const message=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraContractorInduction({siteId,onBack}:{siteId:string;onBack:()=>void}){
  const [site,setSite]=useState(siteId);
  const [sources,setSources]=useState<Sources>(blankSources);
  const [contractor,setContractor]=useState("");
  const [values,setValues]=useState<Values>(empty);
  const [recovered,setRecovered]=useState<Values>(empty);
  const [showAll,setShowAll]=useState(false);
  const [loading,setLoading]=useState(true);
  const [loadingContractor,setLoadingContractor]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [url,setUrl]=useState("");
  const [contractStart,setContractStart]=useState("");
  const [specialMode,setSpecialMode]=useState<""|"same"|"different"|"manual">("");
  const [specialName,setSpecialName]=useState("");
  const [specialRut,setSpecialRut]=useState("");
  const [regulationOpen,setRegulationOpen]=useState(false);
  const [regulationAdministrator,setRegulationAdministrator]=useState("");
  const [regulationConfirmed,setRegulationConfirmed]=useState(false);
  const [regulationUrl,setRegulationUrl]=useState("");
  const regulationComplete=!!site&&[values.name,values.rut,values.specialty,values.address,values.email].every(v=>v.trim());
  const specialComplete=!!specialMode&&(specialMode!=="different"||!!(specialName.trim()&&specialRut.trim()));
  const selected=sources.contractors.find(c=>c.id===contractor);
  const currentSite=sources.sites.find(s=>s.id===site);
  const complete=fields.every(([key])=>values[key].trim());
  const visible=fields.filter(([key])=>!contractor||showAll||!recovered[key].trim());

  useEffect(()=>{
    let active=true;
    setLoading(true);setSources(old=>({...blankSources,sites:old.sites}));setContractor("");setValues(empty());setUrl("");setError("");
    request<Sources>(endpoint+"/sources?site_id="+encodeURIComponent(site))
      .then(data=>{if(active)setSources(data)})
      .catch(e=>{if(active)setError(message(e))})
      .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[site]);
  useEffect(()=>{
    let active=true;
    setValues(empty());setRecovered(empty());setShowAll(false);setUrl("");setSpecialMode("");setSpecialName("");setSpecialRut("");setContractStart("");setRegulationOpen(false);setRegulationAdministrator("");setRegulationConfirmed(false);setRegulationUrl("");
    if(!site||!contractor){setLoadingContractor(false);return}
    setLoadingContractor(true);setError("");
    request<Defaults>(endpoint+"/defaults?site_id="+encodeURIComponent(site)+"&contractor_id="+encodeURIComponent(contractor))
      .then(data=>{if(active){
        const known=empty();for(const [key] of fields)known[key]=data[key]||"";
        setValues(known);setRecovered(known);
        setContractStart(data.contract_start_date||"");
        if(data.special_representative){setSpecialMode(data.special_representative);setSpecialName(data.special_name||"");setSpecialRut(data.special_rut||"")}
      }})
      .catch(e=>{if(active)setError(message(e))})
      .finally(()=>{if(active)setLoadingContractor(false)});
    return()=>{active=false};
  },[site,contractor]);
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url]);

  useEffect(()=>()=>{if(regulationUrl)URL.revokeObjectURL(regulationUrl)},[regulationUrl]);
  useEffect(()=>{setRegulationUrl("")},[values,regulationAdministrator,regulationConfirmed]);
  async function generateRegulation(){
    if(!regulationComplete||!regulationAdministrator.trim()||!regulationConfirmed||busy||loading||loadingContractor)return;
    setBusy(true);setError("");setRegulationUrl("");
    try{
      const {name,rut,specialty,address,email}=values;
      const response=await requestResponse(endpoint+"/regulation/pdf",{method:"POST",
        body:JSON.stringify({site_id:site,contractor_id:contractor||null,name,rut,specialty,address,email,
          administrator:regulationAdministrator,fewer_than_ten:regulationConfirmed})});
      if(!response.headers.get("Content-Type")?.includes("application/pdf"))throw new Error("No se recibió el reglamento PDF.");
      setRegulationUrl(URL.createObjectURL(await response.blob()));
    }catch(e){setError(message(e))}
    finally{setBusy(false)}
  }

  async function generate(){
    if(!site||!sources.site_address||sources.induction_issue||!complete||!specialComplete||loading||loadingContractor||busy)return;
    setBusy(true);setError("");setUrl("");
    try{
      const response=await requestResponse(endpoint+"/pdf",{method:"POST",
        body:JSON.stringify({site_id:site,contractor_id:contractor||null,...values,contract_start_date:contractStart||null,special_representative:specialMode,
          special_name:specialMode==="different"?specialName:"",special_rut:specialMode==="different"?specialRut:""})});
      if(!response.headers.get("Content-Type")?.includes("application/pdf"))throw new Error("No se recibió un PDF.");
      setUrl(URL.createObjectURL(await response.blob()));
    }catch(e){setError(message(e))}
    finally{setBusy(false)}
  }

  return <section className="js-panel">
    <div className="js-actions"><button disabled={busy} type="button" onClick={onBack}><ArrowLeft size={16}/> Volver</button></div>
    <h1>Inducción de empresa contratista</h1>
    <p>Formato 2026 · 13 páginas</p>
    {error&&<div role="alert" className="js-error">{error}</div>}
    <form onSubmit={e=>{e.preventDefault();void generate()}}>
      <fieldset disabled={busy} style={{border:0,padding:0,margin:0,minWidth:0}}>
        <label className="js-form-label">Obra
          <select aria-label="Obra" required value={site} disabled={loading}
            onChange={e=>setSite(e.target.value)}>
            <option value="">Seleccionar obra</option>
            {sources.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
        {site&&currentSite&&<><p className="js-note">{sources.site_address?
          "Dirección de obra: "+sources.site_address:"Falta la dirección de la obra. Guárdala una sola vez en Configuración de JAVIERA → Obras disponibles."}</p>
          {sources.site_address&&sources.induction_issue&&<p role="alert" className="js-error">{sources.induction_issue}</p>}
          {sources.site_context?.principal_company&&<p className="js-note">Mandante configurado: {sources.site_context.principal_company}{sources.site_context.principal_rut?" · "+sources.site_context.principal_rut:""}</p>}
          <label className="js-form-label">Contratista
            <select aria-label="Contratista" disabled={loading} value={contractor} onChange={e=>setContractor(e.target.value)}>
              <option value="">Nuevo contratista</option>
              {sources.contractors.map(c=><option key={c.id} value={c.id}>{c.name} · {c.rut}</option>)}
            </select>
          </label>
          {contractor&&!loadingContractor&&<div className="js-note">
            {fields.filter(([key])=>recovered[key].trim()).length} datos recuperados automáticamente.{" "}
            <button type="button" onClick={()=>setShowAll(v=>!v)}>{showAll?"Mostrar solo faltantes":"Ver datos completos"}</button>
          </div>}
          <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(min(100%, 230px),1fr))",gap:12}}>
            {visible.map(([key,label,type])=><label className="js-form-label" key={key}>
              {label}<input aria-label={label} required type={type} value={values[key]} maxLength={key.includes("rut")?14:key==="phone"?35:key==="name"||key==="address"?240:180}
                disabled={loading||loadingContractor}
                readOnly={!!selected&&(key==="name"||(key==="rut"&&!!selected.rut))}
                onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));setUrl("")}}/>
            </label>)}
          </div>
          {loadingContractor&&<p role="status">Recuperando datos registrados…</p>}
          <label className="js-form-label">Fecha real de inicio en la obra
            <input aria-label="Fecha real de inicio en la obra" type="date" value={contractStart} onChange={e=>{setContractStart(e.target.value);setUrl("")}}/>
            <small>Si no está confirmada, queda editable en el PDF. No se utiliza la fecha de generación como inicio.</small>
          </label>
          <label className="js-form-label">Representante especial designado
            <select aria-label="Representante especial designado" required value={specialMode}
              onChange={e=>{setSpecialMode(e.target.value as ""|"same"|"different"|"manual");setUrl("")}}>
              <option value="">Seleccionar designación</option>
              <option value="same">Mismo representante legal</option>
              <option value="different">Otra persona designada</option>
              <option value="manual">Por definir (completar manualmente)</option>
            </select>
          </label>
          {specialMode==="different"&&<div className="js-fields">
            <label className="js-form-label">Nombre del representante especial<input required maxLength={180} value={specialName} onChange={e=>{setSpecialName(e.target.value);setUrl("")}}/></label>
            <label className="js-form-label">RUT del representante especial<input required maxLength={14} value={specialRut} onChange={e=>{setSpecialRut(e.target.value);setUrl("")}}/></label>
          </div>}
          <p className="js-note">Los datos conocidos se imprimen en las 13 páginas; las fechas de recepción corresponden a hoy en Chile. Las firmas son manuales. Se dejan manuales el procedimiento PTS, las firmas, las respuestas, el puntaje, la mutualidad, el número de trabajadores y los datos de planificación aún no definidos.</p>
          <div className="js-actions"><button type="submit" disabled={!sources.site_address||!!sources.induction_issue||!complete||!specialComplete||loading||loadingContractor||busy}>
            <FileText size={16}/>{busy?"Generando PDF…":"Generar inducción"}</button></div>
        </>}
      </fieldset>
    </form>
    {site&&currentSite&&<div className="js-panel" style={{marginTop:16}}>
      <div className="js-work-head"><div><h2>Reglamento interno de higiene y seguridad</h2>
        <small>Documento completo · 109 páginas · para empresas con menos de 10 trabajadores</small></div>
        <button type="button" disabled={busy||loading||loadingContractor} onClick={()=>setRegulationOpen(v=>!v)}>{regulationOpen?"Cerrar":"Preparar reglamento"}</button>
      </div>
      {regulationOpen&&<fieldset className="js-fieldset" disabled={busy||loading||loadingContractor}>
        {!regulationComplete&&<p className="js-note">Completa razón social, RUT, especialidad, dirección y correo en los datos de empresa.</p>}
        <label className="js-form-label">Organismo administrador Ley 16.744
          <input value={regulationAdministrator} maxLength={240} onChange={e=>setRegulationAdministrator(e.target.value)}/></label>
        <label className="js-checkbox"><input type="checkbox" checked={regulationConfirmed} onChange={e=>setRegulationConfirmed(e.target.checked)}/>
          Confirmo que la empresa tiene menos de diez trabajadores y que este reglamento le corresponde.</label>
        <button type="button" className="primary" disabled={!regulationComplete||!regulationAdministrator.trim()||!regulationConfirmed} onClick={()=>void generateRegulation()}>
          <FileText size={16}/> Generar reglamento completo</button>
        {regulationUrl&&<div className="js-actions" role="status">
          <a href={regulationUrl} target="_blank" rel="noopener noreferrer"><Eye size={16}/> Ver reglamento / imprimir</a>
          <a href={regulationUrl} download="Reglamento_Interno.pdf"><Download size={16}/> Descargar reglamento completo</a>
        </div>}
        <p className="js-note">La generación no acredita entrega, firma ni aprobación del reglamento.</p>
      </fieldset>}
    </div>}
    {url&&<div role="status" className="js-success">PDF generado. <div className="js-actions">
      <a href={url} target="_blank" rel="noopener noreferrer"><Eye size={16}/> Ver PDF / imprimir</a>
      <a href={url} download="JAVIERA-Induccion-Contratista-2026.pdf"><Download size={16}/> Descargar PDF</a>
    </div></div>}
  </section>;
}

