import {useEffect,useState} from "react";
import {ArrowLeft,Save,ShieldCheck} from "lucide-react";
import {request} from "./api";
import type {Catalog,Content} from "./javiera-studio-types";
import JavieraStudioLayout from "./JavieraStudioLayout";

type Format={code:string;role:string;activity:string;revision:number;content:Content;requires_review:boolean};
const endpoint="/javiera/studio/formats/";
export default function JavieraStudioFormats({catalog,onBack}:{catalog:Catalog[];onBack:()=>void}){
  const [code,setCode]=useState(catalog[0]?.code||"irl");
  const [role,setRole]=useState("");
  const [activity,setActivity]=useState("");
  const [loaded,setLoaded]=useState<Format|null>(null);
  const [layout,setLayout]=useState<Content|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const dirty=!!(loaded&&layout&&JSON.stringify(loaded.content)!==JSON.stringify(layout));
  const leave=()=>!dirty||window.confirm("El diseño tiene cambios sin guardar. ¿Descartarlos?");
  useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=""};window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn)},[dirty]);
  const open=async()=>{if(!leave())return;setBusy(true);setError("");setMessage("");try{
    const qs=new URLSearchParams({role,activity});
    const data=await request<Format>(endpoint+encodeURIComponent(code)+"?"+qs);
    setLoaded(data);setLayout(data.content);
  }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}};
  const save=async()=>{if(!loaded||!layout||loaded.code==="induction")return;setBusy(true);setError("");setMessage("");try{
    const result=await request<Format>(endpoint+encodeURIComponent(loaded.code),{method:"PUT",body:JSON.stringify({role:loaded.role,activity:loaded.activity,expected_revision:loaded.revision,content:{...layout,values:{}}})});
    setLoaded(result);setLayout(result.content);setMessage("Nueva revisión guardada. Se usará como borrador en documentos nuevos de este alcance.");
  }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}};
  const locked=loaded?.code==="induction";
  return <><div className="js-head"><div><button disabled={busy} onClick={()=>{if(leave())onBack()}}><ArrowLeft size={16}/> Volver a documentos</button><h1 style={{marginTop:12}}>Centro de formatos</h1><p>Edita una vez el diseño y los datos adicionales. Se reutilizarán al preparar nuevos borradores.</p></div></div>
    <div className="js-panel"><div className="js-fields"><label className="js-form-label">Documento<select disabled={busy} value={code} onChange={e=>{if(leave()){setCode(e.target.value);setRole("");setActivity("");setLoaded(null);setLayout(null)}}}>{catalog.map(c=><option key={c.code} value={c.code}>{c.title}</option>)}</select></label>{["irl","pts"].includes(code)&&<label className="js-form-label">Cargo (vacío = formato general)<input value={role} maxLength={160} onChange={e=>setRole(e.target.value)} placeholder="Ej. Carpintero"/></label>}{code==="pts"&&<label className="js-form-label">Actividad (opcional)<input maxLength={180} value={activity} onChange={e=>setActivity(e.target.value)} placeholder="Ej. Montaje de moldajes"/></label>}</div><button className="primary" disabled={busy} onClick={()=>void open()}>Abrir diseño</button></div>
    {error&&<div className="js-error" role="alert">{error}</div>}{message&&<div className="js-success" role="status">{message}</div>}
    {loaded&&layout&&<div className="js-panel" style={{marginTop:14}}><div className="js-work-head"><div><h2>{catalog.find(c=>c.code===loaded.code)?.title}</h2><small>{loaded.role||"General"} {loaded.activity&&" · "+loaded.activity} · revisión {loaded.revision} · {dirty?"sin guardar":"diseño no aprobado"}</small></div><button className="primary" disabled={busy||locked||!dirty} onClick={()=>void save()}><Save size={16}/> Guardar revisión</button></div>{locked?<div className="js-note"><ShieldCheck size={18}/> Inducción protegida: se conservará la diagramación original exacta; no se admite un nuevo diseño genérico.</div>:<><div className="js-note">Edita solo contenido reutilizable, sin nombres, RUT ni otros antecedentes personales. Los datos reales se solicitarán al generar el documento.</div><fieldset className="js-fieldset" disabled={busy}><JavieraStudioLayout key={loaded.code+"-"+loaded.role+"-"+loaded.activity} content={layout} onChange={setLayout} allowFields/></fieldset></>}</div>}
  </>
}
