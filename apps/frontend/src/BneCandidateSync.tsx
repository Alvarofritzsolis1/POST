import {useEffect,useState} from "react";
import {net,change} from "./networkApi";
type SyncResult={new:number;seen:number;page:number;last:boolean};
type AutoState={enabled:boolean;worker_enabled:boolean;status:string;page:number;last_success_at:string|null};
export default function BneCandidateSync({requirementId,onSynced}:{requirementId:string;onSynced:()=>void}){
 const [auto,setAuto]=useState<AutoState|null>(null),[status,setStatus]=useState(""),[busy,setBusy]=useState(false),[page,setPage]=useState(0);
 const base="/bne/requirements/"+encodeURIComponent(requirementId);
 useEffect(()=>{
  let active=true;
  async function poll(){try{const data=await net<AutoState>(base+"/auto-sync");if(active)setAuto(data);}catch(e){if(active)setStatus(e instanceof Error?e.message:"Estado de recepción no disponible.");}}
  void poll();const timer=window.setInterval(()=>void poll(),30000);
  return()=>{active=false;window.clearInterval(timer);};
 },[base]);
 async function toggle(){if(!auto||busy)return;setBusy(true);setStatus("");try{setAuto(await change<AutoState>(base+"/auto-sync",{enabled:!auto.enabled},"PUT"));onSynced();}catch(e){setStatus(e instanceof Error?e.message:"No se pudo cambiar la recepción.");}finally{setBusy(false);}}
 async function once(){setBusy(true);setStatus("");try{const d=await change<SyncResult>(base+"/sync-candidates?page="+page,{});setPage(d.last?0:Math.min(d.page+1,10000));setStatus(d.new+" nuevos · "+(d.last?"Recorrido completo":"Página "+(d.page+1)));onSynced();}catch(e){setStatus(e instanceof Error?e.message:"No se pudo consultar.");}finally{setBusy(false);}}
 return <div className="bne-info"><strong>Recepción BNE</strong>
 <p>{auto?.enabled?"Recepción autónoma programada en el servidor (independiente del navegador).":auto?.worker_enabled?"Recepción autónoma disponible, requiere activación de Administración.":"Recepción autónoma deshabilitada en el servidor."}</p>
 {auto&&<p>Estado: {auto.status} · {auto.last_success_at?"Última consulta "+new Date(auto.last_success_at).toLocaleString("es-CL"):"Sin consulta exitosa registrada"}</p>}
 <div className="nw-row"><button type="button" className="nw-btn" disabled={busy||!auto||(!auto.worker_enabled&&!auto.enabled)} onClick={()=>void toggle()}>{auto?.enabled?"Pausar recepción autónoma":"Activar recepción autónoma"}</button><button type="button" className="nw-btn" disabled={busy} onClick={()=>void once()}>Sincronizar página {page+1}</button></div>
 <p role="status">{busy?"Consultando…":status}</p></div>;
}
