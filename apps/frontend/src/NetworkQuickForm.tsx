import { useEffect, useRef, useState, type FormEvent } from "react";
import { AlertCircle, CalendarDays, CheckCircle2, ChevronDown, FileText, MapPin, Send, Sparkles } from "lucide-react";
import { change, type Catalog, type Requirement } from "./networkApi";
import { todayISO, errorText } from "./NetworkUI";
import { NetworkSpecialtyPicker } from "./NetworkSpecialtyPicker";
import { initialRecruitmentSummary, recruitmentOptions } from "./networkRecruitmentCatalog";
import SocialPoster, { type SocialPosterHandle } from "./NetworkSocialPoster";
import "./network-quick-premium.css";

/** Compact publication flow. Nonessential programming remains in the full editor. */
const QUICK_PARTS = ["Instalaciones", "Terminaciones", "Estructura", "Obras exteriores", "Otras"];

const normalize = (s: string) =>
  s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

const CATEGORY_WORDS: Record<string, RegExp> = {
  electricidad: /electri|tablero|cablead|conexion electrica|luminaria/,
  pintura: /pintur|pintar|pintado|esmalte|latex/,
  carpinteria: /carpinter|puertas de madera|muebl|tabiqueria madera/,
  gasfiteria: /gasfiter|sanitari|alcantarill|tuber|griferia|agua potable/,
  albañileria: /albanil|ladrillo|mortero|mamposteria/,
};
function category(s: string) {
  return Object.entries(CATEGORY_WORDS).find(([, pattern]) => pattern.test(normalize(s)))?.[0] ?? "";
}
/** Only flag a clear one-trade contradiction. Do not silently rewrite either field. */
function contradiction(specialty: string, notes: string) {
  const specified = category(specialty);
  const described = Object.entries(CATEGORY_WORDS)
    .filter(([, re]) => re.test(normalize(notes))).map(([name]) => name);
  return specified && described.length === 1 && described[0] !== specified
    ? described[0] : "";
}
function labelForCategory(name: string) {
  return { electricidad: "electricidad", pintura: "pintura", carpinteria: "carpintería",
    gasfiteria: "gasfitería", albañileria: "albañilería" }[name] || name;
}
function StateMark({ ok, pending }: {ok: boolean; pending?: string}) {
  return <span className={"nq-state " + (ok ? "valid" : "invalid")} aria-label={ok ? "Campo correcto" : "Campo pendiente"}>
    {ok ? <CheckCircle2 size={14} aria-hidden="true"/> : <AlertCircle size={14} aria-hidden="true"/>}
    {ok ? "Correcto" : pending || "Pendiente"}
  </span>;
}

