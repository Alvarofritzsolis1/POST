import {useEffect,useState} from "react";
import {request} from "./api";
import "./javiera-studio.css";
import type {Catalog} from "./javiera-studio-types";

export default function JavieraCatalog({onLogout}:{onLogout:()=>void}){
  const [formats,setFormats]=useState<Catalog[]>([]);
  const [error,setError]=useState(false);
  useEffect(()=>{
    request<Catalog[]>("/javiera/studio/catalog").then(setFormats).catch(()=>setError(true));
  },[]);
  return <main className="js-studio">
    <header className="js-top"><strong>JAVIERA · Catálogo</strong><button onClick={onLogout}>Cerrar sesión</button></header>
    <div className="js-page">
      <h1>Formatos de documentos</h1>
      <p>Consulta de campos y apartados. La emisión es directa desde el expediente.</p>
      {error&&<p role="alert">No se pudo cargar el catálogo.</p>}
      <details className="js-panel"><summary>Inducción de empresas contratistas · versión 2026</summary>
        <p>Formato maestro de 13 páginas. Razón social, RUT, representante legal y RUT, dirección, correo, teléfono y especialidad. Los PTS y la evaluación se completan manualmente.</p></details>
      {formats.filter(d=>d.code!=="induction").map(d=><details className="js-panel" key={d.code}>
        <summary>{d.title}</summary>
        <ul>{d.fields.map(f=><li key={f.key}>{f.label}</li>)}</ul>
        {d.required_sections?.map(name=><p key={name}>{name}</p>)}
      </details>)}
    </div>
  </main>
}

