import {useId, useState} from "react";
import {change, type SearchOutcome, type Requirement, type EntryDocument} from "./networkApi";
import {errorText, dateTime} from "./NetworkUI";

const labels = {draft:"Correo preparado · no enviado", sent:"Envío registrado", received:"Documentación recibida", reviewed:"Revisión registrada"};
export default function EntryDocuments({requirement, outcome, canReview, update}: {
  requirement: Requirement; outcome: SearchOutcome; canReview: boolean; update: (next: SearchOutcome) => void;
}) {
  return <section className="nwc-track" aria-label="Documentación de ingreso">
    <h3>Documentación de ingreso</h3>
    <p>Independiente de la búsqueda. La revisión no autoriza el ingreso a obra.</p>
    {outcome.confirmed.filter(row => row.id).map(row => <DocumentCard key={row.id + ":" + (outcome.entry_documents?.[row.id!]?.revision ?? 0)}
      requirement={requirement} candidate={row} document={outcome.entry_documents?.[row.id!]} canReview={canReview} update={update}/>)}
  </section>;
}
function DocumentCard({requirement, candidate, document, canReview, update}: {
  requirement: Requirement; candidate: SearchOutcome["confirmed"][number]; document?: EntryDocument; canReview: boolean; update:(next:SearchOutcome)=>void;
}) {
  const formId = useId();
  const [email,setEmail] = useState(document?.email ?? "");
  const [link,setLink] = useState(document?.link ?? "");
  const [notes,setNotes] = useState(document?.notes ?? "");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  async function save(action:"prepare"|"sent"|"received"|"reviewed") {
    if(busy) return;
    if(action !== "prepare" && !window.confirm("¿Confirmas que esta etapa se realizó realmente?")) return;
    setBusy(true); setError("");
    try {
      const next=await change<SearchOutcome>("/requirements/"+encodeURIComponent(requirement.id)+"/entry-documents/"+encodeURIComponent(candidate.id!),
        {action, revision:document?.revision??0, email, link, notes},"PUT");
      update(next); window.dispatchEvent(new Event("galant-network-changed"));
    } catch(e) {setError(errorText(e));} finally {setBusy(false);}
  }
  const subject="Documentación de ingreso · "+requirement.site+" · "+requirement.specialty;
  const body=document ? ["Estimado/a "+candidate.name+",","Solicitamos completar la documentación de ingreso para "+requirement.site+".","Enlace: "+document.link,document.notes,"Saludos cordiales."].join("\n\n") : "";
  return <div className="nwc-track" style={{marginTop:12}}>
    <strong>{candidate.name}</strong><p>{document ? labels[document.status] : "Pendiente de solicitud"}</p>
    {document && <small>{document.actor} · {dateTime(document.at)}</small>}
    {canReview && (!document || document.status==="draft") && <form className="nwc-trackfields" onSubmit={e=>{e.preventDefault();void save("prepare");}}>
      <div><label htmlFor={formId+"-email"}>Correo del contratista</label>
        <input id={formId+"-email"} type="email" required value={email} maxLength={150} onChange={e=>setEmail(e.target.value)}/></div>
      <div><label htmlFor={formId+"-link"}>Enlace HTTPS autorizado</label>
        <input id={formId+"-link"} type="url" required value={link} maxLength={1500} onChange={e=>setLink(e.target.value)}/></div>
      <div><label htmlFor={formId+"-notes"}>Indicaciones</label>
        <textarea id={formId+"-notes"} aria-label="Indicaciones" value={notes} maxLength={600} onChange={e=>setNotes(e.target.value)}/></div>
      <button className="nw-btn" disabled={busy} type="submit">Preparar correo</button>
    </form>}
    {canReview && document && <div className="nwc-trackactions">
      {document.status==="draft" && <><a className="nw-btn" href={"mailto:"+encodeURIComponent(document.email)+"?subject="+encodeURIComponent(subject)+"&body="+encodeURIComponent(body)}>Abrir correo para enviar</a><button disabled={busy} onClick={()=>void save("sent")}>Registrar envío</button></>}
      {document.status==="sent" && <button disabled={busy} onClick={()=>void save("received")}>Registrar recepción</button>}
      {document.status==="received" && <button disabled={busy} onClick={()=>void save("reviewed")}>Registrar revisión</button>}
    </div>}
    {error && <p role="alert" className="nwc-error">{error}</p>}
  </div>;
}
