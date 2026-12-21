import {useRef, useState} from "react";
import {Download, Settings2, X} from "lucide-react";
import "./javiera-settings.css";

export default function JavieraStudioSettings(){
  const dialog=useRef<HTMLDialogElement>(null);
  const [role,setRole]=useState("");
  const [full,setFull]=useState(false);
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  async function download(){
    if(busy||(full&&!confirmed))return;
    setBusy(true);setError("");setMessage("Preparando los archivos…");
    try{
      const params=new URLSearchParams();
      if(role.trim())params.set("role",role.trim());
      if(full){params.set("full","true");params.set("confirm","true")}
      const res=await fetch("/api/v1/javiera/studio/export?"+params.toString(),{credentials:"include",cache:"no-store"});
      if(res.status===401)window.dispatchEvent(new Event("galant-session-ended"));
      if(!res.ok||!res.headers.get("content-type")?.includes("application/zip")){
        const result=await res.json().catch(()=>null);
        throw new Error(typeof result?.detail==="string"?result.detail:"No se pudo preparar el ZIP. Revisa tu acceso e intenta nuevamente.");
      }
      const file=await res.blob();
      if(await file.slice(0,2).text()!=="PK")throw new Error("La descarga está incompleta. Intenta nuevamente.");
      const url=URL.createObjectURL(file);
      const a=document.createElement("a");
      a.href=url;a.download=full?"javiera-interno.zip":"javiera-revision.zip";
      document.body.append(a);a.click();a.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url),60000);
      setMessage("Descarga iniciada. Abre el ZIP y revisa LEEME.txt e inventario.json.");
    }catch(e){setMessage("");setError(e instanceof Error?e.message:"No se pudo descargar el archivo.")}
    finally{setBusy(false);setConfirmed(false)}
  }
  return <>
    <button type="button" onClick={()=>{setFull(false);setConfirmed(false);setMessage("");setError("");dialog.current?.showModal()}}>
      <Settings2 size={16}/>Configuración
    </button>
    <dialog className="javiera-export" ref={dialog} aria-labelledby="javiera-export-title"
      onCancel={e=>{if(busy)e.preventDefault()}}>
      <div className="js-work-head"><h2 id="javiera-export-title">Descargar datos de Javiera</h2>
        <button type="button" disabled={busy} aria-label="Cerrar configuración" onClick={()=>dialog.current?.close()}><X size={16}/></button>
      </div>
      <p>El ZIP reúne las matrices, formatos, plantillas, controles y ejemplos de IRL y PTS por cargo. Cada ejemplo señala los campos vacíos y su origen.</p>
      <fieldset disabled={busy}>
        <label className="js-form-label">Cargo opcional
          <input value={role} maxLength={160} placeholder="Todos los cargos" onChange={e=>{setRole(e.target.value);setConfirmed(false);setMessage("")}}/>
        </label>
        <small>Escribe Carpintero para revisar sus riesgos y medidas. Las plantillas generales se incluyen siempre.</small>
        <label className="js-form-label">Tipo de descarga
          <select value={full?"interno":"revision"} onChange={e=>{setFull(e.target.value==="interno");setConfirmed(false);setMessage("")}}>
            <option value="revision">Para revisión externa · recomendado</option>
            <option value="interno">Uso interno · incluye datos personales</option>
          </select>
        </label>
        {full?<label className="js-checkbox"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>Confirmo que usaré esta copia con información personal solo internamente.</label>:
          <p>Se omiten las identidades y los valores personales de las fichas. Revisa los textos libres antes de compartir el ZIP porque pueden contener datos personales.</p>}
      </fieldset>
      <small>Se excluyen firmas, credenciales y archivos binarios. Esta descarga sirve para análisis y no permite restaurar el sistema.</small>
      {error&&<div role="alert" className="js-error">{error}</div>}
      <p role="status">{message}</p>
      <button type="button" className="primary" disabled={busy||(full&&!confirmed)} onClick={()=>void download()}>
        <Download size={16}/>{busy?"Preparando…":"Descargar ZIP"}
      </button>
    </dialog>
  </>
}
