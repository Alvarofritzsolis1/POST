import {pdfName} from "./javiera-pdf-name";
import {useState} from "react";
import {request,requestResponse} from "./api";

type Company = {name:string;rut:string;specialty:string;address:string;email:string;administrator:string;complaint_contact:string};
const fields = [{key:"specialty",label:"Rubro"},{key:"address",label:"Domicilio"},
  {key:"email",label:"Correo electrónico"},{key:"administrator",label:"Organismo administrador Ley 16.744"},{key:"complaint_contact",label:"Persona designada para prevención y recepción de denuncias"}] as const;

export default function JavieraRegulation({dossier,disabled}:{dossier:string;disabled:boolean}){
  const [data,setData]=useState<Company|null>(null);
  const [otherMeasures,setOtherMeasures]=useState("");
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [open,setOpen]=useState(false);
  const path="/javiera/studio/dossiers/"+encodeURIComponent(dossier)+"/regulation";
  async function load(){
    setBusy(true);setError("");setConfirmed(false);setOtherMeasures("");
    try{setData(await request<Company>(path));setOpen(true)}
    catch(e){setError(e instanceof Error?e.message:"No se pudo cargar la empresa.")}
    finally{setBusy(false)}
  }
  async function download(){
    if(!data||!confirmed||otherMeasures.trim().length<2||busy||disabled)return;
    setBusy(true);setError("");
    try{
      const response=await requestResponse(path+"/pdf",{method:"POST",body:JSON.stringify({
        specialty:data.specialty,address:data.address,email:data.email,
        administrator:data.administrator,complaint_contact:data.complaint_contact,other_measures:otherMeasures,fewer_than_ten:confirmed
      })});
      if(!response.headers.get("Content-Type")?.includes("application/pdf"))throw new Error("La respuesta no contiene el PDF.");
      const url=URL.createObjectURL(await response.blob());
      const a=document.createElement("a");a.href=url;a.download=pdfName("Reglamento interno",data.name);a.click();
      window.setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(e){setError(e instanceof Error?e.message:"No se pudo generar el reglamento.")}
    finally{setBusy(false)}
  }
  return <section className="js-panel">
    <div className="js-work-head"><div><h2>Reglamento interno de higiene y seguridad</h2>
      <small>Documento completo · para empresas con menos de 10 trabajadores</small></div>
      <button disabled={busy||disabled} onClick={()=>open?setOpen(false):void load()}>{open?"Cerrar":"Preparar reglamento"}</button>
    </div>
    {error&&<p role="alert" className="js-error">{error}</p>}
    {open&&data&&<fieldset className="js-fieldset" disabled={busy||disabled}>
      <p><strong>{data.name}</strong> · {data.rut||"RUT pendiente en la ficha de empresa"}</p>
      <div className="js-fields">{fields.map(f=><label className="js-form-label" key={f.key}>{f.label}
        <input value={data[f.key]||""} maxLength={f.key==="complaint_contact"?120:240} type={f.key==="email"?"email":"text"} onChange={e=>{setData({...data,[f.key]:e.target.value});setConfirmed(false)}}/></label>)}</div>
      <label className="js-form-label">Otras medidas de prevención del acoso y violencia<input maxLength={60} value={otherMeasures} placeholder="Ej. Canal confidencial; o Ninguna adicional" onChange={e=>setOtherMeasures(e.target.value)}/></label>
      <label className="js-checkbox"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>
        Confirmo que la empresa tiene menos de diez trabajadores y que este reglamento y la persona designada corresponden a su situación.</label>
      <p className="js-note">La descarga no acredita entrega ni firma. Registra la recepción cuando se realice.</p>
      <button className="primary" disabled={!confirmed||otherMeasures.trim().length<2||!data.rut||fields.some(f=>!data[f.key]?.trim())} onClick={()=>void download()}>Descargar reglamento completo</button>
    </fieldset>}
  </section>
}
