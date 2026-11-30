import {useEffect} from "react";
import {createPortal} from "react-dom";
import {CheckCircle2, ShieldAlert, X} from "lucide-react";

type Props = {message:string; error:boolean; onDismiss:()=>void};

export default function JavieraNotice({message, error, onDismiss}:Props) {
  useEffect(()=>{
    if (!message || error) return;
    const timer = window.setTimeout(onDismiss, 9000);
    return ()=>window.clearTimeout(timer);
  }, [message, error, onDismiss]);
  if (!message) return null;
  return createPortal(<div className={"jv-feedback-toast "+(error ? "error" : "success")} role={error ? "alert" : "status"}>
    {error ? <ShieldAlert size={22}/> : <CheckCircle2 size={22}/>}
    <div><strong>{error ? "Revisa este resultado" : "Listo"}</strong><p>{message}</p></div>
    <button type="button" aria-label="Cerrar aviso" onClick={onDismiss}><X size={18}/></button>
  </div>, document.body);
}
