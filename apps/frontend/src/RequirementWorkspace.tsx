import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import DeleteContractorProfile from "./DeleteContractorProfile";
import {
  ArrowRight, Check, CheckCircle2, CircleAlert, Clock3, Mail, Phone, MessageCircle,
  ExternalLink, FileText, Facebook, Filter, LoaderCircle, MessageSquare,
  RefreshCw, Search, Users, BriefcaseBusiness, Trash2
} from "lucide-react";
import PersonAvatar from "./PersonAvatar";
import EntryDocuments from "./EntryDocuments";
import ManagementAssignment from "./ManagementAssignment";
import RequirementCandidateChat from "./RequirementCandidateChat";
import { change, net, type Capacity, type Requirement, type SearchOutcome } from "./networkApi";
import { dateText, errorText } from "./NetworkUI";
import "./requirement-workspace.css";

type Stage = "suggested" | "interested" | "contacted" | "evaluating" | "selected" | "discarded";
const REVIEW_STAGES = [
  ["incomplete", "Completar ficha"], ["ready", "Por aprobar"], ["enabled", "Entregados a obra"],
  ["selected", "Seleccionados"], ["confirmed", "Confirmados"], ["hold", "En espera"],
] as const;
type ReviewStage = typeof REVIEW_STAGES[number][0] | "archived";
const EVALUATION_FIELDS = [
  ["skill", "Dominio del oficio"], ["experience", "Experiencia comprobada"],
  ["quality", "Calidad de trabajos y referencias"], ["coordination", "Capacidad de coordinación"],
] as const;
type Evaluation = Partial<Record<typeof EVALUATION_FIELDS[number][0], string>>;
type Ratings = Partial<Record<typeof EVALUATION_FIELDS[number][0], number>>;
type Decision = "evaluate" | "approve" | "hold" | "reopen" | "select" | "confirm" | "withdraw";
type Tracking = { stage: Stage; review_stage: ReviewStage; review: {evaluate?: { evidence: Evaluation; ratings?: Ratings; score?: number }} | null; note: string; follow_up_on: string | null; version: number; updated_at: string | null };
type Candidate = {
  id: string; source: string; name: string; name_opt_out: boolean; company: string; trades: string[];
  type: string; entity_type: string; workers: number | null; availability: string;
  work_area: string; experience: string; phone: string; email: string;
  phone_opt_out: boolean; email_opt_out: boolean;
  contact_action: string; contact_source: {phone:string;email:string};
  last_inbound_at: string | null; linked: boolean;
  profile: { summary: string; percent: number; missing: string[] };
  fit: { compatibility: number | null; data_coverage: number; reasons: string[]; missing: string[] };
  tracking: Tracking; my_interest: boolean; profile_revision: string;
  worksite_interest?: {name: string; at: string}[];
  handoff?: {completed:number;total:number;missing:string[]};
  evaluation_score?: number|null;
};
type CapacityMatch = { id: string; score: number; reasons: string[]; capacity: Capacity };
type Comment = { id: string; name: string; picture_url: string | null; body: string;
  classification: string; review_state: string; posted_at: string; identity_confirmed: boolean };
type CandidatesResponse = {
  requirement_version: number;
  search_outcome: SearchOutcome | null;
  confirmed_candidates: { id: string; name: string; specialty: string }[];
  requirement_id: string; candidates: Candidate[]; candidate_total: number;
  source_limited: boolean; capacities: CapacityMatch[]; comments: Comment[];
  classification_warning: string | null;
  summary: Record<Stage, number>;
  review_counts: Record<typeof REVIEW_STAGES[number][0], number> & {archived?: number};
};
const STAGES: { value: Stage; label: string }[] = [
  { value: "suggested", label: "Sugerido" },
  { value: "interested", label: "Interesado confirmado" },
  { value: "contacted", label: "Contactado" },
  { value: "evaluating", label: "En evaluación" },
  { value: "selected", label: "Preseleccionado" },
  { value: "discarded", label: "Descartado" },
];
const stageLabel = (stage: Stage) => STAGES.find(s => s.value === stage)?.label || "Sugerido";
const init = (candidate: Candidate | undefined) => ({
  stage: candidate?.tracking.stage || "suggested" as Stage,
  note: candidate?.tracking.note || "",
  follow_up_on: candidate?.tracking.follow_up_on || "",
});
const easyDate = (value: string) => /^\d{4}-\d{2}-\d{2}$/.test(value) ? dateText(value) : value || "Por confirmar";

