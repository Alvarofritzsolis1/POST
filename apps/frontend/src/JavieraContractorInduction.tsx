import {pdfName} from "./javiera-pdf-name";
import {useEffect, useId, useState} from "react";
import {ArrowLeft, FileText, Pencil, Save, CheckCircle2} from "lucide-react";
import {ApiError, request, requestResponse} from "./api";
import type {CompanyContext} from "./JavieraCompanyPicker";
import JavieraPdfViewer,{JavieraLoading} from "./JavieraPdfViewer";
import {compatiblePrincipal, filterContractors, formatChileDate, inductionFields as fields, inductionFieldProblem, parseChileDate, parseInductionPaste, rutValid, todayChile} from "./javiera-induction-state";
import type {InductionContractor, InductionField as Field, InductionValues as Values} from "./javiera-induction-state";

const endpoint = "/javiera/studio/contractor-induction";
type SpecialMode = "same" | "different" | "manual";
type Defaults = Values & {contract_start_date?:string;special_representative?:SpecialMode;special_name?:string;special_rut?:string};
type SiteData = {address:string;principal_company:string;principal_rut:string};
type SiteSettings = SiteData & {id:string;name:string;suggested_address:string;revision:number};
type Sources = {sites:{id:string;name:string}[];site_address:string;induction_issue?:string;
  site_context?:{principal_company?:string;principal_rut?:string};worksite_settings?:SiteSettings|null;
  contractors:InductionContractor[]};
const empty = ():Values => ({name:"",rut:"",representative_name:"",representative_rut:"",
  address:"",email:"",phone:"",specialty:""});
const emptySite = ():SiteData => ({address:"",principal_company:"",principal_rut:""});
const blankSources:Sources = {sites:[],site_address:"",contractors:[]};
const message = (e:unknown) => e instanceof Error ? e.message : String(e);
const siteData = (s:Sources):SiteData => ({address:s.site_address,
  principal_company:s.site_context?.principal_company || "",
  principal_rut:s.site_context?.principal_rut || ""});

