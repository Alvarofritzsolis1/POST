import { useRef, useState, type FormEvent } from "react";
import { Send, Sparkles } from "lucide-react";
import { change, type Requirement } from "./networkApi";
import SocialPoster, { type SocialPosterHandle } from "./NetworkSocialPoster";
import { errorText } from "./NetworkUI";
import "./network-quick-premium.css";

export function NetworkPublicationForm({ requirement, done }: {
  requirement: Requirement;
  done: (message: string, value: Requirement) => void;
}) {
  const canReturn = requirement.facebook?.can_prepare &&
    !requirement.items.some((item) => item.awards.some((award) => award.state !== "revoked"));
  const [location, setLocation] = useState(requirement.public_location);
  const [mode, setMode] = useState<"publish" | "return" | "register">(
    requirement.facebook?.can_prepare ? "publish" : "register",
  );
  const [reason, setReason] = useState("");
  const [url, setUrl] = useState("");
  const [summary, setSummary] = useState(requirement.public_summary);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestionInfo, setSuggestionInfo] = useState("");
  const [pane, setPane] = useState<"fields" | "preview">("fields");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const poster = useRef<SocialPosterHandle>(null);
  const submitting = useRef(false);
  const storedImage = requirement.poster_available && location.trim() === requirement.public_location
    ? "/api/v1/network/requirements/" + requirement.id + "/poster?v=" + requirement.version
    : undefined;

  async function suggestSummary() {
    if (suggesting || busy) return;
    setSuggesting(true); setSuggestionInfo(""); setError("");
    try {
      const result = await change<{suggestion: string; source: string; needs_detail?: boolean; detail_question?: string}>("/requirements/summary-suggestion", {
        site_id: requirement.site_id, specialty: requirement.specialty, description: requirement.description,
      });
      setSummary(result.suggestion);
      setSuggestionInfo(result.needs_detail ? result.detail_question || "Revisa si faltan detalles antes de publicar."
        : result.source === "ia" ? "Propuesta IA · revisar antes de publicar." : "Redacción automática · revisar antes de publicar.");
    } catch (cause) { setError(errorText(cause)); }
    finally { setSuggesting(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setError("");
    submitting.current = true;
    setBusy(true);
    try {
      const path = "/requirements/" + requirement.id;
      if (mode === "return") {
        const result = await change<Requirement>(path + "/return", {version: requirement.version, reason});
        done("Solicitud devuelta al residente.", result);
        return;
      }
      if (mode === "register") {
        const result = await change<Requirement>(path + "/facebook/register", {version: requirement.version, url});
        done("Aviso registrado manualmente.", result);
        return;
      }
      const reviewed = poster.current?.reviewedContent();
      if (!reviewed) throw new Error("La vista previa todavía no está lista.");
      const result = await change<Requirement>(path + "/facebook/publish", {
        version: requirement.version,
        public_location: location.trim(),
        public_summary: summary.trim(),
        poster_data: reviewed.image,
        approved_caption: reviewed.caption,
      });
      done("Aviso en cola. El estado se actualizará cuando responda Meta.", result);
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return <form className="nw-form nq-form" onSubmit={(event) => void submit(event)}>
    <div className="nq-mobile-tabs" role="group" aria-label="Secciones del aviso">
      <button type="button" className={pane === "fields" ? "active" : ""} aria-pressed={pane === "fields"}
        onClick={() => setPane("fields")}>Datos</button>
      <button type="button" className={pane === "preview" ? "active" : ""} aria-pressed={pane === "preview"}
        onClick={() => setPane("preview")}>{mode === "publish" ? "Vista previa" : "Detalle"}</button>
    </div>
    <section className={"nq-main" + (pane === "fields" ? " nq-mobile-active" : "")} aria-label="Datos del aviso">
      <div className="nq-head"><b>{requirement.specialty}</b></div>
      <span>{requirement.site}</span>
      <div className="nq-description">
        <b>Labores registradas · uso interno</b>
        <p>{requirement.description || "Sin descripción registrada."}</p>
      </div>
      <div className="nq-actions" role="group" aria-label="Acción sobre el aviso">
        {requirement.facebook?.can_prepare && <>
          <button type="button" className="nw-btn" disabled={busy} aria-pressed={mode === "publish"}
            onClick={() => { setMode("publish"); setError(""); }}>Preparar publicación</button>
          {canReturn && <button type="button" className="nw-btn" disabled={busy} aria-pressed={mode === "return"}
            onClick={() => { setMode("return"); setError(""); }}>Devolver al residente</button>}
        </>}
        {requirement.facebook?.can_register && <button type="button" className="nw-btn" disabled={busy}
          aria-pressed={mode === "register"} onClick={() => { setMode("register"); setError(""); }}>
          Ya publiqué en Facebook
        </button>}
      </div>
      {mode === "return" && <div className="nq-field nq-description">
        <label htmlFor="nq-return-reason">Motivo de la devolución</label>
        <textarea id="nq-return-reason" required minLength={3} maxLength={2000} value={reason} disabled={busy}
          onChange={(event) => setReason(event.target.value)} />
      </div>}
      {mode === "register" && <div className="nq-field">
        <label htmlFor="nq-post-url">Enlace directo al aviso de Facebook</label>
        <input id="nq-post-url" type="url" required maxLength={1000} value={url} disabled={busy}
          onChange={(event) => setUrl(event.target.value)} />
      </div>}
      {mode === "publish" && <>
        <div className="nq-field">
          <label htmlFor="nq-review-location">Comuna o sector aproximado</label>
          <input id="nq-review-location" value={location} required minLength={3} maxLength={120} disabled={busy}
            onChange={(event) => setLocation(event.target.value)} />
        </div>
        <div className="nq-field nq-description">
          <label htmlFor="nq-review-summary">Resumen público</label>
          <button type="button" className="nw-btn" disabled={busy || suggesting} onClick={() => void suggestSummary()}><Sparkles size={15}/> {suggesting ? "Generando…" : "Generar resumen con IA"}</button>
          <textarea id="nq-review-summary" value={summary} required minLength={8} maxLength={400} disabled={busy || suggesting}
            onChange={(event) => setSummary(event.target.value)} />
          <small className="nq-soft">{suggestionInfo || "Incluye únicamente las labores que se pueden difundir."}</small>
        </div>
      </>}
    </section>
    <section className={"nq-preview" + (pane === "preview" ? " nq-mobile-active" : "")} aria-label="Vista previa del aviso">
      {mode === "return" ? <p>El residente podrá corregir esta solicitud y reenviarla con el mismo identificador.</p>
        : mode === "register" ? <p>El aviso quedará asociado al requerimiento como registro manual.</p>
        : <SocialPoster ref={poster} enabled compact siteId={requirement.site_id} requirementId={requirement.id} specialty={requirement.specialty}
        publicLocation={location} publicSummary={summary} savedImage={storedImage}
        start={requirement.start_date_pending ? "" : requirement.start_date} />}
    </section>
    <div className="nq-footer">
      <div aria-live="polite">
        {error ? <p className="nq-error" role="alert">{error}</p>
          : <small>{mode === "register" ? "Verifica en Facebook que el enlace corresponda a esta solicitud."
            : mode === "return" ? "El motivo se añadirá al historial de la solicitud."
            : requirement.facebook?.enabled ? "Revisa el texto y la fotografía antes de enviar."
            : "La conexión de publicación con Facebook está desactivada."}</small>}
      </div>
      <div className="nq-actions">
        <button className="nw-btn nw-primary" type="submit" disabled={busy || suggesting || (mode === "publish"
          ? !requirement.facebook?.enabled || location.trim().length < 3 || summary.trim().length < 8
          : mode === "return" ? reason.trim().length < 3 : !url.trim())}>
          <Send size={16} aria-hidden="true" /> {busy ? "Guardando…" : mode === "return" ? "Confirmar devolución"
            : mode === "register" ? "Registrar publicación" : "Publicar en Facebook"}
        </button>
      </div>
    </div>
  </form>;
}
