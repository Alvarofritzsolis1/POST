import {useEffect,useId,useState} from "react";
import {request} from "./api";

type Identity={id:string;name:string;rut:string;origin:"operational"|"documentary"};
type Sources={sites:{id:string;name:string}[];companies:Identity[];operational_companies:Identity[];people:Identity[];operational_people:Identity[]};
type Dossier={id:string;company_name:string;person_name:string|null;site_name:string;shared?:{role?:string}};
const path="/javiera/v166";
const empty:Sources={sites:[],companies:[],operational_companies:[],people:[],operational_people:[]};
const post=<T,>(endpoint:string,data:unknown)=>request<T>(path+endpoint,{method:"POST",body:JSON.stringify(data)});
const err=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraStudioNewDossier({selected,needsRole,onOpen,onCancel,initialSite,newWorker}:{initialSite:string;newWorker:boolean;selected:string[];needsRole:boolean;onOpen:(d:Dossier)=>void;onCancel:()=>void}){
  const formId=useId();
  const [sources,setSources]=useState(empty);
  const [site,setSite]=useState(initialSite);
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
  const [parentRut,setParentRut]=useState("");
  const [principal,setPrincipal]=useState("");
  const [principalRut,setPrincipalRut]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [sourceReady,setSourceReady]=useState(false);
  const [retry,setRetry]=useState(0);
  const dirty=!!(companyChoice||personChoice||role||parent||principal||principalRut||parentRut);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  const declaration=selected.includes("sworn_declaration");
  useEffect(()=>{let active=true;setBusy(true);setSourceReady(false);setError("");request<Sources>(path+"/sources"+(site?"?site_id="+encodeURIComponent(site):"")).then(d=>{if(active){if(!site&&d.sites.length===1){setSite(d.sites[0].id);return}
      setSources(d);setSourceReady(true)}}).catch(e=>{if(active)setError(err(e))}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[site,retry]);
  const resetCompany=()=>{setRole("");setRelationship("contractor");setParent("");setParentRut("");setPrincipal("");setPrincipalRut("");setError("");setCompany(null);setCompanyChoice("");setCompanyName("");setCompanyRut("");setPeople([]);setPersonChoice("");setPersonName("");setPersonRut("")};
  const saveCompany=async(choice=companyChoice)=>{
    if(!sourceReady||!site||!choice||busy)return;
    setBusy(true);setError("");
    try{
      const [origin,id]=choice.split(":");
      const saved=await post<Identity>("/companies",{site_id:site,origin,source_id:id||null,name:origin==="new"?companyName.trim():"",rut:origin==="new"?companyRut.trim():"",details:{}});
      const list=await request<Sources>(path+"/sources?site_id="+encodeURIComponent(site)+"&company_id="+encodeURIComponent(saved.id));
      setPeople([...list.people,...list.operational_people]);setCompany(saved);if(!declaration&&newWorker)setPersonChoice("new");
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  const finish=async()=>{
    if(!company||busy||(!declaration&&!personChoice))return;
    setBusy(true);setError("");
    try{
      let person:Identity|null=null;
      if(!declaration){
        const [origin,id]=personChoice.split(":");
        person=await post<Identity>("/people",{company_id:company.id,origin,source_id:id||null,name:origin==="new"?personName.trim():"",rut:origin==="new"?personRut.trim():"",details:{}});
      }
      const q=new URLSearchParams({site_id:site,company_id:company.id});
      if(person)q.set("person_id",person.id);
      const existing=await request<{found:boolean;dossier:Dossier|null}>(path+"/dossiers/lookup?"+q);
      if(existing.found&&existing.dossier){
        const d=existing.dossier;
        const info=[d.site_name,d.company_name,d.person_name,d.shared?.role].filter(Boolean).join(" · ");
        if(window.confirm("Ya existe un expediente para "+info+". ¿Abrirlo con sus datos guardados? Los cambios de esta pantalla no se aplicarán."))onOpen(d);
        return;
      }
      const created=await post<Dossier>("/dossiers",{site_id:site,company_id:company.id,person_id:person?.id||null,relationship,
        parent_name:relationship==="subcontractor"?parent.trim():null,selected_codes:selected,
        shared:{role:role.trim(),extra:{principal_company:principal.trim(),principal_rut:principalRut.trim(),
          ...(relationship==="subcontractor"?{direct_contractor_rut:parentRut.trim()}:{})}},document_data:{}});
      onOpen(created);
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  return <div className="js-panel" style={{marginTop:12}}>
    <div className="js-work-head"><div><h2>{declaration?"Datos de la empresa":!company?"¿En qué empresa trabaja?":"¿Quién es el trabajador?"}</h2><p>Estos datos se usan solo para preparar los documentos.</p></div><button disabled={busy} onClick={()=>{if(!dirty||window.confirm("¿Salir del alta y descartar los cambios pendientes? Las fichas ya creadas se conservarán."))onCancel()}}>Cancelar</button></div>
    {error&&<div className="js-error" role="alert">{error}</div>}
    {!sourceReady&&!busy&&<button onClick={()=>setRetry(n=>n+1)}>Volver a cargar las opciones</button>}
    <fieldset className="js-fieldset" disabled={busy||!sourceReady} aria-busy={busy}>
    {!company?<><div className="js-fields">
      <div className="js-form-label">
        <label htmlFor={formId+"-site"}>Obra</label>
        <select id={formId+"-site"} disabled={busy} value={site} onChange={e=>{if(companyChoice&&!window.confirm("¿Cambiar de obra y borrar la selección de empresa?"))return;setSite(e.target.value);setSourceReady(false);resetCompany()}}>
          <option value="">Seleccionar obra</option>
          {sources.sites.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}
        </select>
      </div>
      {site&&sourceReady&&<div className="js-form-label">
        <label htmlFor={formId+"-company"}>Empresa</label>
        <select id={formId+"-company"} disabled={busy} value={companyChoice} onChange={e=>{
          const next=e.target.value;setCompanyChoice(next);
          if(next&&next!=="new")void saveCompany(next);
        }}>
          <option value="">Seleccionar contratista</option>
          {sources.companies.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · ficha documental</option>)}
          {sources.operational_companies.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · existente en obra</option>)}
          <option value="new">+ Nueva empresa</option>
        </select>
      </div>}
      {companyChoice==="new"&&<><label className="js-form-label">Razón social<input value={companyName} onChange={e=>setCompanyName(e.target.value)} placeholder="Nombre de empresa"/></label><label className="js-form-label">RUT empresa (si falta, se marcará después)<input value={companyRut} onChange={e=>setCompanyRut(e.target.value)}/></label></>}
    </div>{companyChoice&&<button className="primary" disabled={busy||!site||!companyChoice||(companyChoice==="new"&&companyName.trim().length<2)} onClick={()=>void saveCompany()}>{companyChoice==="new"?"Guardar empresa":"Continuar"}</button>}</>:<>
    <div className="js-info"><strong>{sources.sites.find(s=>s.id===site)?.name} · {company.name}</strong> <button disabled={busy} onClick={()=>{if(!(personChoice||role||parent)||window.confirm("¿Cambiar de empresa y descartar los datos pendientes del trabajador?"))resetCompany()}}>Cambiar</button></div>
    <div className="js-fields">{!declaration&&<>
      {personChoice!=="new"?<div className="js-form-label">
        <label htmlFor={formId+"-person"}>Trabajador</label>
        <select id={formId+"-person"} disabled={busy} value={personChoice} onChange={e=>{setPersonChoice(e.target.value);setRole("")}}>
          <option value="">Seleccionar trabajador</option>
          {people.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · {x.rut||"sin RUT"} · {x.origin==="documentary"?"documental":"obra"}</option>)}
          <option value="new">+ Nuevo trabajador</option>
        </select>
      </div>:people.length>0&&<button type="button" onClick={()=>setPersonChoice("")}>Elegir trabajador registrado</button>}
      {personChoice==="new"&&<><label className="js-form-label">Nombre completo<input value={personName} onChange={e=>setPersonName(e.target.value)}/></label><label className="js-form-label">RUT trabajador<input value={personRut} onChange={e=>setPersonRut(e.target.value)}/></label></>}
    </>}
      {needsRole&&<label className="js-form-label">{declaration?"Cargo del formato (opcional)":"Cargo"}<input maxLength={160} value={role} onChange={e=>setRole(e.target.value)} placeholder="Ej. Carpintero"/></label>}
    </div>
    <details open={relationship==="subcontractor"||undefined}>
      <summary>{relationship==="contractor"?"Contratista":"Subcontratista"} · Cambiar relación o indicar mandante</summary>
      <div className="js-fields">
      <div className="js-form-label">
        <label htmlFor={formId+"-relationship"}>Relación contractual</label>
        <select id={formId+"-relationship"} value={relationship} onChange={e=>setRelationship(e.target.value)}>
          <option value="contractor">Contratista</option>
          <option value="subcontractor">Subcontratista</option>
        </select>
      </div>
      <label className="js-form-label">Empresa principal (mandante)<input value={principal} onChange={e=>setPrincipal(e.target.value)}/></label>
      <label className="js-form-label">RUT de la empresa principal<input value={principalRut} onChange={e=>setPrincipalRut(e.target.value)}/></label>
      {relationship==="subcontractor"&&<>
        <label className="js-form-label">Contratista que encarga la subcontrata<input value={parent} onChange={e=>setParent(e.target.value)}/></label>
        <label className="js-form-label">RUT de ese contratista<input value={parentRut} onChange={e=>setParentRut(e.target.value)}/></label>
      </>}
    </div></details><button className="primary" disabled={busy||(!declaration&&(!personChoice||(personChoice==="new"&&personName.trim().length<2)))||(relationship==="subcontractor"&&!parent.trim())} onClick={()=>void finish()}>Preparar documentos</button></>}
    </fieldset>
  </div>
}
