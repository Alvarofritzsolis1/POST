import {useState} from "react";
import {request} from "./api";

export default function JavieraOriginalPreview({code,dossier}:{code:string;dossier:string}){
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function openReference(){
    if(busy)return;
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite las ventanas emergentes para comparar.");return}
    tab.opener=null;
    setBusy(true);setError("");
    try{
      const record=await request<{revision:number}>("/javiera/v166/dossiers/"+encodeURIComponent(dossier));
      const csrf=document.cookie.split("; ").find(c=>c.startsWith("galant_post_csrf="))?.split("=")[1]||"";
      const res=await fetch("/api/v1/javiera/v166/preview",{method:"POST",credentials:"include",cache:"no-store",
        headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},
        body:JSON.stringify({code,dossier_id:dossier,expected_revision:record.revision})});
      if(!res.ok||!res.headers.get("content-type")?.includes("application/pdf")){
        const result=await res.json().catch(()=>null);
        const reason=result?.detail?.reason||result?.detail;
        throw new Error(typeof reason==="string"?reason:"Revisa la selección y los datos del expediente original.");
      }
      const url=URL.createObjectURL(await res.blob());
      tab.location.href=url;window.setTimeout(()=>URL.revokeObjectURL(url),120000);
    }catch(e){tab.close();setError(e instanceof Error?e.message:"No se pudo abrir la referencia.")}
    finally{setBusy(false)}
  }
  return <div><button type="button" onClick={()=>void openReference()} disabled={busy}>
    {busy?"Preparando referencia…":"Ver PDF del expediente"}</button>
    <small style={{display:"block"}}>Formato vigente, sin cambios del borrador</small>
    {error&&<div role="alert" className="js-error">{error}</div>}</div>
}
