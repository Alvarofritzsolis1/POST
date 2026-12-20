import {useEffect,useState} from "react";
import {request} from "./api";

type Identity={id:string;name:string;rut:string;origin:"operational"|"documentary"};
type Sources={sites:{id:string;name:string}[];companies:Identity[];operational_companies:Identity[];people:Identity[];operational_people:Identity[]};
type Dossier={id:string;company_name:string;person_name:string|null;site_name:string;shared?:{role?:string}};
const path="/javiera/v166";
const empty:Sources={sites:[],companies:[],operational_companies:[],people:[],operational_people:[]};
const post=<T,>(endpoint:string,data:unknown)=>request<T>(path+endpoint,{method:"POST",body:JSON.stringify(data)});
const err=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraStudioNewDossier({selected,needsRole,onOpen,onCancel}:{selected:string[];needsRole:boolean;onOpen:(d:Dossier)=>void;onCancel:()=>void}){
  const [sources,setSources]=useState(empty);
  const [site,setSite]=useState("");
  const [companyChoice,setCompanyChoice]=useState("");
  const [companyName,setCompanyName]=useState("");
  const [companyRut,setCompanyRut]=useState("");
  const [company,setCompany]=useState<Identity|null>(null);
  const [people,setPeople]=useState<Identity[]>([]);
  const [personChoice,setPersonChoice]=useState("");
  const [personName,setPersonName]=useState("");
  const [personRut,setPersonRut]=useState("");
  const [role,setRole]=useState("");
  const [relationship,setRelationship]=useState("contractor");
  const [parent,setParent]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const declaration=selected.includes("sworn_declaration");
  useEffect(()=>{let active=true;setBusy(true);setError("");request<Sources>(path+"/sources"+(site?"?site_id="+encodeURIComponent(site):"")).then(d=>{if(active)setSources(d)}).catch(e=>{if(active)setError(err(e))}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[site]);
  const resetCompany=()=>{setCompany(null);setCompanyChoice("");setCompanyName("");setCompanyRut("");setPeople([]);setPersonChoice("");setPersonName("");setPersonRut("")};
  const saveCompany=async()=>{
    if(!site||!companyChoice||busy)return;
    setBusy(true);setError("");
    try{
      const [origin,id]=companyChoice.split(":");
      const saved=await post<Identity>("/companies",{site_id:site,origin,source_id:id||null,name:companyName,rut:companyRut,details:{}});
      const list=await request<Sources>(path+"/sources?site_id="+encodeURIComponent(site)+"&company_id="+encodeURIComponent(saved.id));
      setPeople([...list.people,...list.operational_people]);setCompany(saved);
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  const finish=async()=>{
    if(!company||busy||(!declaration&&!personChoice))return;
    setBusy(true);setError("");
    try{
      let person:Identity|null=null;
      if(!declaration){
        const [origin,id]=personChoice.split(":");
        person=await post<Identity>("/people",{company_id:company.id,origin,source_id:id||null,name:personName,rut:personRut,details:{}});
      }
      const q=new URLSearchParams({site_id:site,company_id:company.id});
      if(person)q.set("person_id",person.id);
      const existing=await request<{found:boolean;dossier:Dossier|null}>(path+"/dossiers/lookup?"+q);
      if(existing.found&&existing.dossier){onOpen(existing.dossier);return}
      const created=await post<Dossier>("/dossiers",{site_id:site,company_id:company.id,person_id:person?.id||null,relationship,
        parent_name:relationship==="subcontractor"?parent:null,selected_codes:selected,shared:role.trim()?{role:role.trim()}:{},document_data:{}});
      onOpen(created);
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  return <div className="js-panel" style={{marginTop:12}}>
    <div className="js-work-head"><div><h2>Nuevo expediente documental</h2><p>No da de alta empresas ni trabajadores en la dotación operativa.</p></div><button disabled={busy} onClick={onCancel}>Cancelar</button></div>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {!company?<><div className="js-fields">
      <label className="js-form-label">Obra<select disabled={busy} value={site} onChange={e=>{setSite(e.target.value);resetCompany()}}><option value="">Seleccionar obra</option>{sources.sites.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      {site&&<label className="js-form-label">Empresa<select disabled={busy} value={companyChoice} onChange={e=>setCompanyChoice(e.target.value)}><option value="">Seleccionar contratista</option>{sources.companies.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · ficha documental</option>)}{sources.operational_companies.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · existente en obra</option>)}<option value="new">+ Nueva empresa</option></select></label>}
      {companyChoice==="new"&&<><label className="js-form-label">Razón social<input value={companyName} onChange={e=>setCompanyName(e.target.value)} placeholder="Nombre de empresa"/></label><label className="js-form-label">RUT empresa (si falta, se marcará después)<input value={companyRut} onChange={e=>setCompanyRut(e.target.value)}/></label></>}
    </div><button className="primary" disabled={busy||!site||!companyChoice||(companyChoice==="new"&&companyName.trim().length<2)} onClick={()=>void saveCompany()}>Continuar con empresa</button></>:<>
    <div className="js-info">Empresa: <strong>{company.name}</strong> <button disabled={busy} onClick={resetCompany}>Cambiar</button></div>
    <div className="js-fields">{!declaration&&<>
      <label className="js-form-label">Trabajador<select disabled={busy} value={personChoice} onChange={e=>setPersonChoice(e.target.value)}><option value="">Seleccionar trabajador</option>{people.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · {x.rut||"sin RUT"} · {x.origin==="documentary"?"documental":"obra"}</option>)}<option value="new">+ Nuevo trabajador</option></select></label>
      {personChoice==="new"&&<><label className="js-form-label">Nombre completo<input value={personName} onChange={e=>setPersonName(e.target.value)}/></label><label className="js-form-label">RUT trabajador<input value={personRut} onChange={e=>setPersonRut(e.target.value)}/></label></>}
      {needsRole&&<label className="js-form-label">Cargo<input value={role} onChange={e=>setRole(e.target.value)} placeholder="Ej. Carpintero"/></label>}
    </>}
      <label className="js-form-label">Relación contractual<select value={relationship} onChange={e=>setRelationship(e.target.value)}><option value="contractor">Contratista</option><option value="subcontractor">Subcontratista</option></select></label>
      {relationship==="subcontractor"&&<label className="js-form-label">Contratista principal<input value={parent} onChange={e=>setParent(e.target.value)}/></label>}
    </div><button className="primary" disabled={busy||(!declaration&&(!personChoice||(personChoice==="new"&&personName.trim().length<2)))||(relationship==="subcontractor"&&!parent.trim())} onClick={()=>void finish()}>Abrir expediente</button></>}
  </div>
}
