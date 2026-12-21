import {lazy, Suspense, useState} from "react";
import "./javiera-entry.css";
const JavieraWorkbookAdmin=lazy(()=>import("./JavieraWorkbookAdmin"));
const JavieraSimple=lazy(()=>import("./JavieraSimple"));
const JavieraStudio=lazy(()=>import("./JavieraStudio"));
const JavieraLegacy=lazy(()=>import("./JavieraLegacy"));

/**
 * La edición de Excel sigue en Administración.
 * Todas las altas documentales usan exclusivamente javiera_local_*,
 * NUNCA /ops/contractors ni /ops/workers.
 * Los expedientes y emisiones anteriores permanecen en la base de datos.
 */
export default function Javiera(props:{configuration?:boolean;onBack?:()=>void;onConfig?:()=>void}){
  const [studio,setStudio]=useState(false);
  const [designCode,setDesignCode]=useState<string>();
  const legacy=new URLSearchParams(window.location.search).get("legacy")==="1";
  return <Suspense fallback={<div role="status">Abriendo Proyecto Javiera…</div>}>
    {studio?<JavieraStudio key={props.configuration?"formats":"documents"} initialView={props.configuration?"formats":"select"} initialCode={designCode} onBack={()=>setStudio(false)}/>:<>
    {!props.configuration&&<div className="javiera-editor-entry"><button type="button" onClick={()=>setStudio(true)}>Abrir nuevo centro de edición</button></div>}
    {props.configuration
      ? <JavieraWorkbookAdmin onBack={props.onBack||(()=>window.history.back())} onDesign={code=>{setDesignCode(code);setStudio(true);}}/>
      : legacy?<JavieraLegacy {...props}/>
      : <JavieraSimple onBack={props.onBack} onConfig={props.onConfig}/>}</>}
  </Suspense>;
}

