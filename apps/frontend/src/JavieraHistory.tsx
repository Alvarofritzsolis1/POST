import {useState} from "react";
import {request} from "./api";

type Entry={id:string;code:string;issued_at:string};
type History={issues:Entry[];legacy_issues:Entry[];batches:{id:string;codes:string[];created_at:string;has_pdf:boolean}[]};

export default function JavieraHistory({dossier=""}:{dossier?:string}){
  const [data,setData]=useState<History>();
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function load(){
    setBusy(true);setError("");
    try{setData(await request<History>("/javiera/v166/history?dossier_id="+encodeURIComponent(dossier)))}
    catch{setError("No se pudo cargar el historial. Vuelve a intentarlo.")}
    finally{setBusy(false)}
  }
  const link=(path:string,code:string,date:string)=><a key={path} href={"/api/v1/javiera/"+path+"/pdf"}
    target="_blank" rel="noopener noreferrer">{code.toUpperCase()} · {new Date(date).toLocaleString("es-CL")}</a>;
  return <details className="js-history" onToggle={e=>{if(e.currentTarget.open)void load()}}>
    <summary>Historial de emisiones</summary>
    {busy&&<p>Cargando…</p>}{error&&<p role="alert">{error}</p>}
    {data&&<>
      {data.issues.map(r=>link("v166/issues/"+r.id,r.code,r.issued_at))}
      {data.batches.filter(b=>b.has_pdf).map(b=>link("v166/batches/"+b.id,b.codes.join(" · "),b.created_at))}
      {!dossier&&data.legacy_issues.map(r=>link("issued/"+r.id,r.code,r.issued_at))}
      {!data.issues.length&&!data.batches.length&&(dossier||!data.legacy_issues.length)&&<p>Sin emisiones.</p>}
    </>}
  </details>
}
