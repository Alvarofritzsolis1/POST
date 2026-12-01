import { useRef, useState } from "react";
import { Trash2 } from "lucide-react";
import { change } from "./networkApi";
import { errorText } from "./NetworkUI";

export default function DeleteContractorProfile({id, name, onRemoved}: {
  id: string; name: string; onRemoved: () => void;
}) {
  const [confirm, setConfirm] = useState(false);
  const [word, setWord] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  async function remove() {
    if (word !== "ELIMINAR" || lock.current) return;
    lock.current = true; setBusy(true); setError("");
    try {
      await change("/contractors-directory/" + encodeURIComponent(id), undefined, "DELETE");
      window.dispatchEvent(new CustomEvent("galant-contractor-removed", {detail: id}));
      onRemoved();
    } catch (err) { setError(errorText(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <section className="nw-delete-section" style={{marginTop:24, paddingTop:16, borderTop:"1px solid #d9dfe0"}}>
    <h3>Eliminar ficha</h3>
    {!confirm ? <button type="button" className="nw-btn nw-request-delete" onClick={()=>setConfirm(true)}>
      <Trash2 size={16}/> Eliminar ficha e historial</button> : <>
      <p>Se eliminará permanentemente de GALANT la ficha de {name}, sus mensajes y seguimientos locales. No se puede deshacer. No elimina conversaciones de Meta.</p>
      <label>Escribe ELIMINAR para confirmar
        <input aria-label="Confirmar eliminación de ficha" value={word} onChange={e=>setWord(e.target.value)} disabled={busy}/>
      </label>
      {error && <p role="alert">{error}</p>}
      <div className="nw-row nw-wrap">
        <button type="button" className="nw-btn" disabled={busy} onClick={()=>{setConfirm(false);setWord("");setError("");}}>Cancelar</button>
        <button type="button" className="nw-btn nw-request-delete" disabled={busy||word!=="ELIMINAR"} onClick={()=>void remove()}>{busy?"Eliminando…":"Eliminar definitivamente"}</button>
      </div>
    </>}
  </section>;
}
