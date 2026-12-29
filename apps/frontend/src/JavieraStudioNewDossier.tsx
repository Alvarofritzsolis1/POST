import {useEffect,useId,useState} from "react";
import {request} from "./api";
import type {CompanyContext} from "./JavieraCompanyPicker";

type Identity={id:string;name:string;rut:string;role?:string;origin:"operational"|"documentary"};
type Sources={sites:{id:string;name:string}[];site_context?:{site_address?:string;principal_company?:string;principal_rut?:string};companies:Identity[];operational_companies:Identity[];people:Identity[];operational_people:Identity[]};
type Dossier={id:string;revision:number;company_name:string;person_name:string|null;site_name:string;shared?:{role?:string}};
const path="/javiera/v166";
const empty:Sources={sites:[],companies:[],operational_companies:[],people:[],operational_people:[]};
const post=<T,>(endpoint:string,data:unknown)=>request<T>(path+endpoint,{method:"POST",body:JSON.stringify(data)});
const err=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraStudioNewDossier({selected,needsRole,roles,onOpen,onCancel,initialSite,newWorker,companyContext}:{initialSite:string;newWorker:boolean;companyContext?:CompanyContext;selected:string[];needsRole:boolean;roles:string[];onOpen:(d:Dossier,role:string)=>void;onCancel:()=>void}){
  const formId=useId();
  const [sources,setSources]=useState(empty);
  const [site,setSite]=useState(initialSite);
  const [companyChoice,setCompanyChoice]=useState("");
  const [companyName,setCompanyName]=useState("");
  const [companyRut,setCompanyRut]=useState("");
  const [company,setCompany]=useState<Identity|null>(()=>companyContext?{id:companyContext.companyId,name:companyContext.name,rut:companyContext.rut,origin:"documentary"}:null);
  const [people,setPeople]=useState<Identity[]>([]);
  const [personChoice,setPersonChoice]=useState(companyContext&&newWorker&&!selected.includes("sworn_declaration")?"new":"");
  const [personName,setPersonName]=useState("");
  const [personRut,setPersonRut]=useState("");
  const [role,setRole]=useState("");
  const [roleSearch,setRoleSearch]=useState("");
  const [companySearch,setCompanySearch]=useState("");
  const [personSearch,setPersonSearch]=useState("");
  const registered=!newWorker;
  const match=(value:string,query:string)=>value.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().includes(query.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim());
  const roleMatches=(value:string)=>roles.find(r=>match(r,value)&&match(value,r))||"";
  const roleRequired=selected.includes("irl")||selected.includes("pts");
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
  const siteContext=sources.site_context||{};
  useEffect(()=>{let active=true;setBusy(true);setSourceReady(false);setError("");request<Sources>(path+"/sources?active_only="+registered+(site?"&site_id="+encodeURIComponent(site):"")+(companyContext?"&company_id="+encodeURIComponent(companyContext.companyId):"")).then(d=>{if(active){if(!site&&d.sites.length===1){setSite(d.sites[0].id);return}
      setSources(d);if(companyContext)setPeople(registered?d.operational_people:[...d.operational_people,...d.people]);setSourceReady(true)}}).catch(e=>{if(active)setError(err(e))}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[site,retry,registered,companyContext]);
  const resetCompany=()=>{setRole("");setRoleSearch("");setCompanySearch("");setPersonSearch("");setRelationship("contractor");setParent("");setParentRut("");setPrincipal("");setPrincipalRut("");setError("");setCompany(null);setCompanyChoice("");setCompanyName("");setCompanyRut("");setPeople([]);setPersonChoice("");setPersonName("");setPersonRut("")};
  const saveCompany=async(choice=companyChoice)=>{
    if(!sourceReady||!site||!choice||busy)return;
    setBusy(true);setError("");
    try{
      const [origin,id]=choice.split(":");
      const saved=await post<Identity>("/companies",{site_id:site,active_only:registered,origin,source_id:id||null,name:origin==="new"?companyName.trim():"",rut:origin==="new"?companyRut.trim():"",details:{}});
      const list=await request<Sources>(path+"/sources?site_id="+encodeURIComponent(site)+"&company_id="+encodeURIComponent(saved.id)+"&active_only="+registered);
      setPeople(registered?list.operational_people:[...list.operational_people,...list.people]);setCompany(saved);if(!declaration&&newWorker)setPersonChoice("new");
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  const finish=async()=>{
    if(!company||busy||(!declaration&&!personChoice)||(roleRequired&&!role))return;
    setBusy(true);setError("");
    try{
      let person:Identity|null=null;
      if(!declaration){
        const [origin,id]=personChoice.split(":");
        person=await post<Identity>("/people",{company_id:company.id,active_only:registered,origin,source_id:id||null,name:origin==="new"?personName.trim():"",rut:origin==="new"?personRut.trim():"",details:{}});
      }
      const q=new URLSearchParams({site_id:site,company_id:company.id});
      if(person)q.set("person_id",person.id);
      const existing=await request<{found:boolean;dossier:Dossier|null}>(path+"/dossiers/lookup?"+q);
      if(existing.found&&existing.dossier){
        const d=existing.dossier;
        if(registered){if((parent||principal||parentRut||principalRut||relationship==="subcontractor")&&!window.confirm("La ficha existente conserva su relación contractual y mandante. ¿Continuar con esos datos?"))return;onOpen(d,role);return;}
        onOpen(d,role);
        return;
      }
      const created=await post<Dossier>("/dossiers",{site_id:site,company_id:company.id,person_id:person?.id||null,relationship,
        parent_name:relationship==="subcontractor"?parent.trim():null,selected_codes:selected,
        shared:{...(role.trim()?{role:role.trim()}:{}),extra:{...(principal.trim()?{principal_company:principal.trim()}:{}),...(principalRut.trim()?{principal_rut:principalRut.trim()}:{}),
          ...(relationship==="subcontractor"?{direct_contractor_rut:parentRut.trim()}:{})}},document_data:{}});
      onOpen(created,role);
    }catch(e){setError(err(e))}finally{setBusy(false)}
  };
  return <div className="js-panel" style={{marginTop:12}}>
    <div className="js-work-head"><div><h2>{!company?"Selecciona contratista":declaration?"Empresa seleccionada":"Selecciona trabajador y cargo"}</h2><p>{registered?"Padrón activo de la obra · datos recuperados automáticamente":"Los datos se usan solo para preparar documentos."}</p></div><button disabled={busy} onClick={()=>{if(!dirty||window.confirm("¿Salir del alta y descartar los cambios pendientes? Las fichas ya creadas se conservarán."))onCancel()}}>Cancelar</button></div>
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
      {site&&sourceReady&&<p className="js-note">{siteContext.site_address?"Dirección de obra: "+siteContext.site_address:"Dirección pendiente en Configuración de JAVIERA → Obras disponibles."}</p>}
      {site&&sourceReady&&!registered&&<div className="js-form-label">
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
    </div>{site&&sourceReady&&registered&&<section className="js-roster"><label className="js-form-label">Contratistas activos <input type="search" placeholder="Buscar empresa o RUT" value={companySearch} onChange={e=>setCompanySearch(e.target.value)}/></label><div className="js-roster-list">{sources.operational_companies.filter(x=>match(x.name+" "+x.rut,companySearch)).map(x=><button key={x.id} type="button" className="js-person" onClick={()=>{setCompanyChoice("operational:"+x.id);void saveCompany("operational:"+x.id)}}><span>{x.name}<small>{x.rut||"RUT no registrado"}</small></span>→</button>)}</div>{!sources.operational_companies.filter(x=>match(x.name+" "+x.rut,companySearch)).length&&<p className="js-note">No hay contratistas activos que coincidan en esta obra.</p>}</section>}{!registered&&companyChoice&&<button className="primary" disabled={busy||!site||!companyChoice||(companyChoice==="new"&&companyName.trim().length<2)} onClick={()=>void saveCompany()}>{companyChoice==="new"?"Guardar empresa":"Continuar"}</button>}</>:<>
    <div className="js-info"><strong>{sources.sites.find(s=>s.id===site)?.name} · {company.name}</strong> {!companyContext&&<button disabled={busy} onClick={()=>{if(!(personChoice||role||parent)||window.confirm("¿Cambiar de empresa y descartar los datos pendientes del trabajador?"))resetCompany()}}>Cambiar</button>}</div>
    <div className="js-fields">{!declaration&&<>
      {registered?<section className="js-roster"><label className="js-form-label">Trabajadores activos <input type="search" placeholder="Buscar nombre o RUT" value={personSearch} onChange={e=>setPersonSearch(e.target.value)}/></label><div className="js-roster-list">{people.filter(x=>match(x.name+" "+x.rut,personSearch)).map(x=><label className={"js-roster-option "+(personChoice==="operational:"+x.id?"checked":"")} key={x.id}><input type="radio" name={formId+"-worker"} checked={personChoice==="operational:"+x.id} onChange={()=>{setPersonChoice("operational:"+x.id);setRole(roleRequired?roleMatches(x.role||""):(x.role||""))}}/><span>{x.name}<small>{x.rut||"RUT no registrado"}{x.role?" · "+x.role:""}</small></span></label>)}</div>{!people.filter(x=>match(x.name+" "+x.rut,personSearch)).length&&<p className="js-note">No hay trabajadores activos que coincidan con la búsqueda.</p>}</section>:personChoice!=="new"?<div className="js-form-label">
        <label htmlFor={formId+"-person"}>Trabajador</label>
        <select id={formId+"-person"} disabled={busy} value={personChoice} onChange={e=>{setPersonChoice(e.target.value);setRole("")}}>
          <option value="">Seleccionar trabajador</option>
          {people.map(x=><option key={x.origin+x.id} value={x.origin+":"+x.id}>{x.name} · {x.rut||"sin RUT"} · {x.origin==="documentary"?"documental":"obra"}</option>)}
          <option value="new">+ Nuevo trabajador</option>
        </select>
      </div>:people.length>0&&<button type="button" onClick={()=>setPersonChoice("")}>Elegir trabajador registrado</button>}
      {personChoice==="new"&&<><label className="js-form-label">Nombre completo<input value={personName} onChange={e=>setPersonName(e.target.value)}/></label><label className="js-form-label">RUT trabajador<input value={personRut} onChange={e=>setPersonRut(e.target.value)}/></label></>}
    </>}
    </div>
    {needsRole&&(!registered||!!personChoice)&&<section className="js-role-picker"><h3>{roleRequired?"Selecciona el cargo del documento":"Cargo del trabajador"}</h3>{roleRequired?<><label className="js-form-label">Buscar cargo<input type="search" value={roleSearch} onChange={e=>setRoleSearch(e.target.value)} placeholder="Ej. Carpintero"/></label><div className="js-role-grid">{roles.filter(r=>match(r,roleSearch)).map(r=><label className={"js-roster-option "+(role===r?"checked":"")} key={r}><input type="radio" name={formId+"-role"} checked={role===r} onChange={()=>setRole(r)}/><span>{r}</span></label>)}</div>{!roles.length&&<p className="js-note">No se pudo cargar el catálogo. Vuelve al inicio y reintenta.</p>}{role&&<p className="js-selection">Cargo seleccionado: {role}</p>}</>:<input aria-label="Cargo" maxLength={160} value={role} onChange={e=>setRole(e.target.value)} placeholder="Si no está registrado, indica el cargo"/>}</section>}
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
      <label className="js-form-label">Empresa principal (mandante)<input value={siteContext.principal_company||principal} readOnly={!!siteContext.principal_company} onChange={e=>setPrincipal(e.target.value)}/></label>
      <label className="js-form-label">RUT de la empresa principal<input value={siteContext.principal_rut||principalRut} readOnly={!!siteContext.principal_rut} onChange={e=>setPrincipalRut(e.target.value)}/></label>
      {(siteContext.principal_company||siteContext.principal_rut)&&<p className="js-note">Datos recuperados de la configuración de la obra. No necesitas volver a ingresarlos.</p>}
      {relationship==="subcontractor"&&<>
        <label className="js-form-label">Contratista que encarga la subcontrata<input value={parent} onChange={e=>setParent(e.target.value)}/></label>
        <label className="js-form-label">RUT de ese contratista<input value={parentRut} onChange={e=>setParentRut(e.target.value)}/></label>
      </>}
    </div></details><button className="primary" disabled={busy||(!declaration&&(!personChoice||(personChoice==="new"&&personName.trim().length<2)))||(roleRequired&&!role)||(relationship==="subcontractor"&&!parent.trim())} onClick={()=>void finish()}>Preparar documentos</button></>}
    </fieldset>
  </div>
}