export function NetworkQuickForm({
  catalog,
  done,
}: {
  catalog: Catalog;
  done: (message: string, req?: Requirement) => void;
}) {
  const sites = catalog.sites.filter((s) => s.editable && s.network_active !== false);
  const key = useRef(crypto.randomUUID());
  const posterEditor = useRef<SocialPosterHandle>(null);
  const submitting = useRef(false);
  const roleRef = useRef<HTMLDivElement>(null);
  const [selectedSite, setSelectedSite] = useState<string | null>(null);
  const site = selectedSite === null ? sites[0] : sites.find((option) => option.id === selectedSite);
  const siteId = site?.id ?? "";
  const [specialty, setSpecialty] = useState("");
  const [summary, setSummary] = useState("");
  const [publicSummary, setPublicSummary] = useState("");
  const [copyEdited, setCopyEdited] = useState(false);
  const [copyNeedsReview, setCopyNeedsReview] = useState(false);
  const [copySource, setCopySource] = useState("");
  const [copyBusy, setCopyBusy] = useState(false);
  const [copyError, setCopyError] = useState("");
  const [detailQuestion, setDetailQuestion] = useState("");
  const [proposal, setProposal] = useState<{source: string; text: string} | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const proposalSource = JSON.stringify([siteId, specialty, summary]);
  const [start, setStart] = useState("");
  const [priority, setPriority] = useState("normal");
  const [parts, setParts] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [locationEdit, setLocationEdit] = useState<string | null>(null);
  const publicLocation = locationEdit ?? site?.public_location ?? "";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [confirmedMismatch, setConfirmedMismatch] = useState(false);
  const [mobilePane, setMobilePane] = useState<"fields" | "preview">("fields");
  const [expandedMore, setExpandedMore] = useState(false);

  const tradeOk = specialty.trim().length >= 2;
  const descriptionOk = summary.trim().length >= 8;
  const copyOk = publicSummary.trim().length >= 8 && publicSummary.trim().length <= 400 && !copyNeedsReview;
  const locationOk = publicLocation.trim().length >= 3 && !/\d/.test(publicLocation);
  const siteOk = Boolean(siteId);
  const mismatch = contradiction(specialty, summary);
  const reviewOk = !mismatch || confirmedMismatch;
  const pending = [!siteOk, !tradeOk, !descriptionOk, !reviewOk]
    .filter(Boolean).length;
  const canPublish = pending === 0;

  // An immediate, conservative preview avoids blocking the resident on Ollama.
  // The model may offer better wording later, but manual edits always take priority.
  function localCopyDraft(source: string) {
    const concise = source.replace(/\s+/g, " ").trim().replace(/[.:;,\s]+$/, "");
    if (/^(?:realizar\s+)?pintura\s+(?:en\s+)?exterior(?:es)?$/i.test(concise)) {
      return "Trabajos de pintura en exteriores.";
    }
    if (/^(?:realizar\s+)?pintura\s+(?:en\s+)?interior(?:es)?$/i.test(concise)) {
      return "Trabajos de pintura en interiores.";
    }
    const plain = concise.replace(/^realizar\s+/i, "");
    const sentence = plain === plain.toUpperCase() ? plain.toLocaleLowerCase("es-CL") : plain;
    return sentence ? sentence[0].toLocaleUpperCase("es-CL") + sentence.slice(1).slice(0, 218) + "." : "";
  }

  // Debounced, bounded model call. Never overwrite edits made by the resident.
  useEffect(() => {
    if (copyEdited) return;
    setCopyBusy(false);
    setCopyError("");
    if (!siteId || !tradeOk || !descriptionOk) {
      setPublicSummary(tradeOk ? initialRecruitmentSummary(specialty) : "");
      setCopySource(tradeOk ? "Borrador inicial · agrega las labores reales" : "");
      setDetailQuestion("");
      return;
    }
    let active = true;
    setPublicSummary(localCopyDraft(summary));
    setCopySource("Redacción inicial · en revisión");
    const timer = window.setTimeout(() => {
      setCopyBusy(true);
      setCopyError("");
      void change<{
        suggestion: string; source: string; needs_detail: boolean; detail_question: string;
      }>("/requirements/summary-suggestion", {
        site_id: siteId, specialty: specialty.trim(), description: summary.trim(),
      }).then((result) => {
        if (!active) return;
        setPublicSummary(result.suggestion);
        setDetailQuestion(result.needs_detail ? result.detail_question : "");
        setCopySource(result.source === "ia" ? "Propuesta de IA · editable" : "Redacción automática · editable");
      }).catch(() => {
        if (!active) return;
        setPublicSummary(localCopyDraft(summary));
        setCopySource("Redacción inicial · editable");
        setCopyError("No se pudo completar la sugerencia de IA. Puedes editar el resumen.");
      }).finally(() => { if (active) setCopyBusy(false); });
    }, 1000);
    return () => { active = false; window.clearTimeout(timer); };
  }, [siteId, specialty, summary, copyEdited, tradeOk, descriptionOk]);

  async function regenerate() {
    setRegenerating(true);
    setCopyError("");
    setProposal(null);
    try {
      const result = await change<{ suggestion: string }>("/requirements/summary-suggestion", {
        site_id: siteId, specialty: specialty.trim(), description: summary.trim(),
      });
      setProposal({source: proposalSource, text: result.suggestion});
    } catch (cause) {
      setCopyError(errorText(cause));
    } finally {
      setRegenerating(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const intent = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") || "published";
    setSubmitted(true);
    setError("");
    if (intent !== "draft" && !canPublish) {
      setError("Revisa los campos marcados en rojo antes de enviar.");
      setMobilePane("fields");
      requestAnimationFrame(() => {
        const field = !siteOk ? document.getElementById("nq-site")
          : !tradeOk ? roleRef.current?.querySelector("input")
          : !descriptionOk ? document.getElementById("nq-summary")
          : document.querySelector<HTMLInputElement>(".nq-mismatch input");
        field?.focus();
      });
      return;
    }
    if (!siteOk || (intent === "draft" && !tradeOk)) {
      setError("Selecciona la obra y escribe al menos el oficio para guardar."); return;
    }
    submitting.current = true;
    setBusy(true);
    try {
      const effectiveStart = start || todayISO();
      let poster = "";
      let imageNotice = "";
      if (tradeOk && locationOk && posterEditor.current) {
        try {
          poster = await posterEditor.current.exportJpeg();
        } catch {
          imageNotice = " La imagen no se pudo preparar. Gestión puede reemplazarla.";
        }
      }
      const response = await change<Requirement>("/requirements", {
        site_id: siteId,
        specialty: specialty.trim(),
        title: (title.trim() || "Contratistas de " + specialty.trim()).slice(0, 180),
        description: summary.trim(),
        public_summary: copyEdited || copyOk ? publicSummary.trim() : "",
        priority,
        workers: 1,
        // Existing scheduling and item matching require dates. The pending flag
        // prevents exposing a synthetic date as a confirmed user decision.
        start_date: effectiveStart,
        start_date_pending: !start,
        end_date: effectiveStart,
        deadline: effectiveStart,
        items: (parts.length ? parts : [specialty.trim()]).map((name) => ({
          name, description: summary.trim(), quantity: 1, unit: "gl",
          start_date: effectiveStart, end_date: effectiveStart,
          notes: start
            ? "Partida preliminar: precisar programación antes de adjudicar."
            : "Fecha pendiente: coordinar programación antes de adjudicar.",
        })),
        publish_to_facebook: false,
        review_requested: true,
        public_location: publicLocation.trim(),
        poster_data: poster,
        state: intent,
        client_key: key.current,
      });
      done((intent === "draft" ? "Borrador guardado." : "Necesidad enviada a gestión.") + imageNotice, response);
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  return (
    <form noValidate className="nw-form nq-form" onSubmit={(event) => void submit(event)}>
      <div className="nq-mobile-tabs" role="group" aria-label="Secciones de creación">
        <button type="button" className={mobilePane === "fields" ? "active" : ""}
          aria-pressed={mobilePane === "fields"} onClick={() => setMobilePane("fields")}>1. Necesidad</button>
        <button type="button" className={mobilePane === "preview" ? "active" : ""}
          aria-pressed={mobilePane === "preview"} onClick={() => setMobilePane("preview")}>2. Vista previa</button>
      </div>
      <section className={"nq-main" + (mobilePane === "fields" ? " nq-mobile-active" : "")}
        aria-label="Datos de la necesidad">
        <div className="nq-head"><b>Datos de la necesidad</b></div>
        <div className="nq-field">
          <label htmlFor="nq-site">Obra <StateMark ok={siteOk}/></label>
          {sites.length === 1
            ? <div className="nq-fixed-site">{sites[0].name}</div>
            : <select id="nq-site" value={siteId}
                aria-invalid={!siteOk} onChange={(event) => {
                  setSelectedSite(event.target.value);
                  setLocationEdit(null);
                  if (copyEdited) setCopyNeedsReview(true);
                }}>
              <option value="">Seleccionar obra</option>
              {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
            </select>}
        </div>
        <div ref={roleRef} className="nq-field">
          <NetworkSpecialtyPicker value={specialty}
            onChange={(value) => {
              setSpecialty(value); setConfirmedMismatch(false);
              setDetailQuestion("");
              if (copyEdited) setCopyNeedsReview(true);
            }}
            suggestions={recruitmentOptions(catalog.specialties)} invalid={submitted && !tradeOk}/>
          <div className="nq-field-progress"><StateMark ok={tradeOk}/></div>
        </div>
        <div className="nq-field nq-description">
          <label htmlFor="nq-summary">¿Qué trabajos se realizarán? <StateMark ok={descriptionOk}/></label>
          <textarea id="nq-summary" aria-label="¿Qué trabajos se realizarán?" value={summary} maxLength={2500} rows={2}
            aria-invalid={submitted && !descriptionOk}
            onChange={(e) => {
              setSummary(e.target.value);
              setDetailQuestion("");
              setConfirmedMismatch(false);
              if (copyEdited) setCopyNeedsReview(true);
              if (!copyEdited) { setPublicSummary(""); setCopySource(""); }
            }}
            placeholder="Ej. Instalación y pintura de fachadas exteriores en edificios."/>
          <small className="nq-soft">Indica las labores reales. El anuncio se actualizará automáticamente.</small>
        </div>
        <div className="nq-copy">
          <div className="nq-copy-title">
            <label htmlFor="nq-public-copy"><Sparkles size={15}/> Resumen para Facebook
              {copyOk && detailQuestion
                ? <span className="nq-copy-basic" role="status">Información básica</span>
                : <StateMark ok={copyOk} pending="Por revisar"/>}</label>
            <button type="button" disabled={!siteOk || !tradeOk || !descriptionOk || copyBusy || regenerating}
              onClick={() => void regenerate()}
              aria-label="Volver a mejorar el resumen con IA">
              <Sparkles size={14}/> {copyBusy || regenerating ? "Mejorando…" : "Regenerar con IA"}
            </button>
          </div>
          <textarea id="nq-public-copy" rows={2} maxLength={400}
            aria-invalid={submitted && !copyOk}
            value={publicSummary}
            onChange={(e) => {
              setPublicSummary(e.target.value); setCopyEdited(true); setCopyNeedsReview(false); setCopyBusy(false);
              setCopySource("Editado por ti"); setCopyError("");
            }}
            placeholder={copyBusy ? "Mejorando las labores…" : "Selecciona el oficio para comenzar"}/>
          <div className="nq-copy-foot">
            <small>{copyNeedsReview ? "El oficio o las labores cambiaron. Revisa el resumen editado." : (copyError || copySource || "Basado en la descripción, sin inventar datos.")}</small>
            <small>{publicSummary.length}/400</small>
          </div>
          {proposal?.source === proposalSource && <div className="nq-detail-tip" role="status">
            <p>{proposal.text}</p>
            <button type="button" className="nw-btn" onClick={() => {
              setPublicSummary(proposal.text);
              setCopyEdited(true);
              setCopyNeedsReview(false);
              setCopySource("Propuesta revisada");
              setProposal(null);
            }}>Usar propuesta</button>
          </div>}
          {detailQuestion && <div className="nq-detail-tip" role="note">
            <span className="nq-tip-icon" aria-hidden="true">i</span>
            <span><strong>Para que el anuncio sea más específico</strong>
              <small>{detailQuestion}</small>
              <small>Agrega la respuesta a la descripción original y GALANT actualizará el resumen. No se incluirán datos supuestos.</small>
            </span>
          </div>}
        </div>
        <div className="nq-two">
          <div className="nq-field">
            <label htmlFor="nq-date"><CalendarDays size={14} aria-hidden="true"/> Inicio estimado <span className="nq-optional">Opcional</span></label>
            <input id="nq-date" aria-label="Inicio estimado" type="date" value={start} onChange={(e) => setStart(e.target.value)}/>
            <button type="button" className="nw-btn" onClick={()=>setStart(todayISO())}>Incorporación inmediata</button>
            {!start && <small className="nq-soft">Por confirmar · no se anuncia fecha</small>}
          </div>
        </div>
        <div className="nq-facebook">
          <div className="nq-field">
            <label htmlFor="nq-location"><MapPin size={14} aria-hidden="true"/> Sector aproximado
              <StateMark ok={locationOk}/></label>
            <input id="nq-location" value={publicLocation} maxLength={120}
              aria-invalid={submitted && !locationOk}
              placeholder="Ej. San Pedro de la Paz, Biobío"
              onChange={(e) => setLocationEdit(e.target.value)}/>
            <small className="nq-soft">Gestión puede completar el sector aproximado antes de difundir.</small>
          </div>
        </div>
        <details className="nq-extra" open={expandedMore} onToggle={(e) => setExpandedMore(e.currentTarget.open)}>
          <summary><span><FileText size={16}/> Opciones adicionales <small>(opcional)</small></span><ChevronDown size={15}/></summary>
          <div className="nq-extra-body">
            <label htmlFor="nq-title">Título interno personalizado <span className="nq-optional">Opcional</span></label>
            <input id="nq-title" aria-label="Título interno personalizado" value={title} maxLength={180}
              placeholder="Se genera automáticamente si lo dejas vacío"
              onChange={(e) => setTitle(e.target.value)}/>
            <label htmlFor="nq-priority">Prioridad <span className="nq-optional">Opcional</span></label>
            <select id="nq-priority" value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="normal">Normal</option><option value="high">Alta</option>
              <option value="urgent">Urgente</option>
            </select>
            <span className="nq-parts-label">Partidas clave <small>(opcional)</small></span>
            <div className="nq-part-chips" role="group" aria-label="Partidas clave">
              {QUICK_PARTS.map((part) => <button type="button" key={part}
                className={parts.includes(part) ? "active" : ""} aria-pressed={parts.includes(part)}
                onClick={() => setParts((current) => current.includes(part)
                  ? current.filter((entry) => entry !== part) : [...current, part])}>
                {parts.includes(part) ? "✓ " : "+ "}{part}
              </button>)}
            </div>
          </div>
        </details>
        {mismatch && <div className="nq-mismatch" role="alert">
          <AlertCircle size={18} aria-hidden="true"/>
          <div><strong>Revisa el oficio y la descripción</strong>
            <p>Seleccionaste {specialty}, pero el texto parece corresponder a {labelForCategory(mismatch)}.</p>
            <label><input type="checkbox" checked={confirmedMismatch}
              onChange={(e) => setConfirmedMismatch(e.target.checked)}/>
              Confirmo que ambos datos son correctos.</label>
          </div>
        </div>}
        {error && <p className="nq-error" role="alert">{error}</p>}
      </section>
      <section className={"nq-preview" + (mobilePane === "preview" ? " nq-mobile-active" : "")}
        aria-label="Vista previa de Facebook">
        <SocialPoster ref={posterEditor} compact enabled siteId={siteId} specialty={specialty}
          publicLocation={publicLocation} publicSummary={publicSummary} start={start}/>
      </section>
      <div className="nq-footer">
        <div className={"nq-progress " + (canPublish ? "ready" : "pending")} aria-live="polite">
          {canPublish ? <CheckCircle2 size={19} aria-hidden="true"/> : <AlertCircle size={19} aria-hidden="true"/>}
          <div><strong>{canPublish ? "Lista para enviar" : pending + (pending === 1 ? " dato pendiente" : " datos pendientes")}</strong>
            <small>{canPublish ? "Gestión revisará el aviso antes de difundirlo." : "Completa lo marcado en rojo."}</small></div>
        </div>
        <div className="nq-actions">
          <button type="submit" value="draft" className="nw-btn" disabled={busy}>Guardar borrador</button>
          <button type="submit" value="published" className="nw-btn nw-primary" disabled={busy || !sites.length}>
            <Send size={16}/> {busy ? "Guardando…" : "Enviar a gestión"}
          </button>
        </div>
      </div>
    </form>
  );
}
