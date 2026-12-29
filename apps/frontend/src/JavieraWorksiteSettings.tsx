import {useEffect,useState} from "react";
import {MapPin, Save, Plus} from "lucide-react";
import {request} from "./api";

type Data={address:string;principal_company:string;principal_rut:string};
type Site=Data&{id:string;name:string;suggested_address:string;revision:number};
const endpoint="/javiera/studio/contractor-induction/worksites";
const dataOf=(s:Site):Data=>({address:s.address,principal_company:s.principal_company,principal_rut:s.principal_rut});
const empty:Data={address:"",principal_company:"",principal_rut:""};
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);

export default function JavieraWorksiteSettings({allowCreate=true}:{allowCreate?:boolean}){
  const [sites,setSites]=useState<Site[]>([]);
  const [id,setId]=useState("");
  const [data,setData]=useState<Data>(empty);
  const [adding,setAdding]=useState(false);
  const [newName,setNewName]=useState("");
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const site=sites.find(s=>s.id===id);
  const dirty=adding?!!(newName.trim()||Object.values(data).some(v=>v.trim())):!!site&&JSON.stringify(data)!==JSON.stringify(dataOf(site));

  useEffect(()=>{
    let active=true;
    request<Site[]>(endpoint).then(rows=>{
      if(!active)return;
      setSites(rows);
      if(rows.length){setId(rows[0].id);setData(dataOf(rows[0]));}
    }).catch(e=>{if(active)setError(errorText(e))}).finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[]);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};
    window.addEventListener("beforeunload",warn);
    return()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  const choose=(value:string)=>{
    if(dirty&&!window.confirm("Hay datos de obra sin guardar. ¿Descartarlos?"))return;
    const next=sites.find(s=>s.id===value);
    if(!next)return;
    setAdding(false);setNewName("");setId(value);setData(dataOf(next));setError("");setMessage("");
  };
  const beginAdd=()=>{
    if(!allowCreate||dirty&&!window.confirm("Hay datos de obra sin guardar. ¿Descartarlos?"))return;
    setAdding(true);setNewName("");setData(empty);setError("");setMessage("");
  };
  const update=(field:keyof Data,value:string)=>{setData(d=>({...d,[field]:value}));setMessage("")};
  async function save(){
    if(busy||(adding&&!allowCreate)||!dirty||(adding?newName.trim().length<2:!site))return;
    setBusy(true);setError("");setMessage("");
    try{
      const saved=adding?await request<Site>(endpoint,{
        method:"POST",body:JSON.stringify({...data,name:newName.trim()})}):await request<Site>(endpoint+"/"+encodeURIComponent(site!.id),{
        method:"PUT",body:JSON.stringify({...data,expected_revision:site!.revision})});
      setSites(old=>(adding?[...old,saved]:old.map(s=>s.id===saved.id?saved:s)).sort((a,b)=>a.name.localeCompare(b.name,"es")));
      setId(saved.id);setAdding(false);setNewName("");
      setData(dataOf(saved));setMessage(adding?"Obra creada y disponible para todos los documentos.":"Datos de obra guardados.");
    }catch(e){setError(errorText(e))}
    finally{setBusy(false)}
  }
  return <details className="js-panel" open>
    <summary><strong><MapPin size={16}/> Obras disponibles y datos automáticos</strong> · {sites.filter(s=>s.address).length}/{sites.length} con dirección</summary>
    <p className="js-note">Configura los antecedentes una vez por obra. JAVIERA reutiliza estos datos cuando prepara documentos nuevos.</p>
    {loading&&<p role="status">Cargando obras…</p>}
    {error&&<div className="js-error" role="alert">{error}</div>}
    {!loading&&!sites.length&&!error&&<p>No hay obras registradas en el sistema.</p>}
    {!loading&&allowCreate&&<div className="js-actions"><button type="button" disabled={busy||adding} onClick={beginAdd}><Plus size={16}/> Agregar obra</button></div>}
    {!!sites.length&&<label className="js-form-label">Obra disponible
      <select aria-label="Obra disponible" disabled={busy} value={adding?"":id} onChange={e=>choose(e.target.value)}>
        {adding&&<option value="">Nueva obra</option>}
        {sites.map(s=><option key={s.id} value={s.id}>{s.name}{s.address?"":" · Falta dirección"}</option>)}
      </select>
    </label>}
    {(!!site||adding)&&<>
    <form onSubmit={e=>{e.preventDefault();void save()}}>
      <fieldset disabled={busy} style={{border:0,margin:0,padding:0,minWidth:0}}>
        <div className="js-fields">
          {adding&&<label className="js-form-label">Nombre de la obra
            <input aria-label="Nombre de la obra" required maxLength={180} value={newName} onChange={e=>setNewName(e.target.value)}/>
          </label>}
          <label className="js-form-label">Dirección exacta (incluye comuna)
            <input aria-label="Dirección exacta (incluye comuna)" maxLength={240} value={data.address} onChange={e=>update("address",e.target.value)} placeholder="Calle, número, comuna"/>
          </label>
          <label className="js-form-label">Razón social del mandante
            <input aria-label="Razón social del mandante" maxLength={180} value={data.principal_company} onChange={e=>update("principal_company",e.target.value)} placeholder="Opcional"/>
          </label>
          <label className="js-form-label">RUT del mandante
            <input aria-label="RUT del mandante" maxLength={14} value={data.principal_rut} onChange={e=>update("principal_rut",e.target.value)} placeholder="Opcional"/>
          </label>
        </div>
        {!adding&&site?.suggested_address&&!data.address&&<div className="js-note">Dirección documental anterior: {site.suggested_address}
          <button type="button" onClick={()=>update("address",site?.suggested_address||"")}>Usar esta dirección</button>
        </div>}
        <div className="js-actions"><button className="primary" disabled={busy||!dirty||(adding&&newName.trim().length<2)} type="submit"><Save size={16}/>{busy?"Guardando…":adding?"Crear obra":"Guardar datos de obra"}</button></div>
      </fieldset>
    </form>
    {message&&<div className="js-success" role="status">{message}</div>}</>}
  </details>;
}
