import {useEffect,useState} from "react";
import {ShieldCheck,RefreshCw,X} from "lucide-react";
import {net,change} from "./networkApi";
type Env="TEST"|"PRODUCTION";
type Connection={environment:Env;company_id:number;rut:string;company_name:string;revision:number;verified_at:string;publication_allowed:boolean};
type State={encryption_ready:boolean;connections:Connection[];production_publication_allowed:boolean};
export default function NetworkBneConnection({onChanged,onClose}:{onChanged:()=>void;onClose:()=>void}){
 const [data,setData]=useState<State|null>(null),[env,setEnv]=useState<Env>("PRODUCTION"),[rut,setRut]=useState(""),[key,setKey]=useState(""),[secret,setSecret]=useState("");
 const [editing,setEditing]=useState(false);
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[note,setNote]=useState("");
 const selected=data?.connections.find(c=>c.environment===env);
 async function load(){const d=await net<State>("/bne/connections");setData(d);return d;}
 useEffect(()=>{void load().catch(e=>setError(e instanceof Error?e.message:"No se pudo cargar la conexión"));},[]);
 function choose(value:Env){setEditing(false);setEnv(value);setKey("");setSecret("");setRut(data?.connections.find(c=>c.environment===value)?.rut||"");setError("");setNote("");}
 async function save(e:React.FormEvent){e.preventDefault();if(busy||!data?.encryption_ready)return;setBusy(true);setError("");setNote("");try{
  const result=await change<Connection>("/bne/connections",{environment:env,rut:rut.trim()||selected?.rut||"",consumer_key:key,consumer_secret:secret,revision:selected?.revision||0},"PUT");
  setRut(result.rut);setEditing(false);setNote("Identidad empresarial verificada y credenciales guardadas.");await load();onChanged();onClose();
 }catch(e){setError(e instanceof Error?e.message:"No se pudo verificar BNE");}finally{setKey("");setSecret("");setBusy(false);}}
 async function verify(){if(busy||!selected)return;setBusy(true);setError("");setNote("");try{await change<Connection>("/bne/connections/"+env+"/verify");await load();setNote("Conexión comprobada ahora desde el VPS.");onChanged();}catch(e){setError(e instanceof Error?e.message:"No se pudo verificar BNE");}finally{setBusy(false);}}
 return <section className="bne-connection"><header><h3><ShieldCheck size={19}/> Configuración BNE</h3><button type="button" className="nw-btn" aria-label="Cerrar configuración" disabled={busy} onClick={onClose}><X size={18}/></button></header>
 <div className="bne-environments">{(["PRODUCTION"] as const).map(value=>{const c=data?.connections.find(x=>x.environment===value);return <button key={value} type="button" disabled={busy} aria-pressed={env===value} className={env===value?"selected":""} onClick={()=>choose(value)}><strong>{value==="PRODUCTION"?"Producción":"Pruebas TEST"}</strong><small className={c?"bne-verified":undefined}>{!data?(error?"Sin datos":"Consultando…"):c?"Conectado":"Sin conectar"}</small></button>})}</div>
 {env==="PRODUCTION"&&<small className="bne-publication-limit">Producción: conexión de ofertas reales. BNE comprobará los permisos de publicación al enviar.</small>}
 {selected&&<div className="bne-company"><strong>{selected.company_name}</strong><span>RUT {selected.rut} · ID {selected.company_id}</span><small>Última verificación: {new Date(selected.verified_at).toLocaleString("es-CL")}</small><button type="button" className="nw-btn" disabled={busy} onClick={()=>void verify()}><RefreshCw size={14}/> Verificar conexión</button><button type="button" className="nw-btn" disabled={busy} aria-expanded={editing} onClick={()=>{setEditing(v=>!v);setKey("");setSecret("");setError("");}}>{editing?"Cancelar edición":"Cambiar credenciales"}</button></div>}
 {error&&<div role="alert" className="nw-error"><strong>No se completó la operación.</strong> {error}<div>Comprueba el ambiente y las credenciales; si persiste, comparte solo el mensaje y la referencia, nunca las claves.</div></div>}{note&&<div role="status" className="nw-success">{note}</div>}
 {data&&!data.encryption_ready&&<div role="alert" className="nw-error">El cifrado del servidor no está disponible. No se aceptarán claves hasta corregirlo.</div>}
 {data&&(!selected||editing)&&<form className="bne-form" onSubmit={save} autoComplete="off"><h4>{selected?"Actualizar credenciales":"Vincular empresa"}</h4><div className="bne-fields">
 <label>RUT empresa<input required value={rut||selected?.rut||""} disabled={busy||!!selected} onChange={e=>setRut(e.target.value)} placeholder="76.123.456-7" maxLength={16}/></label>
 <label>Consumer Key<input required type="password" autoComplete="new-password" value={key} disabled={busy} onChange={e=>setKey(e.target.value)} maxLength={256}/></label>
 <label>Consumer Secret<input required type="password" autoComplete="new-password" value={secret} disabled={busy} onChange={e=>setSecret(e.target.value)} maxLength={4096}/></label>
 </div><button className="nw-btn nw-primary" disabled={busy||!data?.encryption_ready||!key||!secret||!(rut||selected?.rut)}>{busy?"Verificando con BNE…":"Verificar conexión y guardar"}</button></form>}
 </section>
}
