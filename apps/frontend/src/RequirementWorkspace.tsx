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
import { change, net, type Capacity, type Requirement, type SearchOutcome, type RequirementFocus } from "./networkApi";
import { dateText, errorText } from "./NetworkUI";
import { ApiError } from "./api";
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
  handoff_blockers?: string[];
  commitment_conflict?: boolean;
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
const init = (candidate: Candidate | undefined) => ({
  note: candidate?.tracking.note || "",
  follow_up_on: candidate?.tracking.follow_up_on || "",
});
const easyDate = (value: string) => /^\d{4}-\d{2}-\d{2}$/.test(value) ? dateText(value) : value || "Por confirmar";

export default function RequirementWorkspace({
  requirement, children, onCapacity, onEdit, onReviewPublication, onDelete, deleting, deleteError, canDeleteContact = false, canTrack = true, canReview, canDecide, resident, userId, initialFocus, specialties, communes,
}: {
  requirement: Requirement;
  children: ReactNode;
  onCapacity?: (candidate: CapacityMatch) => void;
  onEdit?: () => void;
  canTrack?: boolean;
  onReviewPublication?: () => void;
  onDelete?: () => void;
  deleting?: boolean;
  deleteError?: string;
  canDeleteContact?: boolean;
  canReview: boolean;
  canDecide: boolean;
  resident: boolean;
  userId: string;
  initialFocus?: RequirementFocus;
  specialties: string[];
  communes: string[];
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
  const [detailsOpen, setDetailsOpen] = useState(initialFocus === "close" && canReview);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [capacityOpen, setCapacityOpen] = useState(false);
  const [listPage, setListPage] = useState(0);
  const [hideList, setHideList] = useState(false);
  const [layout,setLayout] = useState<"all"|"profile"|"chat">("all");
  const [reviewFilter, setReviewFilter] = useState<ReviewStage | null>(null);
  const [query, setQuery] = useState("");
  const [linkedOnly, setLinkedOnly] = useState(false);
  const [chatQuestion, setChatQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [closing, setClosing] = useState(false);
  const [justClosed, setJustClosed] = useState(false);
  const [form, setForm] = useState(() => init(undefined));
  const shell = useRef<HTMLDivElement>(null);
  const focused = useRef(false);
  const loadGeneration = useRef(0);
  const invalidateLoad = () => { ++loadGeneration.current; setLoading(false); };

  const load = useCallback(async (quiet = false) => {
    const generation = ++loadGeneration.current;
    if (!quiet) setLoading(true);
    try {
      const next = await net<CandidatesResponse>("/requirements/" + encodeURIComponent(requirement.id) + "/candidates?limit=150");
      if (generation !== loadGeneration.current) return;
      setData(next);
      setSelectedId(prev => prev && next.candidates.some(candidate => candidate.id === prev) ? prev : (next.candidates[0]?.id || ""));
      setError("");
    } catch (err) {
      if (generation !== loadGeneration.current) return;
      if (err instanceof ApiError && (err.status === 403 || err.status === 404)) {
        setData(null);
        setSelectedId("");
        setChatLeadId("");
        setChatDraftDirty(false);
      }
      setError(errorText(err));
    } finally {
      if (generation === loadGeneration.current) setLoading(false);
    }
  }, [requirement.id]);

  useEffect(() => { void load(); return () => { ++loadGeneration.current; }; }, [load]);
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
    const stateOK = !linkedOnly || candidate.linked;
    return stateOK && (!reviewFilter || candidate.tracking.review_stage === reviewFilter) && text.includes(query.trim().toLocaleLowerCase("es-CL"));
  }), [candidates, query, linkedOnly, reviewFilter]);

  const listPageSize = 4;
  useEffect(() => { setListPage(0); }, [query, reviewFilter, linkedOnly]);
  useEffect(() => {
    const index = filtered.findIndex(candidate => candidate.id === selectedId);
    if (index >= 0) setListPage(Math.floor(index / listPageSize));
  }, [selectedId, reviewFilter, query, linkedOnly]);
  const currentListPage = Math.min(listPage, Math.max(0, Math.ceil(filtered.length / listPageSize) - 1));

  function choose(id: string) {
    if (saving) return false;
    if (id === selectedId) return true;
    if ((formChanged || chatDraftDirty) && !window.confirm("Hay cambios sin guardar en la ficha o en un mensaje. ¿Descartarlos?")) return;
    setSelectedId(id);
    setChatLeadId("");
    setChatQuestion("");
    setChatDraftDirty(false);
    setNotice("");
    return true;
  }

  function confirmAbandon() {
    if (saving) return false;
    return (!formChanged && !chatDraftDirty) || window.confirm("Hay cambios sin guardar en la ficha o en un mensaje. ¿Descartarlos?");
  }

  async function save() {
    if (!selected || saving) return;
    invalidateLoad();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await change<Tracking>(
        "/requirements/" + encodeURIComponent(requirement.id) +
        "/candidates/" + encodeURIComponent(selected.id) + "/follow-up",
        { note: form.note.trim(), follow_up_on: form.follow_up_on || null,
          version: selected.tracking.version }, "PUT"
      );
      setData(prev => prev ? ({
        ...prev,
        candidates: prev.candidates.map(candidate => candidate.id === selected.id
          ? { ...candidate, tracking: { ...updated, review_stage: candidate.tracking.review_stage } } : candidate),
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
    invalidateLoad();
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
    invalidateLoad();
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
    invalidateLoad();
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

  useEffect(() => {
    if (!data || !initialFocus || focused.current) return;
    if (initialFocus === "close" && canDecide && !outcome &&
        requirement.state === "published" && confirmed.length) {
      focused.current = true;
      setClosing(true);
      return;
    }
    if (initialFocus === "confirm" && canDecide && !outcome) {
      const choice = data.candidates.find(candidate => candidate.tracking.review_stage === "selected");
      if (choice && selectedId !== choice.id) {
        setSelectedId(choice.id);
        return;
      }
    }
    const target = shell.current?.querySelector<HTMLElement>('[data-workflow-focus="' + initialFocus + '"]');
    if (target) {
      focused.current = true;
      target.focus();
      target.scrollIntoView({ block: "nearest" });
    }
  }, [data, initialFocus, canDecide, outcome, requirement.state, confirmed.length, selectedId]);

  async function closeSearch(reason: string) {
    invalidateLoad();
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
    invalidateLoad();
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

  useEffect(() => {
    if (canReview && !outcome && tab === "candidates" && selectedId) {
      setChatLeadId(selectedId);
      setLayout("all");
    }
  }, [canReview, outcome?.outcome, tab, selectedId]);
  const compactReview = canReview && !outcome;
  const openChat = selected && chatLeadId === selected.id;
  const selectionVisible = !compactReview || filtered.some(candidate => candidate.id === selectedId);
  const visibleCandidates = compactReview ? filtered.slice(currentListPage * listPageSize, (currentListPage + 1) * listPageSize) : filtered;
  const chat = openChat && <RequirementCandidateChat key={selected.id} userId={userId} requirementId={requirement.id}
    leadId={selected.id} name={selected.name} suggestedQuestion={chatQuestion}
    compact={compactReview} contactMissing={!selected.phone && !selected.email && !selected.phone_opt_out && !selected.email_opt_out}
    onBack={() => { if (confirmAbandon()) { setChatLeadId(""); setChatDraftDirty(false); setLayout("all"); } }}
    onDraftDirty={setChatDraftDirty}/>;

  return <div className={"nwc-shell" + (compactReview ? " nwc-master-review nwc-compact-workspace" : "")} data-tab={tab} data-expanded={detailsOpen || showBoard || filtersOpen || capacityOpen || !!data?.source_limited || (data?.candidate_total ?? 0) > candidates.length || !!error || !!requirement.return_reason || !!data?.classification_warning || requirement.state === "archived"} ref={shell}>
    <div className="nwc-topline">
      <div className="nwc-titleline">
        <span className="nwc-symbol"><BriefcaseBusiness size={22}/></span>
        <div>
          <span className="nwc-eyebrow">{compactReview ? requirement.site : "CENTRO DE SEGUIMIENTO · " + requirement.site}</span>
          <h2>{requirement.title}</h2>
          <p>{requirement.specialty !== requirement.title && <>{requirement.specialty} · </>}Inicio {requirement.start_date_pending ? "por confirmar" : dateText(requirement.start_date)}</p>
        </div>
      </div>
      <div className="nwc-header-actions">
        {compactReview && <> {tab === "candidates" && canReview && <div className="nwc-tabs nwc-workspace-controls" role="group" aria-label="Espacio de trabajo"><button type="button" aria-pressed={layout==="all"} onClick={()=>{setLayout("all");setHideList(false);if(selected)setChatLeadId(selected.id);}}>Todo</button><button type="button" aria-pressed={hideList} onClick={()=>setHideList(value=>!value)}>{hideList?"Mostrar lista":"Ocultar lista"}</button><button type="button" aria-pressed={layout==="profile"} onClick={()=>setLayout("profile")}>Ampliar evaluación</button><button type="button" disabled={!selected || !selectionVisible} aria-pressed={layout==="chat"} onClick={()=>{if(selected && confirmAbandon()){setChatLeadId(selected.id);setLayout("chat");}}}>Chat amplio</button></div>} </>}
        <span className={"nwc-priority " + (requirement.priority === "urgent" || requirement.priority === "high" ? "is-urgent" : "")}>
          {requirement.priority === "urgent" ? "Urgente" : requirement.priority === "high" ? "Alta prioridad" : requirement.priority === "low" ? "Baja prioridad" : "Normal"}
        </span>
        {compactReview && <button type="button" className="nwc-ghost" aria-label="Partidas y documentos" title="Partidas y documentos" aria-current={tab==="admin"?"page":undefined} onClick={()=>{if(confirmAbandon()){setTab("admin");setDetailsOpen(true);setChatLeadId("");setChatDraftDirty(false);}}}><FileText size={17}/> <span>Documentos</span></button>}
        {compactReview ? <button type="button" className="nwc-ghost" aria-expanded={detailsOpen} aria-controls="nwc-requirement-details" onClick={()=>setDetailsOpen(v=>!v)}>Detalles {detailsOpen ? "▴" : "▾"}</button> : <>{onReviewPublication && <button className="nwc-ghost" type="button"
          onClick={() => { if (confirmAbandon()) onReviewPublication(); }}>
          <Facebook size={16} aria-hidden="true"/> Gestionar aviso
        </button>}{onEdit && requirement.editable && <button className="nwc-ghost" type="button" onClick={() => { if (confirmAbandon()) onEdit(); }}><FileText size={16}/> Editar solicitud</button>}</>}

      </div>
    </div>
    {requirement.return_reason && <div className="nwc-warning" role="status">
      <strong>Solicitud devuelta para corregir</strong>
      <p>{requirement.return_reason}</p>
    </div>}
    {!compactReview && !outcome && !requirement.return_reason && <div className="nwc-warning" role="status"><strong>{activeStep === "confirmed" ? "Finalizar requerimiento" : activeStep === "selected" ? "Confirmar acuerdo" : activeStep === "enabled" ? "Revisar prospectos aprobados" : requirement.state === "draft" ? "Completar y enviar solicitud" : "Gestión revisa y busca prospectos"}</strong><p>Próxima acción · {activeStep === "confirmed" || activeStep === "selected" || activeStep === "enabled" || requirement.state === "draft" ? requirement.resident : requirement.workflow_task?.owner_name || "Supervisor / Administración"}</p></div>}
    {requirement.state === "archived" && <div className="nwc-warning" role="status">Solicitud retirada de la red. Se conserva su seguimiento.</div>}
    {resident && <ol className="nwc-timeline" aria-label="Avance del requerimiento">
      {([
        ["received", "Recibido"], ["management", "En gestión"], ["enabled", "Contactos"],
        ["selected", "Selección"], ["confirmed", "Acuerdo"], ["closed", "Cierre"],
      ] as const).map(([stage, label]) => <li key={stage}
        aria-current={activeStep === stage ? "step" : undefined}>{label}</li>)}
    </ol>}
    {outcome ? <section className={"nwc-outcome" + (justClosed ? " nwc-outcome--celebrate" : "")}
      aria-label="Resultado del requerimiento" role="status" data-workflow-focus="result" tabIndex={-1}>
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
    </section> : !compactReview && canDecide && data && requirement.state === "published" &&
      <button type="button" className="nwc-ghost nwc-finish" data-workflow-focus="close" onClick={() => { if (confirmAbandon()) setClosing(true); }}>Finalizar búsqueda</button>}
    {outcome?.outcome === "agreement" && <EntryDocuments requirement={requirement} outcome={outcome} canReview={canReview} update={next=>setData(prev=>prev ? {...prev, search_outcome:next} : prev)}/>}
    {!compactReview && canDeleteContact && !outcome && requirement.state === "published" && <ManagementAssignment key={requirement.id} id={requirement.id}/>}
    {closing && <SearchCloseDialog confirmed={confirmed} busy={saving} cancel={() => setClosing(false)} complete={closeSearch}/>}
    {data?.classification_warning && <div className="nwc-warning" role="status"><CircleAlert size={18}/>{data.classification_warning}</div>}
    {!outcome && !canReview && <div className="nwc-kpis" aria-label="Resumen del seguimiento">
      <div><strong>{data?.candidate_total ?? "—"}</strong><span>{resident ? "Contactos aprobados" : "Prospectos"}</span></div>
      <div><strong>{data?.review_counts.enabled ?? "—"}</strong><span>Entregados a obra</span></div>
      <div><strong>{data?.review_counts.selected ?? "—"}</strong><span>Seleccionados</span></div>
      <div><strong>{data?.review_counts.confirmed ?? "—"}</strong><span>Acuerdos confirmados</span></div>
      <div><strong>{data?.capacities.length ?? "—"}</strong><span>Otras obras</span></div>
    </div>}
    {compactReview && <div id="nwc-requirement-details" className="nwc-details-panel" hidden={!detailsOpen && tab === "candidates"}>
      {!outcome && !requirement.return_reason && <div className="nwc-warning" role="status"><strong>{activeStep === "confirmed" ? "Finalizar requerimiento" : activeStep === "selected" ? "Confirmar acuerdo" : activeStep === "enabled" ? "Revisar prospectos aprobados" : requirement.state === "draft" ? "Completar y enviar solicitud" : "Gestión revisa y busca prospectos"}</strong><p>Próxima acción · {activeStep === "confirmed" || activeStep === "selected" || activeStep === "enabled" || requirement.state === "draft" ? requirement.resident : requirement.workflow_task?.owner_name || "Supervisor / Administración"}</p></div>}
      <div className="nwc-detail-actions">{tab !== "candidates" && onReviewPublication && <button type="button" className="nwc-ghost" onClick={() => { if (confirmAbandon()) onReviewPublication(); }}><Facebook size={16}/> Gestionar aviso</button>}{onEdit && requirement.editable && <button className="nwc-ghost" type="button" onClick={() => { if (confirmAbandon()) onEdit(); }}><FileText size={16}/> Editar solicitud</button>}{canDecide && data && requirement.state === "published" &&
      <button type="button" className="nwc-ghost nwc-finish" data-workflow-focus="close" onClick={() => { if (confirmAbandon()) setClosing(true); }}>Finalizar búsqueda</button>}</div>
      {canDeleteContact && !outcome && requirement.state === "published" && <ManagementAssignment key={requirement.id} id={requirement.id}/>}
      <nav className="nwc-tabs" aria-label="Secciones del requerimiento">
      <button type="button" className={tab === "candidates" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("candidates"); setDetailsOpen(false); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="candidates"?"page":undefined}><Users size={17}/> Candidatos</button>
      <button type="button" className={tab === "facebook" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("facebook"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="facebook"?"page":undefined}><Facebook size={17}/> Publicación e interacciones <span>{data?.comments.length || 0}</span></button>
      
      <button className="nwc-refresh" type="button" disabled={saving} onClick={() => void load()} aria-label="Actualizar candidatos" title="Actualizar candidatos"><RefreshCw size={17}/></button>
    </nav>
    {onDelete && <section className="nw-delete-section">
      <h3>Eliminar publicación</h3>
      <p>Retira esta solicitud de Red de Obras. Las adjudicaciones y coordinaciones vinculadas se conservan.</p>
      {deleteError && <p role="alert" className="nw-error">{deleteError}</p>}
      <button className="nwc-ghost nw-request-delete" type="button" disabled={deleting || saving} onClick={() => { if (confirmAbandon()) onDelete(); }}><Trash2 size={16}/> {deleting ? "Eliminando…" : "Eliminar solicitud"}</button>
    </section>}
    </div>}
    {!compactReview && <>    <nav className="nwc-tabs" aria-label="Secciones del requerimiento">
      <button type="button" className={tab === "candidates" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("candidates"); setDetailsOpen(false); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="candidates"?"page":undefined}><Users size={17}/> Candidatos</button>
      <button type="button" className={tab === "facebook" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("facebook"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="facebook"?"page":undefined}><Facebook size={17}/> Publicación e interacciones <span>{data?.comments.length || 0}</span></button>
      <button type="button" className={tab === "admin" ? "active" : ""} onClick={() => { if (confirmAbandon()) { setTab("admin"); setChatLeadId(""); setChatDraftDirty(false); } }} aria-current={tab==="admin"?"page":undefined}><FileText size={17}/> Partidas y documentos</button>
      <button className="nwc-refresh" type="button" disabled={saving} onClick={() => void load()} aria-label="Actualizar candidatos" title="Actualizar candidatos"><RefreshCw size={17}/></button>
    </nav></>}

    {error && <div className="nwc-error" role="alert"><CircleAlert size={18}/>{error} <button type="button" onClick={() => void load()}>Reintentar</button></div>}

    {tab === "candidates" && canReview && !outcome && <>

      <div className="nwc-stage-toolbar"><div className="nwc-review-steps" role="group" aria-label="Etapas de los prospectos">
      {REVIEW_STAGES.filter(([stage]) => stage !== "hold").map(([stage, label], index) => <button key={stage} type="button" data-stage={stage}
        aria-pressed={reviewFilter === stage} onClick={() => {setReviewFilter(prev => prev === stage ? null : stage);setHideList(false);setLayout("all");setShowBoard(false);}}>
        <span className="nwc-stage-number">{index + 1}</span><strong>{data?.review_counts[stage] ?? "—"}</strong><span>{label}</span>
      </button>)}
      </div><div className="nwc-stage-actions"><button type="button" className="nwc-ghost nwc-finish" aria-pressed={showBoard}
        onClick={() => setShowBoard(visible => !visible)}>{showBoard ? "Ocultar tablero" : "Tablero"}</button>{onReviewPublication && <button className="nwc-ghost" type="button"
          onClick={() => { if (confirmAbandon()) onReviewPublication(); }}>
          <Facebook size={16} aria-hidden="true"/> Gestionar aviso
        </button>}</div></div>
      {showBoard && <div className="nwc-prospect-board" aria-label="Tablero de selección">
        {REVIEW_STAGES.map(([stage, label]) => {
          const group = candidates.filter(candidate => candidate.tracking.review_stage === stage);
          return <section key={stage} aria-label={label} data-stage={stage}>
            <h3>{label} <span>{data?.review_counts[stage] ?? "—"}</span></h3>
            {group.map(candidate => <button key={candidate.id} type="button" onClick={() => {
              if (choose(candidate.id)) {
                setReviewFilter(stage);
                setQuery("");
                setLinkedOnly(false);
                setHideList(false);
                setLayout("all");
                setShowBoard(false);
              }
            }}><strong>{candidate.name}</strong><small>{candidate.trades[0] || "Oficio por confirmar"}</small></button>)}
            {!group.length && <small>Sin prospectos</small>}
          </section>;
        })}
      </div>}

    </>}

    {!compactReview && <>{tab === "candidates" && canReview && <div className="nwc-tabs nwc-workspace-controls" role="group" aria-label="Espacio de trabajo"><button type="button" aria-pressed={layout==="all"} onClick={()=>{setLayout("all");setHideList(false);if(selected)setChatLeadId(selected.id);}}>Todo</button><button type="button" aria-pressed={hideList} onClick={()=>setHideList(value=>!value)}>{hideList?"Mostrar lista":"Ocultar lista"}</button><button type="button" aria-pressed={layout==="profile"} onClick={()=>setLayout("profile")}>Ampliar evaluación</button><button type="button" disabled={!selected} aria-pressed={layout==="chat"} onClick={()=>{if(selected && confirmAbandon()){setChatLeadId(selected.id);setLayout("chat");}}}>Chat amplio</button></div>}</>}
    {tab === "candidates" && <div hidden={compactReview && showBoard} className={"nwc-content" + (canReview && openChat && selectionVisible ? " nwc-content--chat" : "") + (canReview && layout==="profile" ? " nwc-focus-profile" : canReview && layout==="chat" && openChat && selectionVisible ? " nwc-focus-chat" : "") + (canReview && hideList ? " nwc-hide-list" : "")}>
      <section className="nwc-list" aria-label="Posibles candidatos" data-workflow-focus="prospects" tabIndex={-1}>
        <div className="nwc-listhead">
          <div className="nwc-list-title"><h3 aria-label={resident ? "Contactos aprobados" : "Prospectos del requerimiento"}>{resident ? "Contactos aprobados" : compactReview ? "Prospectos" : "Prospectos del requerimiento"} {compactReview && <span className="nwc-count">{filtered.length}</span>}</h3>{!compactReview && <small>{filtered.length} perfiles visibles</small>}{compactReview && <button type="button" className="nwc-ghost" aria-expanded={filtersOpen} onClick={()=>setFiltersOpen(v=>!v)}>Buscar en red</button>}</div>
          {compactReview && <div className="nwc-list-quickfilters"><button type="button" aria-pressed={reviewFilter === null} onClick={()=>{setReviewFilter(null);setQuery("");setLinkedOnly(false);}}>Todos {data?.candidate_total ?? candidates.length}</button><button type="button" aria-pressed={reviewFilter === "hold"} onClick={()=>{setReviewFilter("hold");setQuery("");setLinkedOnly(false);}}>En espera {data?.review_counts.hold ?? 0}</button></div>}
          <div className="nwc-list-filters" hidden={compactReview && !filtersOpen}>
          {compactReview && <small>Busca entre los prospectos relacionados disponibles.</small>}
          <label className="nwc-search"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Buscar por nombre u oficio" aria-label="Buscar candidatos"/></label>
          <label className="nwc-filter"><Filter size={15}/><select value={reviewFilter ?? "all"}
            onChange={e => setReviewFilter(e.target.value === "all" ? null : e.target.value as ReviewStage)}
            aria-label="Filtrar candidatos por etapa">
            <option value="all">Todas las etapas</option>
            {REVIEW_STAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            {outcome && canReview && <option value="archived">Archivados</option>}
          </select></label>
          <label className="nw-check"><input type="checkbox" checked={linkedOnly} onChange={e => setLinkedOnly(e.target.checked)}/> Vinculados a la solicitud</label>
          </div>
        </div>
        {loading && !data ? <div className="nwc-empty"><LoaderCircle className="nwc-spin" size={23}/> Buscando perfiles relacionados…</div> :
          filtered.length ? <div className="nwc-people">
            {visibleCandidates.map(candidate => <button type="button" key={candidate.id} className={"nwc-person" + (candidate.id === selectedId ? " selected" : "")} data-stage={candidate.tracking.review_stage}
              aria-pressed={candidate.id === selectedId} onClick={() => choose(candidate.id)}>
              <PersonAvatar name={candidate.name} size="md"/>
              <span className="nwc-person-body"><strong>{candidate.name}</strong>
                <small>{canReview ? candidate.work_area || "Comuna pendiente" : candidate.trades.slice(0,2).join(" · ") || "Oficio por confirmar"}</small>
                <span className="nwc-person-status">{candidate.linked && <em>Vinculado</em>}
                <em className={candidate.tracking.review_stage === "incomplete" ? "muted" : "highlight"}>{candidate.tracking.review_stage === "incomplete" && candidate.handoff?.missing.length ? "Faltan " + candidate.handoff.missing.length + (candidate.handoff.missing.length === 1 ? " dato" : " datos") : candidate.tracking.review_stage === "archived" ? "Archivado" : REVIEW_STAGES.find(([value]) => value === candidate.tracking.review_stage)?.[1]}</em></span>
              </span>
              <span className="nwc-fit">{candidate.fit.compatibility === null ? "—" : candidate.fit.compatibility + "%"}<small>afinidad</small></span>
            </button>)}
          </div> : <div className="nwc-empty">{resident && !candidates.length ? "Gestión revisa los perfiles. Los contactos aprobados aparecerán aquí." : "No hay perfiles para este filtro."}</div>}
        {compactReview && filtered.length > listPageSize && <div className="nwc-list-pagination" aria-label="Páginas de prospectos"><button type="button" className="nwc-ghost" aria-label="Página anterior de prospectos" disabled={currentListPage===0} onClick={()=>setListPage(currentListPage-1)}>‹</button><span>{currentListPage+1} / {Math.ceil(filtered.length/listPageSize)}</span><button type="button" className="nwc-ghost" aria-label="Página siguiente de prospectos" disabled={(currentListPage+1)*listPageSize>=filtered.length} onClick={()=>setListPage(currentListPage+1)}>›</button></div>}
        {!!data && data.candidate_total > candidates.length && <p className="nwc-listnote">Se muestran {candidates.length} de {data.candidate_total} prospectos encontrados.</p>}
        {data?.source_limited && <p className="nwc-listnote">La búsqueda se limita a los 1500 contactos más recientes. Refina el alcance antes de considerar completa esta lista.</p>}
        {!!data?.capacities.length && <div className="nwc-caps">
          {compactReview ? <button type="button" className="nwc-ghost" aria-expanded={capacityOpen} onClick={()=>setCapacityOpen(v=>!v)}>Otras obras · {data.capacities.length}</button> : <h3>Contratistas disponibles en otras obras</h3>}
          {(!compactReview || capacityOpen) && data.capacities.map(match => <div className="nwc-cap" key={match.id}>
            <div><strong>{match.capacity.contractor}</strong><small>{match.capacity.site} · {match.capacity.workers} personas · {match.score}% afinidad</small></div>
            {onCapacity && <button type="button" onClick={() => { if (confirmAbandon()) onCapacity(match); }}>Coordinar <ArrowRight size={14}/></button>}
          </div>)}
        </div>}
      </section>
      <section className="nwc-profile" aria-label="Ficha del candidato">

        {!selectionVisible && <div className="nwc-empty">Selecciona un prospecto de esta categoría o busca contratistas en la red.</div>}
        <div hidden={!selectionVisible}>
        {openChat && !canReview ? chat :
         !selected ? <div className="nwc-empty"><Users size={30}/><strong>{compactReview && !loading && !candidates.length ? "Sin prospectos todavía" : "Selecciona un perfil"}</strong><span>{compactReview ? "Selecciona otra categoría o busca contratistas en la red." : "Visualiza su ficha y registra el seguimiento sin salir de la solicitud."}</span></div> : <>
          <div className="nwc-profile-top">
            <PersonAvatar name={selected.name} size="lg"/>
            <div>{!compactReview && <span className="nwc-eyebrow">FICHA DE CONTACTO · GALANCITO</span>}<h3>{selected.name}</h3>
              <p>{compactReview ? [selected.trades.join(" · "), selected.work_area].filter(Boolean).join(" · ") || "Oficio y comuna pendientes" : selected.company || (selected.type === "employment" ? "Busca trabajo individual" : "Ofrece servicios / modalidad por confirmar")}</p>
              <div className="nwc-chips">{!compactReview && selected.trades.map(t=><span key={t}>{t}</span>)}{selected.linked && <span className="is-linked"><Check size={13}/> Relacionado</span>}</div>
            </div>
            <button type="button" className="nwc-open-chat" onClick={() => {
              if (confirmAbandon()) { setChatQuestion(""); setChatLeadId(selected.id); }
            }} aria-label={"Abrir chat con " + selected.name}>
              <MessageCircle size={17}/> {compactReview && openChat ? "Conversación" : "Chat"}
            </button>
          </div>
          {canReview && !outcome && <h4 className="nwc-evaluation-heading">Evaluación</h4>}
          {!outcome && canReview && requirement.state === "published" &&
            <ProfileCorrection key={selected.id + "/" + selected.profile_revision}
              candidate={selected} specialties={specialties} communes={communes} busy={saving || formChanged} correct={correctProfile}
              ask={question => {
                if (confirmAbandon()) {
                  setChatQuestion(question);
                  setChatLeadId(selected.id);
                  setLayout("all");
                }
              }}/>}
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
          {!outcome && selected.commitment_conflict && <p className="nwc-softwarn" role="status">
            La dotación o las fechas se cruzan con otro compromiso confirmado.
          </p>}
          {!outcome && (resident || canDecide) && requirement.state === "published" &&
            ["enabled", "selected", "confirmed"].includes(selected.tracking.review_stage) &&
            <button type="button" className="nwc-ghost" aria-pressed={selected.my_interest} disabled={saving}
              onClick={() => void markInterest()}>{selected.my_interest ? "Retirar mi interés" : "Marcar mi interés"}</button>}
          {!outcome && (canReview || canDecide) && requirement.state === "published" &&
            <CandidateReview key={selected.id + "/" + selected.tracking.version} tracking={selected.tracking}
              canReview={canReview} canDecide={canDecide} missing={selected.handoff_blockers??selected.handoff?.missing??[]} conflict={!!selected.commitment_conflict} busy={saving || formChanged} decide={decide}/>}
          {canTrack && !outcome && <form className="nwc-track nwc-followup-form" onSubmit={e => { e.preventDefault(); void save(); }}>
            <div className="nwc-trackhead"><h4><Clock3 size={17}/> Notas y próxima gestión</h4><span>Solo para esta solicitud</span></div>
            <div className="nwc-trackfields">
              <label>Próxima gestión<input type="date" value={form.follow_up_on} onChange={e => setForm(old => ({...old,follow_up_on:e.target.value}))}/></label>
            </div>
            <label>Observación<textarea rows={2} maxLength={2000} value={form.note} placeholder="Ej. Confirmar disponibilidad y experiencia en obra" onChange={e => setForm(old => ({...old,note:e.target.value}))}/></label>
            <div className="nwc-trackactions"><span>{notice || "No se envían mensajes desde esta ficha."}</span>
              <button type="submit" disabled={!formChanged || saving}>{saving ? <LoaderCircle className="nwc-spin" size={16}/> : <Check size={16}/>} Guardar seguimiento</button>
            </div>
          </form>}
          {canDeleteContact && <DeleteContractorProfile key={selected.id} id={selected.id} name={selected.name} onRemoved={()=>{setNotice("Ficha e historial eliminados de GALANT.");}}/>}
        </>}
        </div>
      </section>
      {canReview && chat && <aside className="nwc-profile" hidden={!selectionVisible} aria-label="Conversación del prospecto">{chat}</aside>}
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
    {!compactReview && <>{onDelete && <section className="nw-delete-section">
      <h3>Eliminar publicación</h3>
      <p>Retira esta solicitud de Red de Obras. Las adjudicaciones y coordinaciones vinculadas se conservan.</p>
      {deleteError && <p role="alert" className="nw-error">{deleteError}</p>}
      <button className="nwc-ghost nw-request-delete" type="button" disabled={deleting || saving} onClick={() => { if (confirmAbandon()) onDelete(); }}><Trash2 size={16}/> {deleting ? "Eliminando…" : "Eliminar solicitud"}</button>
    </section>}</>}
  </div>;
}

function CandidateReview({ tracking, canReview, canDecide, busy, missing, conflict, decide }: {
  tracking: Tracking;
  canReview: boolean;
  canDecide: boolean;
  busy: boolean;
  missing: string[];
  conflict: boolean;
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
      {canDecide && stage === "enabled" && <button type="button" disabled={busy || conflict} onClick={() => void decide("select")}>Seleccionar</button>}
      {canDecide && stage === "selected" && <>
        <button type="button" data-workflow-focus="confirm" disabled={busy || conflict} onClick={() => void decide("confirm")}>Confirmar acuerdo</button>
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

const PENDING_FIELDS = {
  Nombre: ["name", "¿Nos confirmas tu nombre para la ficha?"],
  Oficio: ["specialty", "¿Qué oficio realizas para este tipo de trabajo?"],
  Comuna: ["work_area", "¿En qué comuna o sector puedes trabajar?"],
  Experiencia: ["experience", "¿Cuántos años de experiencia tienes en este oficio y qué trabajos has realizado?"],
  Disponibilidad: ["availability", "¿Desde qué fecha puedes comenzar?"],
  Contacto: ["contact_email", "Si te acomoda, ¿puedes compartir un teléfono o correo para coordinar? Es opcional."],
} as const;

function ProfileCorrection({ candidate, specialties, communes, busy, correct, ask }: {
  candidate: Candidate;
  specialties: string[];
  communes: string[];
  busy: boolean;
  correct: (field: string, value: string, evidence: string) => Promise<void>;
  ask: (question: string) => void;
}) {
  const options = PROFILE_FIELDS.filter(([key]) =>
    (key !== "name" || !candidate.name_opt_out) && (key !== "contact_phone" || !candidate.phone_opt_out) && (key !== "contact_email" || !candidate.email_opt_out));
  const pending = (candidate.handoff?.missing ?? []).flatMap(label => {
    const row = PENDING_FIELDS[label as keyof typeof PENDING_FIELDS];
    if (!row) return [];
    const [key, question] = row;
    const field: typeof PROFILE_FIELDS[number][0] = key === "contact_email" && candidate.email_opt_out ? "contact_phone" : key;
    return options.some(([option]) => option === field) ? [{label, field, question}] : [];
  });
  const [field, setField] = useState<typeof PROFILE_FIELDS[number][0]>(pending[0]?.field ?? "specialty");
  const [value, setValue] = useState("");
  const [evidence, setEvidence] = useState("");
  const [immediate, setImmediate] = useState(false);
  const fieldId = useId();
  const details = useRef<HTMLDetailsElement>(null);
  function pick(next: typeof field) {
    setField(next);
    setValue("");
    setImmediate(false);
  }
  const confirmed = immediate ? "Inmediata" : value.trim();
  return <div className="nwc-profile-extras">
    {pending.length > 0 && <ul className="nwc-pending-actions">
      {pending.map(item => <li key={item.label}>
        <span>! Falta {item.label.toLocaleLowerCase("es-CL")}</span>
        <button type="button" className="nwc-ghost" onClick={() => {
          pick(item.field);
          if (details.current) details.current.open = true;
          document.getElementById(fieldId)?.focus();
        }}>Resolver {item.label.toLocaleLowerCase("es-CL")}</button>
        <button type="button" className="nw-text-button" onClick={() => ask(item.question)}>Consultar por chat</button>
      </li>)}
    </ul>}
    <details ref={details} open={pending.length > 0 ? true : undefined}>
      <summary>Resolver datos pendientes</summary>
      <form className="nwc-track" onSubmit={event => {
        event.preventDefault();
        void correct(field, confirmed, evidence.trim());
      }}>
        <div className="nwc-trackfields">
          <label>Dato de la ficha<select value={field} onChange={event => pick(event.target.value as typeof field)}>
            {options.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          <label htmlFor={fieldId}>Valor confirmado</label>
          {field === "entity_type" || field === "team_available" ?
            <select id={fieldId} required value={value} onChange={event => setValue(event.target.value)}>
              <option value="">Seleccionar</option>
              {field === "entity_type" ? <>
                <option value="individual">Persona individual</option><option value="company">Empresa</option>
              </> : <>
                <option value="true">Sí</option><option value="false">No</option>
              </>}
            </select> :
            <input id={fieldId} required={!immediate} disabled={immediate} value={value} maxLength={1200}
              type={field === "availability" ? "date" : field === "contact_email" ? "email" : field === "contact_phone" ? "tel" : field === "workers" ? "number" : "text"}
              min={field === "workers" ? 1 : undefined} max={field === "workers" ? 5000 : undefined}
              list={field === "specialty" ? fieldId + "-trades" : field === "work_area" ? fieldId + "-communes" : undefined}
              onChange={event => setValue(event.target.value)}/>}
          {field === "specialty" && <datalist id={fieldId + "-trades"}>{specialties.map(trade => <option value={trade} key={trade}/>)}</datalist>}
          {field === "work_area" && <datalist id={fieldId + "-communes"}>{communes.map(name => <option value={name} key={name}/>)}</datalist>}
          {field === "availability" && <label className="nw-check"><input type="checkbox" checked={immediate}
            onChange={event => setImmediate(event.target.checked)}/> Disponibilidad inmediata confirmada</label>}
        </div>
        <label>Evidencia o fuente<textarea required minLength={8} maxLength={2000} rows={2} value={evidence}
          onChange={event => setEvidence(event.target.value)}/></label>
        <div className="nwc-trackactions"><button type="submit" disabled={busy || !confirmed || evidence.trim().length < 8}>Guardar dato</button></div>
      </form>
    </details>
  </div>;
}
