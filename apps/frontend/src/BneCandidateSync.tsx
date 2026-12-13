import {useEffect,useRef,useState} from "react";
import {change} from "./networkApi";
type SyncResult={new:number;seen:number;page:number;last:boolean};
export default function BneCandidateSync({requirementId,onSynced}:{requirementId:string;onSynced:()=>void}){
 const [enabled,setEnabled]=useState(false),[status,setStatus]=useState(""),[busy,setBusy]=useState(false);
 const callback=useRef(onSynced);callback.current=onSynced;
 const cursor=useRef(0);
 useEffect(()=>{
  if(!enabled)return;
  let active=true,timer:number|undefined;
  async function tick(){
   if(!active)return;
   if(document.hidden){timer=window.setTimeout(()=>void tick(),60000);return;}
   setBusy(true);
   try{
    const data=await change<SyncResult>("/bne/requirements/"+encodeURIComponent(requirementId)+"/sync-candidates?page="+cursor.current,{});
    if(!active)return;
    cursor.current=data.last?0:Math.min(data.page+1,10000);
    setStatus("Última consulta "+new Date().toLocaleTimeString("es-CL")+" · "+data.new+" nuevos · página "+(data.page+1)+(data.last?" · recorrido completo":""));
    callback.current();
   }catch(e){if(active){setStatus(e instanceof Error?e.message:"No se pudo sincronizar.");setEnabled(false);}}
   finally{if(active){setBusy(false);timer=window.setTimeout(()=>void tick(),60000);}}
  }
  void tick();
  return()=>{active=false;if(timer!==undefined)window.clearTimeout(timer);setBusy(false);};
 },[enabled,requirementId]);
 return <div className="bne-info"><strong>Recepción periódica BNE</strong><p>Consulta una página por minuto mientras este panel esté abierto y visible. Registra candidatos nuevos sin duplicar su historial. No funciona con el navegador cerrado.</p><button type="button" className="nw-btn" onClick={()=>setEnabled(v=>!v)}>{enabled?"Detener recepción":"Activar recepción"}</button><p role="status">{busy?"Consultando BNE…":status||"Recepción desactivada"}</p></div>;
}