export default function JavieraContractorInduction({siteId,onBack,companyContext,canEditWorksite=true}:{siteId:string;onBack:()=>void;companyContext?:CompanyContext;canEditWorksite?:boolean}){
  const formId=useId();
  const id=(key:string)=>formId+"-"+key;
  const [site,setSite]=useState(siteId);
  const [sources,setSources]=useState<Sources>(blankSources);
  const [siteDraft,setSiteDraft]=useState<SiteData>(emptySite);
  const [siteEdit,setSiteEdit]=useState(false);
  const [contractor,setContractor]=useState(companyContext?.operationalId||"");
  const [query,setQuery]=useState("");
  const [values,setValues]=useState<Values>(empty);
  const [recovered,setRecovered]=useState<Values>(empty);
  const [showAll,setShowAll]=useState(false);
  const [paste,setPaste]=useState<string|null>(null);
  const [loading,setLoading]=useState(true);
  const [loadingContractor,setLoadingContractor]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [siteConflict,setSiteConflict]=useState(false);
  const [attempted,setAttempted]=useState(false);
  const [url,setUrl]=useState("");
  const [archived,setArchived]=useState(false);
  const [generating,setGenerating]=useState(false);
  const [showPdf,setShowPdf]=useState(false);
  const [contractStart,setContractStart]=useState(()=>formatChileDate(todayChile()));
  const [specialMode,setSpecialMode]=useState<SpecialMode>("manual");
  const [specialName,setSpecialName]=useState("");
  const [specialRut,setSpecialRut]=useState("");

  const selected=sources.contractors.find(c=>c.id===contractor)||(companyContext?{id:companyContext.operationalId,name:companyContext.name,rut:companyContext.rut}:undefined);
  const companyDirty=!url&&fields.some(([key])=>values[key]!==recovered[key]);
  const currentSite=sources.sites.find(s=>s.id===site);
  const siteReady=!!sources.site_address&&!sources.induction_issue;
  const siteDirty=JSON.stringify(siteDraft)!==JSON.stringify(siteData(sources));
  const siteFormOpen=!!currentSite&&(!siteReady||siteEdit);
  const sitePending=siteFormOpen?[
    ...(!siteDraft.address.trim()?["site_address"]:[]),
    ...(!siteDraft.principal_company.trim()?["principal_company"]:[]),
    ...(siteDraft.principal_rut.trim()&&!rutValid(siteDraft.principal_rut)?["principal_rut"]:[]),
    ...(siteDraft.principal_company.trim()&&!compatiblePrincipal(siteDraft.principal_company)?["principal_company"]:[]),
  ]:[];
  const canSaveSite=canEditWorksite&&!!sources.worksite_settings&&siteDirty&&!!siteDraft.address.trim()&&!!siteDraft.principal_company.trim()&&
    (!siteDraft.principal_rut.trim()||rutValid(siteDraft.principal_rut));
  const fieldProblems=fields.map(([key])=>({key,problem:inductionFieldProblem(key,values[key])})).filter(x=>x.problem);
  const visible=fields.filter(([key])=>!contractor||showAll||!recovered[key].trim()||!!inductionFieldProblem(key,values[key]));
  const specialPending=specialMode==="different"?
    [...(!specialName.trim()?["special_name"]:[]),...(!specialRut.trim()||!rutValid(specialRut)?["special_rut"]:[])]:[];
  const dateIso=parseChileDate(contractStart);
  const dateInvalid=dateIso===null;
  const pending=[...(!currentSite?["site"]:[]),...sitePending,...fieldProblems.map(x=>x.key),
    ...(dateInvalid?["contract_start"]:[]),...specialPending];
  const requiresSiteSave=siteFormOpen&&siteDirty;
  const ready=pending.length===0&&(siteReady||canSaveSite)&&!siteConflict;
  const filtered=filterContractors(sources.contractors,query,contractor);

  function clearResult(){setUrl("");setError("");}
  function selectSite(value:string){
    if(value===site)return;
    if((siteDirty||companyDirty)&&!window.confirm("¿Descartar los datos sin guardar?"))return;
    setContractor("");setQuery("");setSite(value);setAttempted(false);
  }
  function applySources(data:Sources){
    setSources(data);setSiteDraft(siteData(data));setSiteEdit(false);setSiteConflict(false);
  }

  useEffect(()=>{
    let active=true;
    setLoading(true);setSources(old=>({...blankSources,sites:old.sites}));setSiteDraft(emptySite());
    setSiteEdit(false);setSiteConflict(false);setUrl("");setError("");
    request<Sources>(endpoint+"/sources?site_id="+encodeURIComponent(site))
      .then(data=>{if(active)applySources(data)})
      .catch(e=>{if(active)setError(message(e))})
      .finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[site]);

  useEffect(()=>{
    let active=true;
    const initial={...empty(),name:companyContext?.name||"",rut:companyContext?.rut||""};setValues(initial);setRecovered(initial);setShowAll(false);setPaste(null);setUrl("");setAttempted(false);
    setSpecialMode("manual");setSpecialName("");setSpecialRut("");setContractStart(formatChileDate(todayChile()));
    if(!site||(!contractor&&!companyContext?.companyId)){setLoadingContractor(false);return}
    setLoadingContractor(true);setError("");
    request<Defaults>(endpoint+"/defaults?site_id="+encodeURIComponent(site)+"&contractor_id="+encodeURIComponent(contractor)+"&documentary_company_id="+encodeURIComponent(companyContext?.companyId||""))
      .then(data=>{if(active){
        const known=empty();for(const [key] of fields)known[key]=data[key]||"";
        setValues(known);setRecovered(known);
        // Do not overwrite a real date already registered for this exact worksite.
        setContractStart(formatChileDate(data.contract_start_date||todayChile()));
        if(data.special_representative){setSpecialMode(data.special_representative);setSpecialName(data.special_name||"");setSpecialRut(data.special_rut||"")}
      }})
      .catch(e=>{if(active){
        const known=empty();const identity=sources.contractors.find(c=>c.id===contractor)||selected;
        if(identity){known.name=identity.name;known.rut=identity.rut}
        setValues(known);setRecovered(known);setError(message(e));setShowAll(true);
      }})
      .finally(()=>{if(active)setLoadingContractor(false)});
    return()=>{active=false};
  },[site,contractor,companyContext?.companyId]);

  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url]);

  function focusPending(key:string){
    setAttempted(true);
    requestAnimationFrame(()=>document.getElementById(id(key))?.focus());
  }

  async function saveWorksite():Promise<Sources|null>{
    if(!canEditWorksite||!canSaveSite||siteConflict||!sources.worksite_settings)return null;
    try{
      const saved=await request<SiteSettings>(endpoint+"/worksites/"+encodeURIComponent(site),{method:"PUT",
        body:JSON.stringify({...siteDraft,expected_revision:sources.worksite_settings.revision})});
      const next:Sources={...sources,site_address:saved.address,
        site_context:{principal_company:saved.principal_company,principal_rut:saved.principal_rut},
        worksite_settings:saved,induction_issue:!saved.address?"Completa la dirección de obra.":
          !compatiblePrincipal(saved.principal_company)?"Este formato corresponde a Constructora Pehuenche.":""};
      applySources(next);
      return next;
    }catch(e){
      if(e instanceof ApiError&&e.status===409)setSiteConflict(true);
      setError(message(e));return null;
    }
  }
  async function saveOnly(){
    setBusy(true);setError("");setUrl("");
    try{await saveWorksite()}finally{setBusy(false)}
  }
  async function reloadSite(){
    setBusy(true);setError("");
    try{applySources(await request<Sources>(endpoint+"/sources?site_id="+encodeURIComponent(site)))}
    catch(e){setError(message(e))}
    finally{setBusy(false)}
  }

  async function generate(){
    if(loading||loadingContractor||busy||paste!==null)return;
    setError("");
    if(!ready){
      if(!siteReady&&!canEditWorksite){setError("Solicita al administrador o a un prevencionista autorizado que configure los datos documentales de esta obra.");return;}
      if(pending.length)focusPending(pending[0]);
      else if(siteConflict)document.getElementById(id("reload_site"))?.focus();
      else {setSiteEdit(true);requestAnimationFrame(()=>document.getElementById(id("site_address"))?.focus())}
      return;
    }
    setBusy(true);setGenerating(true);setUrl("");
    try {
      let verified=sources;
      if(requiresSiteSave){
        const next=await saveWorksite();
        if(!next)return;
        verified=next;
      }
      if(!verified.site_address||verified.induction_issue){
        setError(verified.induction_issue||"Completa la dirección de obra.");return;
      }
      const response=await requestResponse(endpoint+"/pdf",{method:"POST",
        body:JSON.stringify({site_id:site,contractor_id:contractor||null,documentary_company_id:companyContext?.companyId||null,...values,
          contract_start_date:dateIso||null,special_representative:specialMode,
          special_name:specialMode==="different"?specialName:"",special_rut:specialMode==="different"?specialRut:""})});
      if(!response.headers.get("Content-Type")?.includes("application/pdf"))throw new Error("No se recibió un PDF.");
      setArchived(!!response.headers.get("X-Javiera-Issue-Id"));setUrl(URL.createObjectURL(await response.blob()));setShowPdf(true);
    }catch(e){setError(message(e))}
    finally{setBusy(false);setGenerating(false)}
  }

  const setWorksite=(key:keyof SiteData,value:string)=>{setSiteDraft(old=>({...old,[key]:value}));clearResult()};
  const changeField=(key:Field,value:string)=>{setValues(old=>({...old,[key]:value}));clearResult()};
  function applyPaste(){
    if(paste===null)return;
    const locked:Field[]=selected?(selected.rut?["name","rut"]:["name"]):[];
    const {updates,invalid}=parseInductionPaste(paste,locked);
    if(invalid.length){setError("Revisa campos repetidos, desconocidos o protegidos: "+invalid.join(", "));return}
    setValues(old=>({...old,...updates}));setPaste(null);clearResult();
  }

  return <section className="js-panel js-induction">
    <div className="js-work-head js-induction-head"><h1>Inducción de empresa contratista</h1>
      <button disabled={busy} type="button" onClick={onBack}><ArrowLeft size={16}/> Volver</button></div>
    {error&&<div role="alert" className="js-error">{error}</div>}
    <form noValidate onSubmit={e=>{e.preventDefault();void generate()}}>
      <fieldset disabled={busy} className="js-fieldset">
        <label className="js-form-label">Obra
          <select id={id("site")} aria-label="Obra" required value={site} disabled={loading||!!companyContext} onChange={e=>selectSite(e.target.value)}>
            <option value="">Seleccionar obra</option>
            {sources.sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
        {loading&&<p role="status">Cargando…</p>}
        {currentSite&&!loading&&<>
          {siteFormOpen&&!canEditWorksite?<div className="js-note">Faltan antecedentes de la obra. Solicita su configuración a un usuario con permiso para modificar formatos.</div>:siteFormOpen?<section className="js-induction-worksite">
            <div className="js-work-head"><strong>Datos de la obra</strong>{siteReady&&<button type="button" onClick={()=>{setSiteDraft(siteData(sources));setSiteEdit(false);setError("")}}>Cancelar</button>}</div>
            <div className="js-fields">
              <label className={"js-form-label "+(!siteDraft.address.trim()?"pending":"")}>Dirección exacta (incluye comuna)
                <input id={id("site_address")} required maxLength={240} value={siteDraft.address}
                  onChange={e=>setWorksite("address",e.target.value)} placeholder="Calle, número, comuna"/></label>
              <label className={"js-form-label "+(!siteDraft.principal_company.trim()?"pending":!compatiblePrincipal(siteDraft.principal_company)?"invalid":"")}>Mandante
                <input id={id("principal_company")} required maxLength={180} value={siteDraft.principal_company}
                  onChange={e=>setWorksite("principal_company",e.target.value)} placeholder="Razón social"/>
                {siteDraft.principal_company.trim()&&!compatiblePrincipal(siteDraft.principal_company)&&<small>Este formato corresponde a Constructora Pehuenche.</small>}
              </label>
              <label className={"js-form-label "+(siteDraft.principal_rut.trim()&&!rutValid(siteDraft.principal_rut)?"invalid":"")}>RUT del mandante (opcional)
                <input id={id("principal_rut")} maxLength={14} value={siteDraft.principal_rut} onChange={e=>setWorksite("principal_rut",e.target.value)}/>
                {siteDraft.principal_rut.trim()&&!rutValid(siteDraft.principal_rut)&&<small>RUT inválido.</small>}</label>
            </div>
            <div className="js-actions"><button type="button" disabled={!canSaveSite||siteConflict} onClick={()=>void saveOnly()}><Save size={16}/> Guardar datos de obra</button>
              {siteConflict&&<button id={id("reload_site")} type="button" onClick={()=>void reloadSite()}>Recargar datos de obra</button>}</div>
          </section>:<div className="js-induction-site-summary"><span><CheckCircle2 size={16}/> {sources.site_address} · {sources.site_context?.principal_company}</span>
            {canEditWorksite&&<button type="button" onClick={()=>setSiteEdit(true)}><Pencil size={14}/> Editar obra</button>}</div>}

          <div className="js-induction-section">
            <div className="js-work-head"><h2>Datos de empresa</h2><div className="js-work-actions">
              {contractor&&!loadingContractor&&<button type="button" onClick={()=>setShowAll(v=>!v)}>
                <Pencil size={14}/>{showAll?"Solo pendientes":"Ver todos los datos"}</button>}
              {!loadingContractor&&<button type="button" disabled={paste!==null} onClick={()=>setPaste("")}>Pegar datos</button>}
            </div></div>
            {!companyContext&&<>{sources.contractors.length>0&&<label className="js-form-label">Buscar contratista
              <input type="search" aria-label="Buscar contratista" placeholder="Nombre o RUT" value={query} onChange={e=>setQuery(e.target.value)}/></label>}
            <label className="js-form-label">Contratista
              <select aria-label="Contratista" value={contractor} onChange={e=>{if(companyDirty&&!window.confirm("¿Descartar los datos de empresa sin guardar?"))return;setContractor(e.target.value);setQuery("");setError("")}}>
                <option value="">Nuevo contratista</option>
                {filtered.map(c=><option key={c.id} value={c.id}>{c.name} · {c.rut}</option>)}
              </select></label>
            {query.trim()&&!filtered.length&&<small>Sin coincidencias.</small>}</>}
            {companyContext&&<p className="js-note">{companyContext.name} · {companyContext.rut||"RUT pendiente"}</p>}
            {paste!==null&&<div className="js-paste">
              <label className="js-form-label">Campo y valor (separados por tabulación)
                <textarea aria-label="Datos de empresa para pegar" rows={4} value={paste} onChange={e=>setPaste(e.target.value)}/>
              </label><div className="js-actions"><button type="button" onClick={()=>{setPaste(null);setError("")}}>Cancelar</button>
                <button type="button" className="primary" onClick={applyPaste}>Aplicar datos</button></div>
            </div>}
            {loadingContractor?<p role="status">Cargando datos…</p>:<div className="js-fields">
              {visible.map(([key,label,type])=>{
                const problem=inductionFieldProblem(key,values[key]);
                const showError=problem?.kind==="error";
                const showPending=attempted&&problem?.kind==="pending";
                return <label className={"js-form-label "+(showError?"invalid":showPending?"pending":"")} key={key}>
                  {label}<input id={id(key)} aria-label={label} required aria-invalid={showError||undefined} type={type} value={values[key]}
                    maxLength={key.includes("rut")?14:key==="phone"?35:key==="name"||key==="address"?240:180}
                    readOnly={!!selected&&(key==="name"||(key==="rut"&&!!selected.rut))}
                    onChange={e=>changeField(key,e.target.value)}/>
                  {showError&&<small>{problem.message}{selected&&key==="rut"?" Corrige el RUT en la ficha del contratista.":""}</small>}
                </label>
              })}
            </div>}
          </div>
          <div className="js-fields js-induction-section">
            <label className={"js-form-label "+(attempted&&dateInvalid?"invalid":"")}>Fecha de inicio en la obra
              <input id={id("contract_start")} aria-label="Fecha real de inicio en la obra" aria-invalid={attempted&&dateInvalid||undefined}
                lang="es-CL" type="text" inputMode="numeric" placeholder="DD/MM/AAAA" maxLength={10} value={contractStart}
                onChange={e=>{setContractStart(e.target.value);clearResult()}}
                onBlur={()=>{if(dateIso!==null)setContractStart(formatChileDate(dateIso))}}/>
              {attempted&&dateInvalid&&<small>Fecha inválida. Usa DD/MM/AAAA.</small>}
            </label>
            <label className="js-form-label">Representante especial
              <select aria-label="Representante especial designado" value={specialMode} onChange={e=>{setSpecialMode(e.target.value as SpecialMode);clearResult()}}>
                <option value="manual">Por definir</option><option value="same">Mismo representante legal</option><option value="different">Otra persona</option>
              </select>
            </label>
            {specialMode==="different"&&<>
              <label className={"js-form-label "+(attempted&&!specialName.trim()?"pending":"")}>Nombre del representante especial
                <input id={id("special_name")} required maxLength={180} value={specialName} onChange={e=>{setSpecialName(e.target.value);clearResult()}}/></label>
              <label className={"js-form-label "+(specialRut.trim()&&!rutValid(specialRut)?"invalid":attempted&&!specialRut.trim()?"pending":"")}>RUT del representante especial
                <input id={id("special_rut")} required maxLength={14} value={specialRut} onChange={e=>{setSpecialRut(e.target.value);clearResult()}}/>
                {specialRut.trim()&&!rutValid(specialRut)&&<small>RUT inválido.</small>}</label>
            </>}
          </div>
          {!url&&<div className="js-induction-action">
            <span role="status" className={ready?"js-induction-ready":"js-induction-pending"}>
              {loadingContractor?"Cargando…":ready?"Listo":siteConflict?"Actualiza los datos de obra":pending.length?pending.length+" "+(pending.length===1?"dato pendiente":"datos pendientes"):"Revisa la obra"}
            </span>
            <button className="primary" type="submit" disabled={loading||loadingContractor||busy||paste!==null}><FileText size={17}/>
              {busy?"Generando…":ready?(requiresSiteSave?"Guardar obra y generar inducción":"Generar inducción"):"Completar datos"}</button>
          </div>}
        </>}
      </fieldset>
    </form>
    {generating&&<div className="jx-generation-overlay"><JavieraLoading title="Generando inducción"/></div>}
    {url&&<section className="jx-result"><CheckCircle2 size={22}/><div><strong>{archived?"Inducción emitida":"Inducción generada"}</strong><small>{values.name}{archived?" · Guardado en documentos emitidos":""}</small></div><button className="primary" onClick={()=>setShowPdf(true)}>Ver PDF</button><button onClick={()=>setUrl("")}>Editar datos</button></section>}
    {url&&showPdf&&<JavieraPdfViewer issued={archived} url={url} title={"Inducción de empresa contratista · "+values.name} filename={pdfName("Inducción de empresa contratista",values.name)} onClose={()=>setShowPdf(false)}/>}
  </section>;
}
