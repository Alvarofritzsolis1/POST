import {useState} from "react";
import {request} from "./api";

const excluded:Record<string,string>={
  labor_contract:"el vínculo laboral",transfer_addendum:"la fecha de traslado",
  sworn_declaration:"el motivo de la declaración",internal_rules_receipt:"la versión del reglamento",
  pts:"la actividad personalizada",pts_receipt:"la versión del PTS",induction:"los temas personalizados"
};

export default function JavieraOriginalPreview({code,dossier,id,revision,locked}:{code:string;dossier:string;id:string;revision:number;locked:boolean}){
  const [busy,setBusy]=useState<"book"|"record"|null>(null);
  const [error,setError]=useState("");
  async function openReference(book:boolean){
    if(busy||(book&&locked))return;
    const tab=window.open("about:blank","_blank");
    if(!tab){setError("Permite las ventanas emergentes para comparar.");return}
    tab.opener=null;
    setBusy(book?"book":"record");setError("");
    try{
      const record=book?null:await request<{revision:number}>("/javiera/v166/dossiers/"+encodeURIComponent(dossier));
      const csrf=document.cookie.split("; ").find(c=>c.startsWith("galant_post_csrf="))?.split("=")[1]||"";
      const endpoint=book?"/api/v1/javiera/studio/drafts/"+encodeURIComponent(id)+"/original-pdf":"/api/v1/javiera/v166/preview";
      const res=await fetch(endpoint,{method:"POST",credentials:"include",cache:"no-store",
        headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},
        body:JSON.stringify(record?{code,dossier_id:dossier,expected_revision:record.revision}:{expected_revision:revision})});
      if(!res.ok||!res.headers.get("content-type")?.includes("application/pdf")){
        const result=await res.json().catch(()=>null);
        const reason=result?.detail?.reason||result?.detail;
        throw new Error(typeof reason==="string"?reason:"Revisa la selección y los datos del expediente original.");
      }
      const url=URL.createObjectURL(await res.blob());
      tab.location.href=url;window.setTimeout(()=>URL.revokeObjectURL(url),120000);
    }catch(e){tab.close();setError(e instanceof Error?e.message:"No se pudo abrir la referencia.")}
    finally{setBusy(null)}
  }
  return <div className="js-original">
    <button type="button" onClick={()=>void openReference(true)} disabled={!!busy||locked}>
      {busy==="book"?"Preparando formato…":"PDF con formato del libro"}</button>
    <button type="button" onClick={()=>void openReference(false)} disabled={!!busy}>
      {busy==="record"?"Abriendo expediente…":"Ver PDF del expediente"}</button>
    <small>{locked?"Guarda los cambios antes de usar el formato del libro. ": "El libro usa los datos vinculados de la revisión "+revision+". "}
      Conserva el diseño de la plantilla. No incorpora los bloques, tablas ni campos personalizados del editor.
      {excluded[code]&&<> Tampoco incluye {excluded[code]} del borrador. </>}
      El expediente muestra su versión sin cambios del borrador.</small>
    {error&&<div role="alert" className="js-error">{error}</div>}</div>
}
