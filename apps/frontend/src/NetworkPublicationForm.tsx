import { useRef, useState, type FormEvent } from "react";
import { Send } from "lucide-react";
import { change, type Requirement } from "./networkApi";
import SocialPoster, { type SocialPosterHandle } from "./NetworkSocialPoster";
import { errorText } from "./NetworkUI";
import "./network-quick-premium.css";

export function NetworkPublicationForm({ requirement, done }: {
  requirement: Requirement;
  done: (message: string, value: Requirement) => void;
}) {
  const [location, setLocation] = useState(requirement.public_location);
  const [summary, setSummary] = useState(requirement.public_summary);
  const [pane, setPane] = useState<"fields" | "preview">("fields");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const poster = useRef<SocialPosterHandle>(null);
  const submitting = useRef(false);
  const storedImage = requirement.poster_available && location.trim() === requirement.public_location
    ? "/api/v1/network/requirements/" + requirement.id + "/poster?v=" + requirement.version
    : undefined;

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setError("");
    submitting.current = true;
    setBusy(true);
    try {
      const reviewed = poster.current?.reviewedContent();
      if (!reviewed) throw new Error("La vista previa todavía no está lista.");
      const result = await change<Requirement>("/requirements/" + requirement.id + "/facebook/publish", {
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

  return <form className="nw-form nq-form" onSubmit={(event) => void publish(event)}>
    <div className="nq-mobile-tabs" role="group" aria-label="Secciones del aviso">
      <button type="button" className={pane === "fields" ? "active" : ""} aria-pressed={pane === "fields"}
        onClick={() => setPane("fields")}>Datos</button>
      <button type="button" className={pane === "preview" ? "active" : ""} aria-pressed={pane === "preview"}
        onClick={() => setPane("preview")}>Vista previa</button>
    </div>
    <section className={"nq-main" + (pane === "fields" ? " nq-mobile-active" : "")} aria-label="Datos del aviso">
      <div className="nq-head"><b>{requirement.specialty}</b></div>
      <span>{requirement.site}</span>
      <div className="nq-description">
        <b>Labores registradas · uso interno</b>
        <p>{requirement.description || "Sin descripción registrada."}</p>
      </div>
      <div className="nq-field">
        <label htmlFor="nq-review-location">Comuna o sector aproximado</label>
        <input id="nq-review-location" value={location} required minLength={3} maxLength={120} disabled={busy}
          onChange={(event) => setLocation(event.target.value)} />
      </div>
      <div className="nq-field nq-description">
        <label htmlFor="nq-review-summary">Resumen público</label>
        <textarea id="nq-review-summary" value={summary} required minLength={8} maxLength={400} disabled={busy}
          onChange={(event) => setSummary(event.target.value)} />
        <small className="nq-soft">Incluye únicamente las labores que se pueden difundir.</small>
      </div>
    </section>
    <section className={"nq-preview" + (pane === "preview" ? " nq-mobile-active" : "")} aria-label="Vista previa del aviso">
      <SocialPoster ref={poster} enabled compact siteId={requirement.site_id} requirementId={requirement.id} specialty={requirement.specialty}
        publicLocation={location} publicSummary={summary} savedImage={storedImage}
        start={requirement.start_date_pending ? "" : requirement.start_date} />
    </section>
    <div className="nq-footer">
      <div aria-live="polite">
        {error ? <p className="nq-error" role="alert">{error}</p>
          : <small>{requirement.facebook?.enabled ? "Revisa el texto exacto y la fotografía antes de enviarlos a Meta."
            : "La conexión de publicación con Facebook está desactivada."}</small>}
      </div>
      <div className="nq-actions">
        <button className="nw-btn nw-primary" disabled={busy || !requirement.facebook?.enabled ||
          location.trim().length < 3 || summary.trim().length < 8} type="submit">
          <Send size={16} aria-hidden="true" /> {busy ? "Encolando…" : "Publicar en Facebook"}
        </button>
      </div>
    </div>
  </form>;
}