export default function RequirementWorkspace({
  requirement, children, onCapacity, onEdit, onReviewPublication, onDelete, deleting, deleteError, canDeleteContact = false, canReview, canDecide, resident, userId,
}: {
  requirement: Requirement;
  children: ReactNode;
  onCapacity: (candidate: CapacityMatch) => void;
  onEdit: () => void;
  onReviewPublication?: () => void;
  onDelete?: () => void;
  deleting?: boolean;
  deleteError?: string;
  canDeleteContact?: boolean;
  canReview: boolean;
  canDecide: boolean;
  resident: boolean;
  userId: string;
}) {
  const [tab, setTab] = useState<"candidates" | "facebook" | "admin">("candidates");
  const [data, setData] = useState<CandidatesResponse | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [chatLeadId, setChatLeadId] = useState("");
  const [chatDraftDirty, setChatDraftDirty] = useState(false);
  useEffect(() => {
    window.dispatchEvent(new CustomEvent("galant-network-chat-draft", { detail: chatDraftDirty }));
    return () => { window.dispatchEvent(new CustomEvent("galant-network-chat-draft", { detail: false })); };
  }, [chatDraftDirty]);
  const [showBoard, setShowBoard] = useState(false);
  const [layout,setLayout] = useState<"all"|"profile"|"chat">("all");
  const [reviewFilter, setReviewFilter] = useState<ReviewStage | null>(null);
  const [query, setQuery] = useState("");
  const [stageFilter, setStageFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [closing, setClosing] = useState(false);
  const [justClosed, setJustClosed] = useState(false);
  const [form, setForm] = useState<{stage:Stage; note:string; follow_up_on:string}>({stage:"suggested", note:"", follow_up_on:""});

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const next = await net<CandidatesResponse>("/requirements/" + encodeURIComponent(requirement.id) + "/candidates?limit=150");
      setData(next);
      setSelectedId(prev => prev && next.candidates.some(candidate => candidate.id === prev) ? prev : (next.candidates[0]?.id || ""));
      setError("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [requirement.id]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const removed = (event: Event) => {
      const id = (event as CustomEvent<string>).detail;
      setData(prev => prev ? {...prev, candidates: prev.candidates.filter(c => c.id !== id)} : prev);
      setSelectedId(prev => prev === id ? "" : prev);
      setChatLeadId(prev => prev === id ? "" : prev);
      void load(true);
    };
    window.addEventListener("galant-contractor-removed", removed);
    return () => window.removeEventListener("galant-contractor-removed", removed);
  }, [load]);
  const candidates = data?.candidates || [];
  const selected = candidates.find(candidate => candidate.id === selectedId);
  const formChanged = !!selected && (
    form.stage !== selected.tracking.stage ||
    form.note !== selected.tracking.note ||
    form.follow_up_on !== (selected.tracking.follow_up_on || "")
  );
  useEffect(() => {
    setForm(init(selected));
  }, [selected?.id, selected?.tracking.version]);

  useEffect(() => {
    const sync = () => {
      if (!document.hidden && !formChanged && !saving) void load(true);
    };
    const timer = window.setInterval(sync, 15000);
    window.addEventListener("focus", sync);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", sync);
    };
  }, [load, formChanged, saving]);

  const filtered = useMemo(() => candidates.filter(candidate => {
    const text = [candidate.name, candidate.company, ...candidate.trades, candidate.work_area]
      .join(" ").toLocaleLowerCase("es-CL");
    const stateOK = stageFilter === "all" ||
      (stageFilter === "linked" ? candidate.linked : candidate.tracking.stage === stageFilter);
    return stateOK && (!reviewFilter || candidate.tracking.review_stage === reviewFilter) && text.includes(query.trim().toLocaleLowerCase("es-CL"));
  }), [candidates, query, stageFilter, reviewFilter]);

  function choose(id: string) {
    if (id === selectedId) return true;
    if ((formChanged || chatDraftDirty) && !window.confirm("Hay cambios sin guardar en la ficha o en un mensaje. ¿Descartarlos?")) return;
    setSelectedId(id);
    setChatLeadId("");
    setChatDraftDirty(false);
    setNotice("");
    return true;
  }

  function confirmAbandon() {
    return (!formChanged && !chatDraftDirty) || window.confirm("Hay cambios sin guardar en la ficha o en un mensaje. ¿Descartarlos?");
  }

  async function save() {
    if (!selected || saving) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await change<Tracking>(
        "/requirements/" + encodeURIComponent(requirement.id) +
        "/candidates/" + encodeURIComponent(selected.id) + "/follow-up",
        { stage: form.stage, note: form.note.trim(), follow_up_on: form.follow_up_on || null,
          version: selected.tracking.version }, "PUT"
      );
      setData(prev => prev ? ({
        ...prev,
        candidates: prev.candidates.map(candidate => candidate.id === selected.id
          ? { ...candidate, tracking: updated } : candidate),
        summary: updated.stage === selected.tracking.stage ? prev.summary : {
          ...prev.summary,
          [selected.tracking.stage]: Math.max(0, (prev.summary[selected.tracking.stage] || 0) - 1),
          [updated.stage]: (prev.summary[updated.stage] || 0) + 1,
        },
      }) : prev);
      setNotice("Seguimiento guardado");
      window.dispatchEvent(new Event("galant-network-follow-up-saved"));
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function decide(action: Decision, evaluation?: Evaluation, reason?: string, ratings?: Ratings) {
    if (!selected || saving) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const tracking = await change<Tracking>(
        "/requirements/" + encodeURIComponent(requirement.id) + "/candidates/" +
        encodeURIComponent(selected.id) + "/decision",
        { action, evaluation, reason, ratings, version: selected.tracking.version }, "PUT",
      );
      setData(prev => {
        if (!prev) return prev;
        const stage = selected.tracking.review_stage;
        const counts = { ...prev.review_counts };
        if (stage !== tracking.review_stage) {
          counts[stage] = Math.max(0, (counts[stage] ?? 0) - 1);
          counts[tracking.review_stage] = (counts[tracking.review_stage] ?? 0) + 1;
        }
        const confirmed = prev.confirmed_candidates.filter(candidate => candidate.id !== selected.id);
        if (tracking.review_stage === "confirmed") {
          confirmed.push({ id: selected.id, name: selected.name, specialty: selected.trades.join(", ") });
        }
        return { ...prev, review_counts: counts, confirmed_candidates: confirmed, candidates: prev.candidates.map(candidate =>
          candidate.id === selected.id ? { ...candidate, tracking, evaluation_score: tracking.review?.evaluate?.score ?? candidate.evaluation_score } : candidate) };
      });
      setReviewFilter(current => current && tracking.review_stage);
      setNotice(action === "approve" ? "Contacto entregado a obra" : "Decisión registrada");
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function markInterest() {
    if (!selected || saving) return;
    setSaving(true);
    setError("");
    try {
      const result = await change<{ interested: boolean }>(
        "/requirements/" + encodeURIComponent(requirement.id) + "/candidates/" +
        encodeURIComponent(selected.id) + "/interest", { interested: !selected.my_interest }, "PUT",
      );
      setData(prev => prev ? { ...prev, candidates: prev.candidates.map(candidate =>
        candidate.id === selected.id ? { ...candidate, my_interest: result.interested } : candidate) } : prev);
      setNotice(result.interested ? "Interés personal registrado" : "Interés personal retirado");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function correctProfile(field: string, value: string, evidence: string) {
    if (!selected || saving) return;
    setSaving(true);
    setError("");
    try {
      await change("/requirements/" + encodeURIComponent(requirement.id) + "/candidates/" +
        encodeURIComponent(selected.id) + "/profile", {
        field, value, evidence, revision: selected.profile_revision,
      }, "PATCH");
      await load(true);
      setNotice("Dato de la ficha actualizado");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  const outcome = data?.search_outcome ?? requirement.search_outcome;
  const confirmed = data?.confirmed_candidates ?? [];
  const activeStep = outcome ? "closed" :
    (["confirmed", "selected", "enabled"] as const).find(stage => !!data?.review_counts[stage]) ??
    requirement.search_stage;
  async function closeSearch(reason: string) {
    setSaving(true);
    setError("");
    try {
      const outcome = await change<SearchOutcome>(
        "/requirements/" + encodeURIComponent(requirement.id) + "/search-closure",
        { outcome: confirmed.length ? "agreement" : "no_agreement",
          confirmed_ids: confirmed.map(candidate => candidate.id),
          reason: reason.trim() || null, version: data?.requirement_version ?? requirement.version }, "PUT",
      );
      setData(prev => prev ? { ...prev, search_outcome: outcome } : prev);
      setClosing(false);
      setJustClosed(true);
      setNotice("Búsqueda finalizada");
      setChatLeadId("");
      void load(true);
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      throw new Error(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function acknowledgeClosure() {
    setSaving(true);
    setError("");
    try {
      const updated = await change<SearchOutcome>(
        "/requirements/" + encodeURIComponent(requirement.id) + "/search-closure/review", undefined, "PUT",
      );
      setData(prev => prev ? { ...prev, search_outcome: updated } : prev);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  const openChat = selected && chatLeadId === selected.id;
  const chat = openChat && <RequirementCandidateChat key={selected.id} userId={userId} requirementId={requirement.id}
    leadId={selected.id} name={selected.name}
    contactMissing={!selected.phone && !selected.email && !selected.phone_opt_out && !selected.email_opt_out}
    onBack={() => { if (confirmAbandon()) { setChatLeadId(""); setChatDraftDirty(false); } }}
    onDraftDirty={setChatDraftDirty}/>;

  return <div className="nwc-shell">
    <div className="nwc-topline">
      <div className="nwc-titleline">
        <span className="nwc-symbol"><BriefcaseBusiness size={22}/></span>
        <div>
          <span className="nwc-eyebrow">CENTRO DE SEGUIMIENTO · {requirement.site}</span>
          <h2>{requirement.title}</h2>
          <p>{requirement.specialty} · Inicio {requirement.start_date_pending ? "por confirmar" : dateText(requirement.start_date)}</p>
        </div>
      </div>
      <div className="nwc-header-actions">
        <span className={"nwc-priority " + (requirement.priority === "urgent" || requirement.priority === "high" ? "is-urgent" : "")}>
          {requirement.priority === "urgent" ? "Urgente" : requirement.priority === "high" ? "Alta prioridad" : requirement.priority === "low" ? "Baja prioridad" : "Normal"}
        </span>
        {onReviewPublication && <button className="nwc-ghost" type="button"
          onClick={() => { if (confirmAbandon()) onReviewPublication(); }}>
          <Facebook size={16} aria-hidden="true"/> Gestionar aviso
        </button>}
        {requirement.editable && <button className="nwc-ghost" type="button" onClick={() => { if (confirmAbandon()) onEdit(); }}><FileText size={16}/> Editar solicitud</button>}

      </div>
    </div>
    {requirement.return_reason && <div className="nwc-warning" role="status">
      <strong>Solicitud devuelta para corregir</strong>
      <p>{requirement.return_reason}</p>
    </div>}
    {!outcome && !requirement.return_reason && <div className="nwc-warning" role="status"><strong>{activeStep === "confirmed" ? "Finalizar requerimiento" : activeStep === "selected" ? "Confirmar acuerdo" : activeStep === "enabled" ? "Revisar prospectos aprobados" : requirement.state === "draft" ? "Completar y enviar solicitud" : "Gestión revisa y busca prospectos"}</strong><p>Próxima acción · {activeStep === "confirmed" || activeStep === "selected" || activeStep === "enabled" || requirement.state === "draft" ? requirement.resident : requirement.workflow_task?.owner_name || "Supervisor / Administración"}</p></div>}
    {requirement.state === "archived" && <div className="nwc-warning" role="status">Solicitud retirada de la red. Se conserva su seguimiento.</div>}
    {resident && <ol className="nwc-timeline" aria-label="Avance del requerimiento">
      {([
        ["received", "Recibido"], ["management", "En gestión"], ["enabled", "Contactos"],
        ["selected", "Selección"], ["confirmed", "Acuerdo"], ["closed", "Cierre"],
      ] as const).map(([stage, label]) => <li key={stage}
        aria-current={activeStep === stage ? "step" : undefined}>{label}</li>)}
    </ol>}
    {outcome ? <section className={"nwc-outcome" + (justClosed ? " nwc-outcome--celebrate" : "")}
      aria-label="Resultado del requerimiento" role="status">
      {justClosed && outcome.outcome === "agreement" && <span className="nwc-celebration" aria-hidden="true">
        <i/><i/><i/><i/><i/>
      </span>}
      <CheckCircle2 size={22}/>
      <div><h3>{outcome.outcome === "agreement" ? "Finalizado con acuerdo" : "Finalizado sin acuerdo"}</h3>
        {outcome.confirmed.length > 0 && <ul>{outcome.confirmed.map((candidate, index) =>
          <li key={candidate.id ?? index}>{candidate.name}{candidate.specialty && " · " + candidate.specialty}</li>)}</ul>}
        {outcome.reason && <p>{outcome.reason}</p>}
        {outcome.reviewed_at ? <p>Revisado por gestión</p> : canReview &&
          <button type="button" className="nwc-ghost" disabled={saving} onClick={() => void acknowledgeClosure()}>Marcar cierre revisado</button>}
      </div>
    </section> : canDecide && data && requirement.state === "published" &&
      <button type="button" className="nwc-ghost nwc-finish" onClick={() => { if (confirmAbandon()) setClosing(true); }}>Finalizar búsqueda</button>}
    {outcome?.outcome === "agreement" && <EntryDocuments requirement={requirement} outcome={outcome} canReview={canReview} update={next=>setData(prev=>prev ? {...prev, search_outcome:next} : prev)}/>}
    {canDeleteContact && !outcome && requirement.state === "published" && <ManagementAssignment key={requirement.id} id={requirement.id}/>}
    {closing && <SearchCloseDialog confirmed={confirmed} busy={saving} cancel={() => setClosing(false)} complete={closeSearch}/>}
    {data?.classification_warning && <div className="nwc-warning" role="status"><CircleAlert size={18}/>{data.classification_warning}</div>}
    {!outcome && <div className="nwc-kpis" aria-label="Resumen del seguimiento">
      <div><strong>{data?.candidate_total ?? "—"}</strong><span>{resident ? "Contactos aprobados" : "Prospectos"}</span></div>
      <div><strong>{data?.review_counts.enabled ?? "—"}</strong><span>Entregados a obra</span></div>
      <div><strong>{data?.review_counts.selected ?? "—"}</strong><span>Seleccionados</span></div>
      <div><strong>{data?.review_counts.confirmed ?? "—"}</strong><span>Acuerdos confirmados</span></div>
      <div><strong>{data?.capacities.length ?? "—"}</strong><span>Otras obras</span></div>
    </div>}
    <nav className="nwc-tabs" aria-label="Secciones del requerimiento">
      <button type="button" className={tab === "candidates" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("candidates"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="candidates"?"page":undefined}><Users size={17}/> Candidatos</button>
      <button type="button" className={tab === "facebook" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("facebook"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="facebook"?"page":undefined}><Facebook size={17}/> Publicación e interacciones <span>{data?.comments.length || 0}</span></button>
      <button type="button" className={tab === "admin" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("admin"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="admin"?"page":undefined}><FileText size={17}/> Partidas y documentos</button>
      <button className="nwc-refresh" type="button" onClick={() => void load()} aria-label="Actualizar candidatos" title="Actualizar candidatos"><RefreshCw size={17}/></button>
    </nav>
    {error && <div className="nwc-error" role="alert"><CircleAlert size={18}/>{error} <button type="button" onClick={() => void load()}>Reintentar</button></div>}

    {tab === "candidates" && canReview && !outcome && <>
      <button type="button" className="nwc-ghost nwc-finish" aria-pressed={showBoard}
        onClick={() => setShowBoard(visible => !visible)}>{showBoard ? "Ocultar tablero" : "Ver tablero de selección"}</button>
      {showBoard && <div className="nwc-prospect-board" aria-label="Tablero de selección">
        {REVIEW_STAGES.map(([stage, label]) => {
          const group = candidates.filter(candidate => candidate.tracking.review_stage === stage);
          return <section key={stage} aria-label={label}>
            <h3>{label} <span>{data?.review_counts[stage] ?? "—"}</span></h3>
            {group.map(candidate => <button key={candidate.id} type="button" onClick={() => {
              if (choose(candidate.id)) {
                setReviewFilter(stage);
                setShowBoard(false);
              }
            }}><strong>{candidate.name}</strong><small>{candidate.trades[0] || "Oficio por confirmar"}</small></button>)}
            {!group.length && <small>Sin prospectos</small>}
          </section>;
        })}
      </div>}
      <div className="nwc-review-steps" role="group" aria-label="Etapas de los prospectos">
      {REVIEW_STAGES.map(([stage, label]) => <button key={stage} type="button"
        aria-pressed={reviewFilter === stage} onClick={() => setReviewFilter(prev => prev === stage ? null : stage)}>
        <strong>{data?.review_counts[stage] ?? "—"}</strong>{label}
      </button>)}
      </div>
    </>}
    {tab === "candidates" && canReview && <div className="nwc-tabs" role="group" aria-label="Espacio de trabajo"><button type="button" aria-pressed={layout==="all"} onClick={()=>setLayout("all")}>Todo</button><button type="button" aria-pressed={layout==="profile"} onClick={()=>setLayout("profile")}>Ampliar evaluación</button><button type="button" disabled={!selected} aria-pressed={layout==="chat"} onClick={()=>{if(selected && confirmAbandon()){setChatLeadId(selected.id);setLayout("chat");}}}>Chat amplio</button></div>}
    {tab === "candidates" && <div className={"nwc-content" + (canReview && openChat ? " nwc-content--chat" : "") + (canReview && layout==="profile" ? " nwc-focus-profile" : canReview && layout==="chat" && openChat ? " nwc-focus-chat" : "")}>
      <section className="nwc-list" aria-label="Posibles candidatos">
        <div className="nwc-listhead">
          <div><h3>{resident ? "Contactos aprobados" : "Prospectos del requerimiento"}</h3><small>{filtered.length} perfiles visibles</small></div>
          <label className="nwc-search"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Buscar por nombre u oficio" aria-label="Buscar candidatos"/></label>
          <label className="nwc-filter"><Filter size={15}/><select value={stageFilter} onChange={e => setStageFilter(e.target.value)} aria-label="Filtrar candidatos por etapa">
            <option value="all">Todas las etapas</option>
            <option value="linked">Relacionados a la necesidad</option>
            {STAGES.map(s=><option key={s.value} value={s.value}>{s.label}</option>)}
          </select></label>
        </div>
        {loading && !data ? <div className="nwc-empty"><LoaderCircle className="nwc-spin" size={23}/> Buscando perfiles relacionados…</div> :
          filtered.length ? <div className="nwc-people">
            {filtered.map(candidate => <button type="button" key={candidate.id} className={"nwc-person" + (candidate.id === selectedId ? " selected" : "")}
              aria-pressed={candidate.id === selectedId} onClick={() => choose(candidate.id)}>
              <PersonAvatar name={candidate.name} size="md"/>
              <span className="nwc-person-body"><strong>{candidate.name}</strong>
                <small>{candidate.trades.slice(0,2).join(" · ") || "Oficio por confirmar"}</small>
                <span className="nwc-person-status">{candidate.linked && <em>Vinculado</em>}
                <em className={candidate.tracking.stage === "suggested" ? "muted" : "highlight"}>{candidate.tracking.review_stage === "archived" ? "Archivado" : REVIEW_STAGES.find(([value]) => value === candidate.tracking.review_stage)?.[1]}</em></span>
              </span>
              <span className="nwc-fit">{candidate.fit.compatibility === null ? "—" : candidate.fit.compatibility + "%"}<small>afinidad</small></span>
            </button>)}
          </div> : <div className="nwc-empty">{resident && !candidates.length ? "Gestión revisa los perfiles. Los contactos aprobados aparecerán aquí." : "No hay perfiles para este filtro."}</div>}
        {data?.source_limited && <p className="nwc-listnote">La búsqueda se limita a los 1500 contactos más recientes. Refina el alcance antes de considerar completa esta lista.</p>}
        {!!data?.capacities.length && <div className="nwc-caps">
          <h3>Contratistas disponibles en otras obras</h3>
          {data.capacities.map(match => <div className="nwc-cap" key={match.id}>
            <div><strong>{match.capacity.contractor}</strong><small>{match.capacity.site} · {match.capacity.workers} personas · {match.score}% afinidad</small></div>
            <button type="button" onClick={() => { if (confirmAbandon()) onCapacity(match); }}>Coordinar <ArrowRight size={14}/></button>
          </div>)}
        </div>}
      </section>
      <section className="nwc-profile" aria-label="Ficha del candidato">
        {openChat && !canReview ? chat :
         !selected ? <div className="nwc-empty"><Users size={30}/><strong>Selecciona un perfil</strong><span>Visualiza su ficha y registra el seguimiento sin salir de la solicitud.</span></div> : <>
          <div className="nwc-profile-top">
            <PersonAvatar name={selected.name} size="lg"/>
            <div><span className="nwc-eyebrow">FICHA DE CONTACTO · GALANCITO</span><h3>{selected.name}</h3>
              <p>{selected.company || (selected.type === "employment" ? "Busca trabajo individual" : "Ofrece servicios / modalidad por confirmar")}</p>
              <div className="nwc-chips">{selected.trades.map(t=><span key={t}>{t}</span>)}{selected.linked && <span className="is-linked"><Check size={13}/> Relacionado</span>}</div>
            </div>
            <button type="button" className="nwc-open-chat" onClick={() => {
              if (confirmAbandon()) setChatLeadId(selected.id);
            }} aria-label={"Abrir chat con " + selected.name}>
              <MessageCircle size={17}/> Chat
            </button>
          </div>
          <div className="nwc-scoreline">
            <div><strong>{selected.fit.compatibility === null ? "—" : selected.fit.compatibility + "%"}</strong><span>Compatibilidad de oficio, dotación y fecha</span></div>
            <div><strong>{selected.fit.data_coverage}%</strong><span>Criterios de comparación conocidos</span></div>
            <div><strong>{selected.profile.percent == null ? "—" : selected.profile.percent+"%"}</strong><span>Ficha profesional completada</span></div>
            <div><strong>{selected.evaluation_score == null ? "—" : selected.evaluation_score+"%"}</strong><span>Evaluación profesional</span></div>
          </div>
          <div className="nwc-profile-columns">
            <section className="nwc-profile-card"><h4><CheckCircle2 size={16}/> Coincidencias</h4>
              <ul>{selected.fit.reasons.map((reason,i)=><li key={i}>{reason}</li>)}</ul>
              {selected.fit.missing.length > 0 && <p className="nwc-softwarn"><CircleAlert size={15}/>{selected.fit.missing.join(" · ")}</p>}
            </section>
            <section className="nwc-profile-card"><h4><BriefcaseBusiness size={16}/> Datos declarados</h4>
              <dl><div><dt>Equipo</dt><dd>{selected.workers === null ? "Sin informar" : selected.workers + " persona(s)"}</dd></div>
                <div><dt>Disponibilidad</dt><dd>{easyDate(selected.availability)}</dd></div>
                <div><dt>Zona</dt><dd>{selected.work_area || "Por confirmar"}</dd></div>
              </dl>
            </section>
          </div>
          <section className="nwc-contact-block" aria-label="Datos para comunicarse con el candidato">
            <div className="nwc-contact-title"><h4><MessageCircle size={16}/> Contacto y coordinación</h4>
              <span>{selected.phone || selected.email ? "Datos disponibles" : "Faltan datos"}</span>
            </div>
            <div className="nwc-contact-grid">
              <div className={"nwc-contact-field" + (!selected.phone ? " is-pending" : "")}>
                <Phone size={18}/>
                <div><small>Teléfono / WhatsApp</small>
                  {selected.phone ? <a href={"tel:" + selected.phone}>{selected.phone}</a> :
                    <strong>{selected.phone_opt_out ? "No desea compartirlo" : "Pendiente"}</strong>}
                </div>
              </div>
              <div className={"nwc-contact-field" + (!selected.email ? " is-pending" : "")}>
                <Mail size={18}/>
                <div><small>Correo electrónico</small>
                  {selected.email ? <a href={"mailto:" + selected.email}>{selected.email}</a> :
                    <strong>{selected.email_opt_out ? "No desea compartirlo" : "Pendiente"}</strong>}
                </div>
              </div>
            </div>
            <div className="nwc-contact-next">
              <CircleAlert size={16}/>
              <span>{selected.contact_action}</span>
            </div>
          </section>
          {canReview && !!selected.worksite_interest?.length && <div className="nwc-warning" role="status"><strong>Interés de obra</strong><p>{selected.worksite_interest.map(item => item.name).join(", ")}</p></div>}
          {selected.handoff && <section className="nwc-track"><h4>Ficha esencial · {selected.handoff.completed}/{selected.handoff.total}</h4><div className="nwc-trackfields">{["Nombre","Oficio","Comuna","Experiencia","Disponibilidad","Contacto"].map(label=><span key={label} style={{color:selected.handoff!.missing.includes(label)?"#a2342c":"#087e73"}}>{selected.handoff!.missing.includes(label)?"!":"✓"} {label}</span>)}</div>{!!selected.handoff.missing.length && <button type="button" className="nwc-ghost" onClick={()=>setChatLeadId(selected.id)}>Consultar por chat</button>}</section>}
          <section className="nwc-profile-summary">
            <h4><FileText size={16}/> Resumen para el residente</h4>
            <p>{selected.profile.summary}</p>
            {selected.profile.missing.length > 0 && <details>
              <summary>Ver {selected.profile.missing.length} datos por completar</summary>
              <ul>{selected.profile.missing.map(item=><li key={item}>{item}</li>)}</ul>
            </details>}
          </section>
          {canReview && selected.tracking.review?.evaluate?.evidence &&
            (outcome || !["incomplete", "ready"].includes(selected.tracking.review_stage)) &&
            <details className="nwc-profile-extras">
              <summary>Evaluación profesional registrada</summary>
              <dl>{EVALUATION_FIELDS.map(([key, label]) => <div key={key}>
                <dt>{label}</dt><dd>{selected.tracking.review?.evaluate?.evidence[key]}</dd>
              </div>)}</dl>
            </details>}
          {!outcome && canReview && requirement.state === "published" &&
            <ProfileCorrection key={selected.id + "/" + selected.profile_revision}
              candidate={selected} busy={saving || formChanged} correct={correctProfile}/>}
          {!outcome && (resident || canDecide) && requirement.state === "published" &&
            ["enabled", "selected", "confirmed"].includes(selected.tracking.review_stage) &&
            <button type="button" className="nwc-ghost" aria-pressed={selected.my_interest} disabled={saving}
              onClick={() => void markInterest()}>{selected.my_interest ? "Retirar mi interés" : "Marcar mi interés"}</button>}
          {!outcome && (canReview || canDecide) && requirement.state === "published" &&
            <CandidateReview key={selected.id + "/" + selected.tracking.version} tracking={selected.tracking}
              canReview={canReview} canDecide={canDecide} missing={selected.handoff?.missing??[]} busy={saving || formChanged} decide={decide}/>}
          {!outcome && <form className="nwc-track nwc-followup-form" onSubmit={e => { e.preventDefault(); void save(); }}>
            <div className="nwc-trackhead"><h4><Clock3 size={17}/> Seguimiento del residente</h4><span>Solo para esta solicitud</span></div>
            <div className="nwc-trackfields">
              <label>Etapa<select value={form.stage} onChange={e => setForm(old => ({...old,stage:e.target.value as Stage}))}>{STAGES.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}</select></label>
              <label>Próxima gestión<input type="date" value={form.follow_up_on} onChange={e => setForm(old => ({...old,follow_up_on:e.target.value}))}/></label>
            </div>
            <label>Observación<textarea rows={2} maxLength={2000} value={form.note} placeholder="Ej. Confirmar disponibilidad y experiencia en obra" onChange={e => setForm(old => ({...old,note:e.target.value}))}/></label>
            <div className="nwc-trackactions"><span>{notice || "No se envían mensajes desde esta ficha."}</span>
              <button type="submit" disabled={!formChanged || saving}>{saving ? <LoaderCircle className="nwc-spin" size={16}/> : <Check size={16}/>} Guardar seguimiento</button>
            </div>
          </form>}
          {canDeleteContact && <DeleteContractorProfile key={selected.id} id={selected.id} name={selected.name} onRemoved={()=>{setNotice("Ficha e historial eliminados de GALANT.");}}/>}
        </>}
      </section>
      {canReview && chat && <aside className="nwc-profile" aria-label="Conversación del prospecto">{chat}</aside>}
    </div>}

    {tab === "facebook" && <div className="nwc-social">
      <div className="nwc-social-header">
        <div><h3>Publicación e interacciones</h3><p>Un comentario público no equivale a una postulación ni confirma la identidad de Messenger.</p></div>
        {requirement.facebook?.post_url && <a href={requirement.facebook.post_url} target="_blank" rel="noopener noreferrer"><ExternalLink size={16}/> Abrir publicación</a>}
      </div>
      <div className="nwc-social-state"><Facebook size={20}/> Estado: {requirement.facebook?.state === "registered"
        ? "Registrado manualmente · pendiente de verificación en Meta"
        : requirement.facebook?.state || "Sin publicación vinculada"} · {data?.comments.length || 0} comentarios relevantes identificados</div>
      {data?.comments.length ? <div className="nwc-comments">{data.comments.map(comment => <article className="nwc-comment" key={comment.id}>
        {comment.picture_url ? <img src={comment.picture_url} alt="" loading="lazy" referrerPolicy="no-referrer"/> : <PersonAvatar name={comment.name} size="md"/>}
        <div><div className="nwc-commentline"><strong>{comment.name}</strong><span>{dateText(comment.posted_at.slice(0,10))} · {comment.classification === "interested" ? "Interés detectado" : "Revisión pendiente"}</span></div>
          <p>{comment.body}</p><small>Interacción pública; requiere verificación para asociar una ficha.</small>
        </div></article>)}</div> : <div className="nwc-empty"><MessageSquare size={28}/> No hay comentarios relevantes sincronizados para este anuncio.</div>}
    </div>}

    {tab === "admin" && <div className="nwc-admin">{children}</div>}
    {onDelete && <section className="nw-delete-section">
      <h3>Eliminar publicación</h3>
      <p>Retira esta solicitud de Red de Obras. Las adjudicaciones y coordinaciones vinculadas se conservan.</p>
      {deleteError && <p role="alert" className="nw-error">{deleteError}</p>}
      <button className="nwc-ghost nw-request-delete" type="button" disabled={deleting || saving} onClick={() => { if (confirmAbandon()) onDelete(); }}><Trash2 size={16}/> {deleting ? "Eliminando…" : "Eliminar solicitud"}</button>
    </section>}
  </div>;
}

function CandidateReview({ tracking, canReview, canDecide, busy, missing, decide }: {
  tracking: Tracking;
  canReview: boolean;
  canDecide: boolean;
  busy: boolean;
  missing: string[];
  decide: (action: Decision, evaluation?: Evaluation, reason?: string, ratings?: Ratings) => Promise<void>;
}) {
  const evaluationId = useId();
  const [evidence, setEvidence] = useState<Evaluation>(tracking.review?.evaluate?.evidence ?? {});
  const [ratings,setRatings] = useState<Ratings>(tracking.review?.evaluate?.ratings ?? {});
  const [reason, setReason] = useState("");
  const stage = tracking.review_stage;
  const canEvaluate = canReview && (stage === "incomplete" || stage === "ready");
  const canHold = canEvaluate || (canReview && stage === "enabled");
  return <section className="nwc-track" aria-label="Evaluación y decisiones del prospecto">
    <div className="nwc-trackhead"><h4>{canReview ? "Evaluación profesional" : "Decisión de la obra"}</h4>
      <span>{REVIEW_STAGES.find(([value]) => value === stage)?.[1]}</span>
    </div>
    {canEvaluate && <form className="nwc-review-form" onSubmit={event => { event.preventDefault(); void decide("evaluate", evidence, undefined, ratings); }}>
      <div className="nwc-trackfields">
        {EVALUATION_FIELDS.map(([key, label]) => <div key={key}>
          <label htmlFor={evaluationId + "-evidence-" + key}>{label}</label>
          <textarea id={evaluationId + "-evidence-" + key} required minLength={8} maxLength={2000} rows={2}
            value={evidence[key] || ""} onChange={event => setEvidence(prev => ({ ...prev, [key]: event.target.value }))}/>
          <label htmlFor={evaluationId + "-rating-" + key}>Nota: {label}</label>
          <select id={evaluationId + "-rating-" + key} aria-label={"Nota: " + label} required value={ratings[key]??""}
            onChange={event=>setRatings(prev=>({...prev,[key]:event.target.value===""?undefined:Number(event.target.value)}))}>
            <option value="">Pendiente</option>
            {[0,1,2,3,4,5].map(n=><option key={n} value={n}>{n}/5</option>)}
          </select>
        </div>)}
      </div>
      <div className="nwc-trackactions"><button type="submit" disabled={busy}>Guardar evaluación</button></div>
    </form>}
    {canHold && <label>Motivo de espera
      <textarea rows={2} value={reason} maxLength={2000} onChange={event => setReason(event.target.value)}/>
    </label>}
    <div className="nwc-trackactions nwc-decision-actions">
      {canReview && stage === "ready" && missing.length>0 && <p role="status">Completa: {missing.join(" · ")}</p>}
      {canReview && stage === "ready" && <button type="button" disabled={busy || !!missing.length || EVALUATION_FIELDS.some(([key]) => evidence[key] !== tracking.review?.evaluate?.evidence[key] || ratings[key] !== tracking.review?.evaluate?.ratings?.[key])}
        onClick={() => void decide("approve")}>Aprobar y entregar a obra</button>}
      {canHold && <button type="button" disabled={busy || reason.trim().length < 8} onClick={() => void decide("hold", undefined, reason.trim())}>Dejar en espera</button>}
      {canReview && stage === "hold" && <button type="button" disabled={busy} onClick={() => void decide("reopen")}>Reanudar revisión</button>}
      {canDecide && stage === "enabled" && <button type="button" disabled={busy} onClick={() => void decide("select")}>Seleccionar</button>}
      {canDecide && stage === "selected" && <>
        <button type="button" disabled={busy} onClick={() => void decide("confirm")}>Confirmar acuerdo</button>
        <button type="button" disabled={busy} onClick={() => void decide("withdraw")}>Retirar selección</button>
      </>}
    </div>
  </section>;
}

function SearchCloseDialog({ confirmed, busy, cancel, complete }: {
  confirmed: { id: string; name: string }[];
  busy: boolean;
  cancel: () => void;
  complete: (reason: string) => Promise<void>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} className="nwc-close-dialog" aria-labelledby="nwc-close-title"
    onCancel={event => { event.preventDefault(); if (!busy) cancel(); }}>
    <form className="nwc-track" onSubmit={async event => {
      event.preventDefault();
      if (busy) return;
      setError("");
      try {
        await complete(reason);
      } catch (err) {
        setError(errorText(err));
      }
    }}>
      <h3 id="nwc-close-title">{confirmed.length ? "Finalizar con acuerdo" : "Finalizar sin acuerdo"}</h3>
      {confirmed.length > 0 && <ul>{confirmed.map(candidate => <li key={candidate.id}>{candidate.name}</li>)}</ul>}
      <p>Las alternativas quedarán archivadas en este requerimiento. Se conservarán las fichas, el historial y las partidas.</p>
      {!confirmed.length && <label>Motivo del cierre<textarea required minLength={8} maxLength={2000} rows={3}
        value={reason} onChange={event => setReason(event.target.value)}/></label>}
      {error && <p className="nwc-error" role="alert">{error}</p>}
      <div className="nwc-trackactions nwc-decision-actions">
        <button type="button" disabled={busy} onClick={cancel}>Volver</button>
        <button type="submit" disabled={busy || (!confirmed.length && reason.trim().length < 8)}>{busy ? "Guardando…" : "Confirmar cierre"}</button>
      </div>
    </form>
  </dialog>;
}

const PROFILE_FIELDS = [
  ["name", "Nombre"], ["company", "Nombre comercial"], ["specialty", "Especialidad"],
  ["workers", "Cantidad de personas"], ["availability", "Disponibilidad"],
  ["work_area", "Zona de trabajo"], ["experience", "Experiencia"],
  ["entity_type", "Modalidad del contratista"], ["team_available", "Cuadrilla disponible"],
  ["contact_phone", "Teléfono compartido"], ["contact_email", "Correo compartido"],
] as const;

function ProfileCorrection({ candidate, busy, correct }: {
  candidate: Candidate;
  busy: boolean;
  correct: (field: string, value: string, evidence: string) => Promise<void>;
}) {
  const [field, setField] = useState<typeof PROFILE_FIELDS[number][0]>(
    candidate.workers === null ? "workers" : !candidate.availability ? "availability" :
    !candidate.work_area ? "work_area" : !candidate.experience ? "experience" : "specialty",
  );
  const [value, setValue] = useState("");
  const [evidence, setEvidence] = useState("");
  const options = PROFILE_FIELDS.filter(([key]) =>
    (key !== "name" || !candidate.name_opt_out) && (key !== "contact_phone" || !candidate.phone_opt_out) && (key !== "contact_email" || !candidate.email_opt_out));
  return <details className="nwc-profile-extras">
    <summary>Resolver datos pendientes</summary>
    <form className="nwc-track" onSubmit={event => {
      event.preventDefault();
      void correct(field, value.trim(), evidence.trim());
    }}>
      <div className="nwc-trackfields">
        <label>Dato de la ficha<select value={field} onChange={event => {
          setField(event.target.value as typeof field);
          setValue("");
        }}>
          {options.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>Valor confirmado
          {field === "entity_type" || field === "team_available" ?
            <select required value={value} onChange={event => setValue(event.target.value)}>
              <option value="">Seleccionar</option>
              {field === "entity_type" ? <>
                <option value="individual">Persona individual</option><option value="company">Empresa</option>
              </> : <>
                <option value="true">Sí</option><option value="false">No</option>
              </>}
            </select> :
            <input required value={value} maxLength={1200} onChange={event => setValue(event.target.value)}/>}
        </label>
      </div>
      <label>Evidencia o fuente<textarea required minLength={8} maxLength={2000} rows={2} value={evidence}
        onChange={event => setEvidence(event.target.value)}/></label>
      <div className="nwc-trackactions"><button type="submit" disabled={busy || !value.trim() || evidence.trim().length < 8}>Guardar dato</button></div>
    </form>
  </details>;
}
