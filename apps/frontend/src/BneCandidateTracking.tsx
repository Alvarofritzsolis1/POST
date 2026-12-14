import {useState} from "react";
import {net,change} from "./networkApi";

const labels={received:"Recibido",reviewed:"Evaluado",shortlisted:"Preseleccionado",contacted:"Contactado",interviewed:"Entrevistado",approved:"Aprobado",documents:"Documentación",entered:"Ingreso informado",discarded:"Descartado"} as const;
type Stage=keyof typeof labels;
const next:Record<Stage,Stage[]>={received:["reviewed","discarded"],reviewed:["shortlisted","discarded"],shortlisted:["contacted","discarded"],contacted:["interviewed","discarded"],interviewed:["approved","discarded"],approved:["documents","discarded"],documents:["entered","discarded"],entered:[],discarded:["reviewed"]};
type History={revision:number;stage:Stage;note:string;actor:string;at:string};
type Tracking={stage:Stage;revision:number;history:History[];history_truncated?:boolean};
type Doc={id:number;type:string;name:string};
export default function BneCandidateTracking({requirementId,personId,page,bneStage,contractStarted,contractFields,onChanged}:{requirementId:string;personId:number;page:number;bneStage:unknown;contractStarted?:boolean;contractFields:unknown[];onChanged:(stage:Stage,at:string|null)=>void}){
 const [tracking,setTracking]=useState<Tracking|null>(null),[stage,setStage]=useState<Stage>("received"),[note,setNote]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[docs,setDocs]=useState<Doc[]|null>(null);
 const base="/bne/requirements/"+encodeURIComponent(requirementId)+"/candidates/"+personId;
 const url=base+"/tracking?page="+page;
 function apply(data:Tracking){setTracking(data);setStage(data.stage);}
 async function load(){setBusy(true);setError("");try{apply(await net<Tracking>(url));}catch(e){setError(e instanceof Error?e.message:"No se pudo consultar.");}finally{setBusy(false);}}
 async function save(){if(!tracking||busy)return;setBusy(true);setError("");try{const saved=await change<Tracking>(url,{revision:tracking.revision,stage,note},"PUT");apply(saved);setNote("");const latest=saved.history.find(h=>h.revision===saved.revision);onChanged(saved.stage,latest?.at||null);}catch(e){setError(e instanceof Error?e.message:"No se pudo guardar.");}finally{setBusy(false);}}
 async function documents(){setBusy(true);setError("");try{setDocs((await net<{rows:Doc[]}>(base+"/documents")).rows);}catch(e){setError(e instanceof Error?e.message:"No se pudo consultar documentos.");}finally{setBusy(false);}}
 return <section className="bne-tracking" aria-label="Seguimiento interno del postulante">
 <p>Etapa BNE: {typeof bneStage==="string"||typeof bneStage==="number"?String(bneStage):"Sin información"} · Contrato BNE: {contractStarted?"Iniciado":"Sin contrato informado"}</p>
 {contractStarted&&<dl>{["Firma empleador","Firma trabajador","Paso contrato","Estado contractual"].map((label,i)=><div key={label}><dt>{label}</dt><dd>{typeof contractFields[i]==="boolean"?(contractFields[i]?"Sí":"No"):typeof contractFields[i]==="number"||typeof contractFields[i]==="string"?String(contractFields[i]):"No informado"}</dd></div>)}</dl>}
 <div className="nw-row"><button type="button" className="nw-btn" disabled={busy} onClick={()=>void load()}>{tracking?"Actualizar seguimiento":"Ver ficha y seguimiento"}</button><button type="button" className="nw-btn" disabled={busy} onClick={()=>void documents()}>Ver documentos BNE</button></div>
 {error&&<p role="alert">{error}</p>}
 {docs&&<div><strong>Documentos adjuntos en BNE</strong>{docs.length===0?<p>Sin documentos adjuntos.</p>:<ul>{docs.map((d,i)=><li key={String(d.id)+":"+i}>{d.type} — {d.name} {Number.isSafeInteger(d.id)&&d.id>0&&<a className="nw-btn" href={"/api/v1/network"+base+"/documents/"+d.id} download>Descargar adjunto</a>}</li>)}</ul>}</div>}
 {tracking&&<div><strong>Etapa GALANT: {labels[tracking.stage]}</strong><p>Registro de coordinación interna. Las notas no se envían al trabajador ni a BNE. Para contactar al postulante usa WhatsApp o correo.</p>
 <div className="nw-row"><label>Etapa <select value={stage} disabled={busy} onChange={e=>setStage(e.target.value as Stage)}>{[tracking.stage,...next[tracking.stage]].map(s=><option key={s} value={s}>{labels[s]}</option>)}</select></label></div>
 <label>Nota de gestión<textarea maxLength={1000} value={note} disabled={busy} onChange={e=>setNote(e.target.value)} placeholder="Registra contacto, acuerdo o evidencia; no incluyas RUT ni datos sensibles."/></label>
 <button type="button" className="nw-btn" disabled={busy||(stage===tracking.stage&&!note.trim())} onClick={()=>void save()}>Guardar seguimiento</button>
 {tracking.history_truncated&&<p>Se muestran los últimos 100 registros.</p>}<ol>{tracking.history.map(h=><li key={h.revision}><strong>{labels[h.stage]}</strong> · {h.actor} · {new Date(h.at).toLocaleString("es-CL")}<p>{h.note}</p></li>)}</ol></div>}
 </section>;
}
