import NetworkConfiguration, {type ConfigurationSection} from "./NetworkConfiguration";
import NetworkPublicationQueue from "./NetworkPublicationQueue";
import NetworkBne from "./NetworkBne";
import NetworkChiletrabajos from "./NetworkChiletrabajos";
import ManagementRequirements from "./ManagementRequirements";
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  Building2,
  CalendarDays,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Clock3,
  FileCheck2,
  Facebook,
  LayoutDashboard,
  LayoutGrid,
  List,
  MessageSquare,
  Map as MapIcon,
  Plus,
  ContactRound,
  Search,
  Send,
  Settings,
  Sparkles,
  Trash2,
  Users,
  Workflow,
} from "lucide-react";
import { ApiError, hasAccountPermission, type Profile } from "./api";
import PersonAvatar from "./PersonAvatar";
import {
  attach,
  change,
  net,
  type Attachment,
  type Award,
  type CalendarEvent,
  type Capacity,
  type Catalog,
  type Conversation,
  type Coordination,
  type Item,
  type Match,
  type Messages,
  type Overview,
  type Page,
  type Requirement,
  type RequirementFocus,
  type RequirementGroup,
  type RequirementHubPage,
  type ManagementFilter,
} from "./networkApi";
import {
  AwardForm,
  AwardProgressForm,
  AwardRevisionForm,
  CapacityForm,
  RequirementForm,
} from "./NetworkForms";
import { NetworkAccountMenu } from "./NetworkAccounts";
import { NetworkPublicationForm } from "./NetworkPublicationForm";
import { NetworkQuickForm } from "./NetworkQuickForm";
import { ResidentQuickRequest, ResidentRequestReceipt } from "./ResidentQuickRequest";
const FacebookCenter = lazy(() => import("./FacebookCenter"));
import GalancitoWidget from "./GalancitoWidget";
import RequirementWorkspace from "./RequirementWorkspace";
import RequirementsHub from "./RequirementsHub";
import ProjectWorkflowAnalysis from "./ProjectWorkflowAnalysis";
import ContractorDirectory from "./ContractorDirectory";
import ContractorCommuneMap from "./ContractorCommuneMap";
import {
  Badge,
  dateText,
  dateTime,
  Drawer,
  Empty,
  errorText,
  labels,
  number,
  todayISO,
} from "./NetworkUI";
import "./network.css";

const tabs = [
  ["home", "Inicio", LayoutDashboard],
  ["requirements", "Requerimientos", Building2],
  ["capacities", "Disponibles", Users],
  ["contractors", "Contratistas", Users],
  ["profiles", "Fichas", ContactRound],
  ["publications", "Central de publicaciones", BriefcaseBusiness],
  ["facebook", "Facebook", Facebook],
  ["bne", "BNE", BriefcaseBusiness],
  ["chiletrabajos", "Chiletrabajos", BriefcaseBusiness],
  ["configuration", "Configuración", Settings],
] as const;
const trackingTabs = [
  ["requirements", "Solicitudes", Building2],
  ["matches", "Coincidencias", Sparkles],
  ["awards", "Adjudicaciones", FileCheck2],
  ["messages", "Mensajes", MessageSquare],
  ["calendar", "Calendario", CalendarDays],
] as const;
const steps = [
  "interested",
  "contacted",
  "evaluating",
  "confirmed",
  "proposed",
  "approved",
  "documents_pending",
  "documents_complete",
  "finished",
];
type History = Page<{
  id: string;
  kind: string;
  actor: string;
  at: string;
  title: string;
  reason: string;
  details: { label: string; before: string | null; after: string }[];
}>;
const emptyCatalog: Catalog = { sites: [], contractors: [], specialties: [] };

export function ResidentNetwork({
  user,
  version,
  logout,
}: {
  user: Profile;
  version: string | null;
  logout: () => void;
}) {
  return (
    <div className="nw nw-resident-shell">
      <main>
        <RedDeObras user={user} residentLogout={logout} />
      </main>
      {hasAccountPermission(user, "galancito_access") && <GalancitoWidget />}
      <footer>GALANT POST · Red de Obras · v{version}</footer>
    </div>
  );
}

function NetworkHomeMap({select}: {select: (area: string) => void}) {
  const [data, setData] = useState<{communes?: Record<string, number>; without_commune?: number; total: number} | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true, sequence = 0;
    const refresh = () => {
      const current = ++sequence;
      net<{communes?: Record<string, number>; without_commune?: number; total: number}>("/contractors-directory?smart=true&limit=1&offset=0&sort=recent")
        .then(value => {if (active && current === sequence) {setData(value);setError("");}})
        .catch(err => {if (active && current === sequence) {setData(null);setError(errorText(err));}});
    };
    refresh();
    const timer = window.setInterval(refresh, 30000);
    window.addEventListener("galant-network-changed", refresh);
    window.addEventListener("galant-contractor-removed", refresh);
    return () => {active = false;window.clearInterval(timer);window.removeEventListener("galant-network-changed", refresh);window.removeEventListener("galant-contractor-removed", refresh);};
  }, [retry]);
  return <div className="nw-home-map">
    {error ? <div role="alert" className="nw-error">No se pudo cargar el mapa. <button type="button" className="nw-btn" onClick={()=>{setError("");setRetry(n=>n+1);}}>Reintentar</button></div>
      : !data ? <p role="status" className="nw-muted">Cargando mapa de contratistas…</p>
      : <><ContractorCommuneMap communes={data.communes ?? {}} selected="" select={select} withoutCommune={data.without_commune ?? 0}/>
        <button type="button" className="nw-btn nw-home-map-total" onClick={()=>select("")}><ContactRound size={16}/> {data.total} fichas en la red <ArrowRight size={15}/></button></>}
  </div>;
}

function linkedNetworkView() {
  const [prefix, kind, id] = window.location.hash.slice(1).split("/");
  if (prefix !== "red" || !id) return null;
  const tab = kind === "requirement" ? "requirements" :
    kind === "capacity" ? "capacities" :
    kind === "conversation" ? "messages" :
    kind === "facebook" ? "facebook" : "matches";
  return {tab,id};
}

export default function RedDeObras({ user, onOpenUsers, residentLogout }: { user: Profile; onOpenUsers?: () => void; residentLogout?: () => void }) {
  const [contractorQuery, setContractorQuery] = useState("");
  const [contractorCommune, setContractorCommune] = useState("");
  const [tab, setTab] = useState(() => linkedNetworkView()?.tab || "home"),
    [catalog, setCatalog] = useState<Catalog>(emptyCatalog);
  const [overview, setOverview] = useState<Overview | null>(null),
    [reqs, setReqs] = useState<RequirementHubPage>({ rows: [], total: 0 });
  const managementHub = !!catalog.can_review_requirements || user.role === "admin" || user.role === "supervisor";
  const canReviewPublications = user.role === "admin" || !!catalog.can_review_requirements;
  const [bneRequirement, setBneRequirement] = useState("");
  const [publicationPending, setPublicationPending] = useState<number | null>(null);
  useEffect(() => {
    if (!canReviewPublications) { setPublicationPending(null); return; }
    let active = true;
    let generation = 0;
    const update = () => {
      const request = ++generation;
      net<{ counts: Partial<Record<"review" | "preparing", number>> }>("/publication-queue?limit=1")
        .then(data => { if (active && request === generation) setPublicationPending((data.counts.review ?? 0) + (data.counts.preparing ?? 0)); })
        .catch(() => { if (active && request === generation) setPublicationPending(null); });
    };
    update();
    const timer = window.setInterval(() => { if (!document.hidden) update(); }, 15000);
    window.addEventListener("galant-network-changed", update);
    window.addEventListener("focus", update);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("galant-network-changed", update); window.removeEventListener("focus", update); };
  }, [canReviewPublications, user.id]);
  const [managementFilter, setManagementFilter] = useState<ManagementFilter>("all");
  const [hubFilter, setHubFilter] = useState<RequirementGroup>("all");
  const [hubMine, setHubMine] = useState(true);
  const [hubZone,setHubZone] = useState("");
  const [latestRequest, setLatestRequest] = useState("");
  const [receipt, setReceipt] = useState<{req: Requirement; audio: AudioContext | null} | null>(null);
  const [quickBusy, setQuickBusy] = useState(false);
  const simpleResident = user.role === "resident" && !catalog.can_review_requirements;
  const [caps, setCaps] = useState<Page<Capacity>>({ rows: [], total: 0 }),
    [matches, setMatches] = useState<Page<Match>>({ rows: [], total: 0 });
  const [awards, setAwards] = useState<Page<Award>>({ rows: [], total: 0 }),
    [coords, setCoords] = useState<Page<Coordination>>({ rows: [], total: 0 });
  const [conversations, setConversations] = useState<Page<Conversation>>({
    rows: [],
    total: 0,
  });
  const [site, setSite] = useState(""),
    [specialty, setSpecialty] = useState(""),
    [search, setSearch] = useState(""),
    [priority, setPriority] = useState("");
  const [mode, setMode] = useState("cards"),
    [page, setPage] = useState(0),
    [mine, setMine] = useState(false);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [loading, setLoading] = useState(true);
  const [deletingReq, setDeletingReq] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState("");
  const deletionInFlight = useRef(false);
  const [panel, setPanel] = useState(""),
    [selectedReq, setSelectedReq] = useState<Requirement | null>(null),
    [requirementFocus, setRequirementFocus] = useState<RequirementFocus>(),
    [selectedCap, setSelectedCap] = useState<Capacity | null>(null);
  const [selectedItem, setSelectedItem] = useState<Item | null>(null),
    [selectedAward, setSelectedAward] = useState<Award | null>(null);
  const [conversationId, setConversationId] = useState(""),
    [activeCoord, setActiveCoord] = useState<Coordination | null>(null);
  const [files, setFiles] = useState<Attachment[]>([]),
    [history, setHistory] = useState<History>({ rows: [], total: 0 });
  const [configurationSection, setConfigurationSection] = useState<ConfigurationSection>("Obras");
  const [debouncedSearch, setDebouncedSearch] = useState(search);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search), 250);
    return () => window.clearTimeout(timer);
  }, [search]);
  const generation = useRef(0);
  const catalogLoaded = useRef(false);
  const catalogRequest = useRef<Promise<void> | null>(null);
  const refreshCatalog = useCallback((force = false): Promise<void> => {
    if (catalogRequest.current) return catalogRequest.current;
    if (catalogLoaded.current && !force) return Promise.resolve();
    // Share a single initial request with the dashboard. Forms must not
    // appear with incomplete contractor options when opened immediately.
    const task = net<Catalog>("/catalog")
      .then(data => {
        catalogLoaded.current = true;
        setCatalog(old => JSON.stringify(old) === JSON.stringify(data) ? old : data);
      }).finally(() => { catalogRequest.current = null; });
    catalogRequest.current = task;
    return task;
  }, []);
  useEffect(() => {
    void refreshCatalog().catch(err => setError(errorText(err)));
    const update = () => {
      if (!document.hidden) void refreshCatalog(true).catch(err => setError(errorText(err)));
    };
    const timer = window.setInterval(update, 120000);
    window.addEventListener("galant-network-changed", update);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("galant-network-changed", update);
    };
  }, [refreshCatalog]);
  const canPublish =
    ["admin", "resident", "supervisor", "analyst"].includes(user.role) &&
    catalog.sites.some((s) => s.editable && s.network_active !== false);
  const canWriteRequirements = hasAccountPermission(user, "requirements_write");
  const canWriteCapacities = hasAccountPermission(user, "capacities_write");
  const canCreateRequirements = canPublish && canWriteRequirements;
  const canCreateCapacities = canPublish && canWriteCapacities;
  const canCoordinate = hasAccountPermission(user, "coordination_write");
  const canUpload = hasAccountPermission(user, "attachments_upload");
  const query = new URLSearchParams({
    ...(site ? { site_id: site } : {}),
    ...(specialty ? { specialty } : {}),
  }).toString();
  const refresh = useCallback(async () => {
    // Facebook has its own loading and polling. Never fetch unrelated Network
    // feeds, contractor lists and matching requests behind the Facebook UI.
    if (["facebook", "publications", "bne", "chiletrabajos"].includes(tab)) return;
    const id = ++generation.current;
    const size = tab==="requirements" ? 10 : 24;
    const suffix = "?" + query + (query ? "&" : "") + "limit="+size+"&offset=" + page * size;
    try {
      const data = await Promise.all([
        refreshCatalog(),
        net<Overview>("/overview?" + query + (mine ? "&mine=true" : "")),
        ["home", "requirements"].includes(tab)
          ? net<RequirementHubPage>(
              "/requirements" +
                suffix +
                "&q=" +
                encodeURIComponent(debouncedSearch) +
                "&priority=" +
                priority +
                "&mine=" +
                (tab === "requirements" ? hubMine : mine) + (tab === "requirements" ? "&hub=true&hub_group=" + hubFilter + "&zone=" + encodeURIComponent(hubZone) + "&management_group=" + managementFilter : ""),
            )
          : null,
        ["home", "capacities"].includes(tab)
          ? net<Page<Capacity>>(
              "/capacities" + suffix + "&q=" + encodeURIComponent(debouncedSearch) +
              "&mine=" + mine + (tab === "home" ? "&active_only=true" : ""),
            )
          : null,
        ["home", "matches"].includes(tab)
          ? net<Page<Match>>("/matches" + suffix)
          : null,
        tab === "awards" ? net<Page<Award>>("/awards" + suffix) : null,
        tab === "matches"
          ? net<Page<Coordination>>("/coordinations?limit=100")
          : null,
        tab === "messages"
          ? net<Page<Conversation>>(
              "/conversations?limit=24&offset=" + page * 24,
            )
          : null,
      ]);
      if (id !== generation.current) return;
      const [, o, r, c, m, a, co, conv] = data;
      setOverview(o);
      if (r) setReqs(r);
      if (c) setCaps(c);
      if (m) setMatches(m);
      if (a) setAwards(a);
      if (co) setCoords(co);
      if (conv) setConversations(conv);
      setError("");
    } catch (err) {
      if (id === generation.current) setError(errorText(err));
    } finally {
      if (id === generation.current) setLoading(false);
    }
  }, [tab, query, page, debouncedSearch, priority, mine, hubFilter, hubMine, hubZone, managementFilter, refreshCatalog]);
  useEffect(() => {
    let active = true;
    const sync = () => {
      if (!document.hidden)
        void change("/sync").catch((err) => {
          if (active) setError(errorText(err));
        });
    };
    sync();
    const timer = window.setInterval(sync, 60000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    if (["facebook", "publications", "bne", "chiletrabajos"].includes(tab)) {
      generation.current++;
      setLoading(false);
      return;
    }
    setLoading(true);
    void refresh();
    const update = () => {
      if (!document.hidden) void refresh();
    };
    const timer = window.setInterval(update, 15000);
    window.addEventListener("focus", update);
    window.addEventListener("galant-network-changed", update);
    return () => {
      generation.current++;
      clearInterval(timer);
      window.removeEventListener("focus", update);
      window.removeEventListener("galant-network-changed", update);
    };
  }, [refresh, tab]);
  async function openReq(id: string, view = "detail", focus?: RequirementFocus) {
    try {
      // An adjudication dialog needs the current contractor catalog, including
      // changes made in another browser or through the administrative API.
      const [requirement] = await Promise.all([
        net<Requirement>("/requirements/" + encodeURIComponent(id)),
        refreshCatalog(true),
      ]);
      setDeleteError("");
      setSelectedReq(requirement);
      setRequirementFocus(focus);
      setPanel(view === "edit" && requirement.editable ? "request-form" :
        view === "publication" && (requirement.facebook?.can_prepare || requirement.facebook?.can_register)
          ? "publication" : "detail");
      setFiles([]);
      setHistory({ rows: [], total: 0 });
    } catch (err) {
      setError(errorText(err));
    }
  }
  async function openCap(id: string) {
    try {
      setSelectedCap(
        await net<Capacity>("/capacities/" + encodeURIComponent(id)),
      );
      setDeleteError("");
      setPanel("capacity-detail");
    } catch (err) {
      setError(errorText(err));
    }
  }
  useEffect(() => {
    const handle = () => {
      const target = linkedNetworkView();
      if (!target) return;
      const {tab: linkedTab, id} = target;
      setTab(linkedTab);
      if (linkedTab === "requirements") {
        void openReq(id);
      } else if (linkedTab === "capacities") {
        void openCap(id);
      } else if (linkedTab === "messages") {
        setConversationId(id);
      }
    };
    handle();
    window.addEventListener("hashchange", handle);
    return () => window.removeEventListener("hashchange", handle);
  }, []);
  useEffect(() => {
    if (panel !== "detail" || !selectedReq || !(selectedReq.editable || (selectedReq.state === "archived" && catalog.sites.some(s => s.id === selectedReq.site_id && s.editable)))) return;
    let active = true;
    const id = selectedReq.id;
    void Promise.all([
      net<Attachment[]>("/attachments?requirement_id=" + id),
      net<History>("/history/" + id),
    ])
      .then(([f, h]) => {
        if (active) {
          setFiles(f);
          setHistory(h);
        }
      })
      .catch((err) => {
        if (active) setError(errorText(err));
      });
    const timer = window.setInterval(() => {
      if (!document.hidden)
        void net<Requirement>("/requirements/" + id)
          .then((r) => {
            if (active) setSelectedReq(r);
          })
          .catch((err) => {
            if (active) setError(errorText(err));
          });
    }, 7000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [panel, selectedReq?.id, selectedReq?.editable, selectedReq?.state, catalog]);
  function go(next: string) {
    setContractorCommune("");
    setTab(next);
    setPage(0);
    setError("");
    if (next === "requirements" && tab !== "requirements") {
      setHubFilter("all"); setManagementFilter("all"); setSpecialty("");
    }
    if (next === "configuration") {
      setSite(""); setSpecialty("");
    }
    if (next === "home") {
      setSite(""); setSpecialty(""); setSearch(""); setPriority(""); setMine(false);
    }
  }
  function saved(message: string, req?: Requirement) {
    setNotice(message);
    setPanel("");
    void refresh();
    window.dispatchEvent(new Event("galant-network-changed"));
    if (req && panel === "request-form" && !selectedReq) {
      setLatestRequest(req.id);
      setHubFilter("all"); setHubMine(true); setHubZone("");
      setSearch(""); setSpecialty(""); setPriority(""); setSite(req.site_id);
      setPage(0); setTab("requirements");
    } else if (req && selectedReq) void openReq(req.id);
  }
  async function interest(m: Match, contact = true) {
    try {
      const coord = await change<Coordination>("/coordinations", {
        match_id: m.id,
      });
      setNotice(
        "Interés registrado y coordinación vinculada a la oportunidad.",
      );
      if (contact && coord.conversation_id) {
        go("messages");
        setConversationId(coord.conversation_id);
        setPanel("");
      } else {
        go("matches");
        setActiveCoord(coord);
        setPanel("coordination");
      }
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      setError(errorText(err));
    }
  }
  async function contactCap(c: Capacity) {
    try {
      const list = await net<Page<Match>>(
        "/matches?capacity_id=" + c.id + "&limit=100",
      );
      const match = list.rows.find((m) => m.requirement.editable);
      if (match) await interest(match);
      else {
        setNotice(
          "Para contactar sobre esta capacidad, publica un requerimiento compatible en una de tus obras. La conversación quedará vinculada a ambos registros.",
        );
        setPanel("");
        go("requirements");
      }
    } catch (err) {
      setError(errorText(err));
    }
  }
  const total =
    tab === "requirements"
      ? reqs.total
      : tab === "capacities"
        ? caps.total
        : tab === "matches"
          ? matches.total
          : tab === "awards"
            ? awards.total
            : conversations.total;
  const pageControls = (
    <div className="nw-pagination">
      <span>
        {total} registros · Página {page + 1}
      </span>
      <button
        className="nw-icon"
        aria-label="Página anterior"
        disabled={!page}
        onClick={() => setPage((p) => p - 1)}
      >
        <ChevronLeft size={18} />
      </button>
      <button
        className="nw-icon"
        aria-label="Página siguiente"
        disabled={(page + 1) * (tab==="requirements"?10:24) >= total}
        onClick={() => setPage((p) => p + 1)}
      >
        <ChevronRight size={18} />
      </button>
    </div>
  );
  async function removeRequirement(r: Requirement) {
    if (!canWriteRequirements || !r.can_delete || deletionInFlight.current) return;
    const facebookNote = r.publish_to_facebook ? "\nSi existe un aviso automático vinculado en Facebook, se solicitará su retiro." : "";
    if (!window.confirm(`¿Eliminar la solicitud "${r.title}" de ${r.site}?\nSe retirará de la red; las adjudicaciones y coordinaciones vinculadas se conservan.${facebookNote}`)) return;
    deletionInFlight.current = true;
    setDeletingReq(r.id);
    setError("");
    setDeleteError("");
    try {
      const result = await change<{ id: string; deleted: boolean; archived?: boolean }>(`/requirements/${r.id}?version=${r.version}`, undefined, "DELETE");
      ++generation.current;
      setReqs(old => ({ rows: old.rows.filter(item => item.id !== r.id), total: Math.max(0, old.total - 1) }));
      if (selectedReq?.id === r.id) {
        setSelectedReq(null);
        setPanel("");
      }
      setNotice(result.archived ? "Solicitud retirada de la red. Se conservó su seguimiento." : "Solicitud eliminada correctamente.");
      if (page > 0 && reqs.rows.length === 1) setPage(page - 1);
      else await refresh();
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      setDeleteError(errorText(err));
      if (err instanceof ApiError && err.status === 409) {
        try { setSelectedReq(await net<Requirement>("/requirements/" + encodeURIComponent(r.id))); }
        catch { /* retain original actionable error */ }
      }
    } finally {
      deletionInFlight.current = false;
      setDeletingReq(null);
    }
  }
  const reqCard = (r: Requirement) => {
    const fb = r.facebook;
    const fbError = fb?.state === "failed" || fb?.state === "uncertain";
    const nextAction = {
      enabled: "Revisar prospectos", selected: "Confirmar acuerdo", confirmed: "Finalizar requerimiento",
      closed: "Ver resultado", received: "Ver solicitud", management: "Ver solicitud",
    }[r.search_stage ?? "received"];
    return (
      <article className="nw-card nw-feed-card" key={r.id}>
        <div className="nw-feed-card-top">
          <span className="nw-site"><Building2 size={14} /> {r.site}</span>
          <Badge value={r.priority} />
        </div>
        <span className="nw-specialty">{r.specialty}</span>
        <h3><button className="nw-text-button" onClick={() => void openReq(r.id)}>{r.title}</button></h3>
        <div className="nw-feed-meta">
          <span><Users size={15} /> {r.workers} {r.workers === 1 ? "trabajador" : "trabajadores"}</span>
          <span><CalendarDays size={15} /> {r.start_date_pending ? "Inicio por confirmar" : dateText(r.start_date)}</span>
        </div>
        <div className="nw-feed-flags">
          {r.return_reason ? <span>Devuelta para corregir</span> : r.state === "draft" && <Badge value="draft" />}
          {!!r.approved_contacts && <span>{r.approved_contacts} {r.approved_contacts === 1 ? "contacto aprobado" : "contactos aprobados"}</span>}
          {r.search_closed && <span>Búsqueda finalizada</span>}
          {r.coverage > 0 && <span className="nw-feed-progress">{r.coverage}% adjudicado</span>}
          {r.publish_to_facebook && fb?.enabled && (
            <span className={"nw-fb-mini " + (fbError ? "error" : fb.state === "published" ? "success" : "waiting")}>
              <Facebook size={13} /> {fbError ? "Revisar Facebook" : fb.state === "published" ? "Enviado a Facebook" : "Facebook pendiente"}
            </span>
          )}
        </div>
        <div className="nw-card-footer">
          {r.coverage > 0 && <span>En proceso de adjudicación</span>}
          <button className="nw-text-button" onClick={() => void openReq(r.id)}>
            {nextAction} <ArrowRight size={15} />
          </button>
        </div>
      </article>
    );
  };
  async function removeCapacity(c: Capacity) {
    if (!canWriteCapacities || !c.can_delete || deletionInFlight.current) return;
    if (!window.confirm(`¿Eliminar la disponibilidad de "${c.contractor}" en ${c.site}?\nSe conservarán la ficha del contratista y sus adjudicaciones o coordinaciones vinculadas.`)) return;
    deletionInFlight.current = true;
    setDeletingReq(c.id);
    setError("");
    setDeleteError("");
    try {
      const result = await change<{ id: string; deleted: boolean; archived?: boolean }>(`/capacities/${c.id}?version=${c.version}`, undefined, "DELETE");
      ++generation.current;
      setCaps(old => ({rows: old.rows.filter(item => item.id !== c.id), total: Math.max(0, old.total - 1)}));
      if (selectedCap?.id === c.id) { setSelectedCap(null); setPanel(""); }
      setNotice(result.archived ? "Disponibilidad retirada de la red. Se conservó su seguimiento." : "Disponibilidad eliminada correctamente.");
      if (page > 0 && caps.rows.length === 1) setPage(page - 1);
      else await refresh();
      window.dispatchEvent(new Event("galant-network-changed"));
    } catch (err) {
      setDeleteError(errorText(err));
      if (err instanceof ApiError && err.status === 409) {
        try { setSelectedCap(await net<Capacity>("/capacities/" + encodeURIComponent(c.id))); }
        catch { /* retain original actionable error */ }
      }
    } finally {
      deletionInFlight.current = false;
      setDeletingReq(null);
    }
  }
  const capCard = (c: Capacity) => (
    <article className="nw-card nw-feed-card nw-capacity-card" key={c.id}>
      <div className="nw-feed-card-top">
        <span className="nw-site"><Building2 size={14} /> {c.site}</span>
        <Badge value={c.expired ? "Caducada" : c.stale ? "Requiere actualización" : c.availability} />
      </div>
      <span className="nw-specialty">{c.specialty}</span>
      <h3><button className="nw-text-button" onClick={() => void openCap(c.id)}>{c.contractor}</button></h3>
      <div className="nw-feed-meta">
        <span><Users size={15} /> {c.workers} {c.workers === 1 ? "trabajador" : "trabajadores"}</span>
        <span><CalendarDays size={15} /> Desde {dateText(c.available_date)}</span>
      </div>
      <div className="nw-card-footer">
        <button className="nw-text-button" onClick={() => void openCap(c.id)}>Ver disponibilidad <ArrowRight size={15}/></button>
        {canCoordinate && !c.expired && c.state === "published" && !["discarded", "committed"].includes(c.availability) && <button className="nw-text-button" onClick={() => void contactCap(c)}>Contactar</button>}
      </div>
    </article>
  );
  const matchCard = (m: Match) => (
    <article className="nw-card nw-match-card" key={m.id}>
      <div className="nw-row">
        <span className="nw-specialty">
          <Sparkles size={14} />
          Posible contratista para tu requerimiento
        </span>
        <span className="nw-score">{m.score}%</span>
      </div>
      <h3>{m.capacity.contractor}</h3>
      <p className="nw-muted">{m.requirement.title}</p>
      <div className="nw-match-route">
        <span>{m.capacity.site}</span>
        <ArrowRight size={16} />
        <span>{m.requirement.site}</span>
      </div>
      <Badge value={m.capacity.availability} />
      <ul className="nw-reasons">
        {m.reasons.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
      <div className="nw-row nw-wrap">
        {canCoordinate && <>
        <button className="nw-btn nw-primary" onClick={() => void interest(m)}>
          <MessageSquare size={15} />
          Contactar residente
        </button>
        <button className="nw-btn" onClick={() => void interest(m, false)}>
          Solicitar coordinación
        </button>
        </>}
        <button className="nw-btn" onClick={() => void openCap(m.capacity.id)}>
          Ver detalles
        </button>
      </div>
    </article>
  );
  const activeGestiones = reqs.rows.filter((req) => !req.search_closed && req.state !== "cancelled" &&
    req.allocation_state !== "completed" && (user.role !== "resident" || req.created_by === user.id));
  return (
    <section className={"nw nw-portal nw-master" + (tab === "facebook"
      ? " nw-facebook-workspace" : tab === "home" ? " nw-home" : tab === "requirements" || tab === "publications" ? " nw-compact-management" : "")}>
      {tab !== "facebook" && tab !== "publications" && tab !== "bne" && (tab !== "requirements" || !managementHub) && <div className="nw-heading">
        <div className="nw-master-brand"><span aria-hidden="true"><LayoutDashboard size={21}/></span>
          <div><b>GALANT</b><h1>Red de Obras<span>.</span></h1></div>
        </div>
        {(canCreateRequirements || canCreateCapacities) && tab !== "home" && (
          <div className="nw-row nw-wrap">
            {canCreateCapacities && <button
              className="nw-btn"
              onClick={() => {
                setSelectedCap(null);
                setPanel("capacity-form");
              }}
            >
              <Users size={16} />
              Tengo contratista disponible
            </button>}
            {canCreateRequirements && tab !== "requirements" && <button
              className="nw-btn nw-primary"
              onClick={() => {
                setSelectedReq(null);
                setPanel("request-form");
              }}
            >
              <Plus size={17} />
              Nueva necesidad
            </button>}
          </div>
        )}
      </div>}
      <div className="nw-resident-navrow">
      <nav className="nw-tabs" aria-label="Red de Obras">
        {tabs.filter(([id]) => (id !== "configuration" || user.role === "admin") &&
          (id !== "facebook" || user.role === "admin") &&
          (!["publications", "bne", "chiletrabajos"].includes(id) || canReviewPublications) &&
          (!["contractors", "profiles"].includes(id) || ["admin", "resident"].includes(user.role))).map(([id, label, Icon]) => (
          <button
            key={id}
            aria-current={(tab === id || (id === "requirements" && trackingTabs.some(([trackingId]) => trackingId === tab))) ? "page" : undefined}
            className={(tab === id || (id === "requirements" && trackingTabs.some(([trackingId]) => trackingId === tab)) ? "active " : "") + (id === "facebook" ? "nw-facebook-tab" : "")}
            onClick={() => go(id)}
          >
            <Icon size={16} />
            {label}
            {id === "publications" && publicationPending !== null && <span className="nw-tab-count" aria-label={publicationPending + " avisos pendientes"}>{publicationPending}</span>}
          </button>
        ))}
      </nav>
      {residentLogout && <div className="nw-resident-extra"><NetworkAccountMenu user={user} logout={residentLogout}/></div>}
      </div>
      {(tab === "contractors" || tab === "profiles") && <ContractorDirectory key={tab} userId={user.id}
        specialties={catalog.specialties} initialQuery={contractorQuery.trim()} initialCommune={contractorCommune}
        openMap={(query,area)=>{setContractorQuery(query);go("contractors");setContractorCommune(area);}}
        openCards={(query,area)=>{setContractorQuery(query);go("profiles");setContractorCommune(area);}}
        smart={tab === "profiles"} works={catalog.sites.filter(item => item.editable)}
        openRequirement={id => void openReq(id, "detail")} />}
      {tab === "home" && <h2 className="nw-master-question">¿Qué necesitas hoy?</h2>}
      {tab === "home" && (canCreateRequirements || canCreateCapacities) && (
        <section className="nw-publish-hub" aria-label="Publicación rápida">
          <div className="nw-publish-choices">
            {canCreateRequirements && <button type="button" className="nw-publish-choice nw-publish-need" aria-label="Necesito contratista" onClick={() => {
              setSelectedReq(null);
              setPanel("request-form");
            }}>
              <span className="nw-publish-choice-icon"><Plus size={22} /></span>
              <span><b>Necesito contratista</b><small>Enviar una necesidad a gestión</small></span>
              <ArrowRight size={18} />
            </button>}
            {canCreateCapacities && <button type="button" className="nw-publish-choice nw-publish-available" aria-label="Tengo contratista disponible" onClick={() => {
              setSelectedCap(null);
              setPanel("capacity-form");
            }}>
              <span className="nw-publish-choice-icon"><Users size={22} /></span>
              <span><b>Tengo contratista disponible</b><small>Compartir disponibilidad</small></span>
              <ArrowRight size={18} />
            </button>}
          </div>
        </section>
      )}
      {tab === "home" && ["admin", "resident"].includes(user.role) && (
        <form className="nw-master-search" onSubmit={(event) => { event.preventDefault(); go("contractors"); }}>
          <Search size={18} aria-hidden="true" />
          <input aria-label="Buscar contratistas" value={contractorQuery}
            placeholder="Buscar pintores, carpinteros, gasfíteres…"
            onChange={(event) => setContractorQuery(event.target.value)} />
          <button type="submit" className="nw-btn nw-primary">Buscar</button>
        </form>
      )}
      {((tab === "home" && managementHub) || (trackingTabs.some(([id]) => id === tab) && (tab !== "requirements" || !managementHub))) && (
        <nav className="nw-tracking-tabs" aria-label="Seguimiento de las necesidades">
          {trackingTabs.map(([id, label, Icon]) => (
            <button key={id} type="button" onClick={() => go(id)}
              className={tab === id ? "active" : ""} aria-current={tab === id ? "page" : undefined}>
              <Icon size={16} /> {label}
              {id === "messages" && !!overview?.unread_messages && (
                <span className="nw-tab-count">{overview.unread_messages}</span>
              )}
            </button>
          ))}
        </nav>
      )}
      <div className="nw-filters" hidden={["home", "requirements", "contractors", "profiles", "facebook", "publications", "bne", "configuration"].includes(tab)}>
        <label>
          <Building2 size={16} />
          <select
            aria-label="Filtrar por obra"
            value={site}
            onChange={(e) => {
              setSite(e.target.value);
              setPage(0);
            }}
          >
            <option value="">Todas las obras</option>
            {catalog.sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <Workflow size={16} />
          <select
            aria-label="Filtrar por especialidad"
            value={specialty}
            onChange={(e) => {
              setSpecialty(e.target.value);
              setPage(0);
            }}
          >
            <option value="">Todas las especialidades</option>
            {catalog.specialties.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        {["home", "requirements", "capacities"].includes(tab) && (
          <label className="nw-search">
            <Search size={16} />
            <input
              aria-label="Buscar publicaciones"
              placeholder="Buscar en la red…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
            />
          </label>
        )}
        {tab === "requirements" && (
          <>
            <select
              aria-label="Filtrar prioridad"
              value={priority}
              onChange={(e) => {
                setPriority(e.target.value);
                setPage(0);
              }}
            >
              <option value="">Todas las prioridades</option>
              {["low", "normal", "high", "urgent"].map((p) => (
                <option key={p} value={p}>
                  {labels[p]}
                </option>
              ))}
              <option value="attention">Alta o urgente</option>
            </select>
            <label className="nw-check">
              <input
                type="checkbox"
                checked={mine}
                onChange={(e) => {
                  setMine(e.target.checked);
                  setPage(0);
                }}
              />
              Solo mis obras
            </label>
          </>
        )}
        {["home", "capacities"].includes(tab) && user.role === "resident" && (
          <label className="nw-check">
            <input
              type="checkbox"
              checked={mine}
              onChange={(e) => {
                setMine(e.target.checked);
                setPage(0);
              }}
            />
            Solo mis obras
          </label>
        )}
        {["home", "requirements", "capacities"].includes(tab) && (site || specialty || search || mine || priority) && (
          <button type="button" className="nw-text-button nw-clear-filters" onClick={() => {
            setSite(""); setSpecialty(""); setSearch(""); setPriority(""); setMine(false); setPage(0);
          }}>Limpiar filtros</button>
        )}
        {["requirements", "capacities"].includes(tab) && (
          <div className="nw-view-toggle">
            {[
              ["cards", LayoutGrid, "Tarjetas"],
              ["list", List, "Lista compacta"],
              ["kanban", Workflow, "Kanban"],
            ].map(([value, Icon, title]) => {
              const I = Icon as typeof LayoutGrid;
              return (
                <button
                  className={mode === value ? "active" : ""}
                  aria-label={String(title)}
                  aria-pressed={mode === value}
                  key={String(value)}
                  onClick={() => setMode(String(value))}
                >
                  <I size={16} />
                </button>
              );
            })}
          </div>
        )}
      </div>
      {tab === "publications" && canReviewPublications && (
        <NetworkPublicationQueue sites={catalog.sites.filter(work => work.editable)}
          open={id => void openReq(id, "detail")} review={id => void openReq(id, "publication")} openBne={id => {setBneRequirement(id);go("bne");}} />
      )}
      {tab === "bne" && canReviewPublications && <NetworkBne requirementId={bneRequirement} admin={user.role === "admin"} />}
      {tab === "chiletrabajos" && canReviewPublications && <NetworkChiletrabajos admin={user.role === "admin"} />}
      {tab === "facebook" && user.role === "admin" && (
        <Suspense fallback={<div className="nw-loading" role="status">Abriendo Facebook…</div>}>
          <FacebookCenter key={tab} initialTab="overview" catalog={catalog} onOpenRequirement={(id) => void openReq(id, "detail")} onReviewPublication={(id) => void openReq(id, "publication")} />
        </Suspense>
      )}
      {error && (
        <div role="alert" className="nw-error">
          {error}
          <button className="nw-btn" onClick={() => void refresh()}>
            Reintentar
          </button>
        </div>
      )}
      {notice && (
        <div role="status" className="nw-success">
          <CheckCheck size={17} />
          {notice}
          <button className="nw-text-button" onClick={() => setNotice("")}>
            Cerrar
          </button>
        </div>
      )}
      {loading && (
        <p className="v1501-refresh-status" role="status">
          Actualizando información compartida…
        </p>
      )}
      {tab === "home" && overview && (
        <>
          <div className="nw-master-panels">
            <section className="nw-surface" aria-labelledby="nw-master-gestiones">
              <div className="nw-master-panel-head">
                <h2 id="nw-master-gestiones">Mis gestiones</h2>
                <button type="button" className="nw-text-button" onClick={() => {
                  setHubMine(true); setHubZone(""); setSite(""); setPriority(""); go("requirements");
                }}>Ver todas <ArrowRight size={15} /></button>
              </div>
              {activeGestiones.length ? (
                <div className="nw-master-requests">{activeGestiones.slice(0, 3).map(reqCard)}</div>
              ) : <Empty title="No tienes gestiones pendientes" />}
            </section>
            <section className="nw-surface" aria-labelledby="nw-master-red">
              <div className="nw-master-panel-head"><h2 id="nw-master-red">Mi red</h2>
                {["admin", "resident"].includes(user.role) && <button type="button" className="nw-text-button"
                  onClick={() => {setContractorQuery("");go("contractors");}}><MapIcon size={16}/> Ver mapa</button>}
              </div>
              {["admin", "resident"].includes(user.role) && <NetworkHomeMap key={user.id} select={area=>{setContractorQuery("");go("contractors");setContractorCommune(area);}} />}
              <nav className="nw-home-summary" aria-label="Resumen operativo">
            <button type="button" onClick={() => { setPriority(""); go("requirements"); }}><Building2 size={17}/><strong>{number(overview.requirements)}</strong> necesidades activas</button>
            {!!overview.urgent && <button type="button" className="nw-home-urgent" onClick={() => { setPriority("attention"); go("requirements"); }}><strong>{number(overview.urgent)}</strong> alta prioridad o urgentes <ArrowRight size={14}/></button>}
            <button type="button" onClick={() => go("capacities")}><Users size={17}/><strong>{number(overview.capacities)}</strong> disponibles</button>
            <button type="button" onClick={() => go("messages")}><MessageSquare size={17}/><strong>{number(overview.unread_messages)}</strong> mensajes nuevos</button>
          </nav>
              {["admin", "resident"].includes(user.role) && <button type="button" className="nw-btn"
                onClick={() => {setContractorQuery("");go("profiles");}}><ContactRound size={17} /> Consultar fichas <ArrowRight size={15} /></button>}
            </section>
          </div>
          <details className="nw-feed-insights">
            <summary>Ver indicadores y oportunidades</summary>
          <div className="nw-dashboard-grid">
            <div className="nw-surface">
              <h3>Necesidades por especialidad</h3>
              <Bars values={overview.by_specialty} />
            </div>
            <div className="nw-surface">
              <h3>Actividad por obra</h3>
              <Bars values={overview.by_site} />
            </div>
          </div>
          <div className="nw-operational-strip">
            <button className="nw-text-button" onClick={() => go("awards")}>
              <b>{overview.awarded_items}</b> partidas adjudicadas
            </button>
            <button className="nw-text-button" onClick={() => go("matches")}>
              <b>{overview.matches}</b> coincidencias posibles
            </button>
            <span><b>{overview.active_coordinations}</b> coordinaciones activas</span>
            <span>
              <b>{overview.partial_items}</b> partidas parciales
            </span>
            <span>
              <b>{overview.awards}</b> adjudicaciones confirmadas
            </span>
            <span>
              <b>{overview.pending_clearance}</b> habilitaciones pendientes
            </span>
            <span>
              <b>{overview.enabled_awards}</b> adjudicaciones habilitadas
            </span>
            <span>
              <b>{overview.average_award_days ?? "—"}</b> días promedio para
              adjudicar
            </span>
          </div>
          {!!matches.rows.length && (
            <>
              <div className="nw-section-title">
                <h2>Oportunidades para coordinar</h2>
              </div>
              <div className="nw-cards">
                {matches.rows.slice(0, 3).map(matchCard)}
              </div>
            </>
          )}
          </details>
        </>
      )}
      {tab === "configuration" && user.role === "admin" && (
        <NetworkConfiguration sites={catalog.sites} section={configurationSection} select={setConfigurationSection}
          refresh={() => refreshCatalog(true)} openUsers={onOpenUsers}
          analysis={<section>
            <h3>Análisis de proyecto</h3>
            <ProjectWorkflowAnalysis query={query} open={id => void openReq(id)}
              sites={catalog.sites} site={site} onSite={value=>{setSite(value);setPage(0);}} />
            <a className="nw-btn" href={"/api/v1/network/report?" + query}>Descargar reporte operativo</a>
          </section>}/>
      )}
      {tab === "requirements" && (managementHub ? (
        <ManagementRequirements page={reqs} sites={catalog.sites.filter(work => work.editable)} filter={managementFilter}
          onFilter={value => { setManagementFilter(value); setPage(0); }}
          search={search} onSearch={value => { setSearch(value); setPage(0); }}
          site={site} onSite={value => { setSite(value); setPage(0); }}
          zone={hubZone} onZone={value => { setHubZone(value); setSite(""); setPage(0); }}
          create={canCreateRequirements ? () => { setSelectedReq(null); setPanel("request-form"); } : undefined}
          loading={loading} open={id => void openReq(id, "detail")} pagination={pageControls} />
      ) : (
        <RequirementsHub page={reqs} filter={hubFilter}
          onFilter={value => { setHubFilter(value); setPage(0); }}
          search={search} onSearch={value => { setSearch(value); setPage(0); }}
          site={site} onSite={value => { setSite(value); setPage(0); }}
          zone={hubZone} onZone={value=>{setHubZone(value);setSite("");setPage(0);}}
          sites={catalog.sites}
          mine={hubMine} onMine={value => { setHubMine(value); setSite(""); setHubZone(""); setPage(0); }}
          onClear={() => { setSearch(""); setSite(""); setSpecialty(""); setPriority(""); setHubFilter("all"); setHubZone(""); setPage(0); }}
          extraFilters={!!(specialty || priority)}
          canCreate={canCreateRequirements} resident={user.role === "resident"}
          loading={loading} latest={latestRequest}
          open={(id, focus) => void openReq(id, "detail", focus)} edit={id => void openReq(id, "edit")}
          create={() => { setSelectedReq(null); setPanel("request-form"); }}
          pagination={pageControls}/>
      ))}
      {tab === "capacities" && (
        <>
          <div className="nw-section-title">
            <h2>
              Contratistas con capacidad <span>{caps.total}</span>
            </h2>
            {canCreateCapacities && (
              <button
                className="nw-btn"
                onClick={() => {
                  setSelectedCap(null);
                  setPanel("capacity-form");
                }}
              >
                <Plus size={16} />
                Publicar capacidad
              </button>
            )}
          </div>
          <p className="nw-help">
            <CircleHelp size={16} />
            Las publicaciones expresan capacidad estimada. Confirma fechas y
            disponibilidad con la obra de origen.
          </p>
          {caps.rows.length ? (
            mode === "kanban" ? (
              <div className="nw-kanban">
                {[
                  "estimated",
                  "pending",
                  "confirmed",
                  "committed",
                  "discarded",
                ].map((state) => (
                  <section key={state}>
                    <h3>{labels[state]}</h3>
                    {caps.rows
                      .filter((c) => c.availability === state)
                      .map(capCard)}
                  </section>
                ))}
              </div>
            ) : (
              <div
                className={
                  "nw-cards " + (mode === "list" ? "nw-list-view" : "")
                }
              >
                {caps.rows.map(capCard)}
              </div>
            )
          ) : (
            <Empty title="Aún no hay capacidad publicada" />
          )}
          {pageControls}
        </>
      )}
      {tab === "matches" && (
        <>
          <div className="nw-section-title">
            <h2>Coincidencias y coordinación</h2>
            <span className="nw-muted">
              Sugerencias explicables · Disponibilidad sujeta a confirmación
            </span>
          </div>
          {matches.rows.length ? (
            <div className="nw-cards">{matches.rows.map(matchCard)}</div>
          ) : (
            <Empty title="No se encontraron coincidencias vigentes">
              GALANT compara especialidad, fechas, partidas y capacidad libre
              entre obras diferentes.
            </Empty>
          )}
          {pageControls}
          <h2 className="nw-section-title">Coordinaciones en curso</h2>
          <div className="nw-cards">
            {coords.rows.map((c) => (
              <article className="nw-card" key={c.id}>
                <Badge value={c.state} />
                <h3>{c.requirement}</h3>
                <b>{c.contractor}</b>
                <p className="nw-muted">
                  {c.origin} → {c.site}
                </p>
                <div className="nw-row nw-wrap">
                  <button
                    className="nw-btn"
                    onClick={() => {
                      setActiveCoord(c);
                      setPanel("coordination");
                    }}
                  >
                    Ver coordinación
                  </button>
                  {c.conversation_id && (
                    <button
                      className="nw-btn"
                      onClick={() => {
                        go("messages");
                        setConversationId(c.conversation_id!);
                      }}
                    >
                      Abrir conversación
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        </>
      )}
      {tab === "awards" && (
        <>
          <div className="nw-section-title">
            <h2>Adjudicaciones y partidas</h2>
            <a className="nw-btn" href={"/api/v1/network/report?" + query}>
              Exportar adjudicaciones CSV
            </a>
          </div>
          <p className="nw-help">
            <FileCheck2 size={16} />
            Cada cantidad adjudicada conserva su contratista, responsable,
            estado y habilitación en destino.
          </p>
          {awards.rows.length ? (
            <div className="nw-cards">
              {awards.rows.map((a) => (
                <article className="nw-card" key={a.id}>
                  <div className="nw-row">
                    <span className="nw-site">{a.site}</span>
                    <Badge value={a.state} />
                  </div>
                  <h3>{a.item_name}</h3>
                  <p className="nw-awarded-label">
                    ADJUDICADO A: {a.contractor}
                  </p>
                  <div className="nw-award-quantity">
                    <b>
                      {number(a.quantity)} {a.unit}
                    </b>
                    <span>{number(a.executed)} ejecutadas</span>
                  </div>
                  <p className="nw-muted">{a.clearance?.label}</p>
                  <button
                    className="nw-btn"
                    onClick={() => void openReq(a.requirement_id)}
                  >
                    Ver partida e historial
                  </button>
                </article>
              ))}
            </div>
          ) : (
            <Empty title="Las adjudicaciones aparecerán aquí" />
          )}
          {pageControls}
        </>
      )}
      {tab === "messages" && (
        <div className="nw-messaging">
          <aside>
            <h2>Mensajes</h2>
            {conversations.rows.map((c) => (
              <button
                key={c.id}
                className={conversationId === c.id ? "active" : ""}
                onClick={() => setConversationId(c.id)}
              >
                <b>{c.title}</b>
                <small>{c.site}</small>
                {c.unread > 0 && <span>{c.unread} sin leer</span>}
              </button>
            ))}
            {!conversations.rows.length && (
              <p className="nw-muted">
                Contacta a un residente desde una coincidencia para iniciar una
                conversación.
              </p>
            )}
            {pageControls}
          </aside>
          {conversationId ? (
            <ConversationView
              key={conversationId}
              id={conversationId}
              user={user}
              changed={() => {
                void refresh();
                window.dispatchEvent(new Event("galant-network-changed"));
              }}
            />
          ) : (
            <Empty title="Selecciona una conversación" />
          )}
        </div>
      )}
      {tab === "calendar" && (
        <CalendarView
          query={query}
          open={(ev) => {
            if (ev.kind === "capacity") void openCap(ev.id);
            else void openReq(ev.requirement_id || ev.id);
          }}
        />
      )}
      <datalist id="network-specialties">
        {[
          ...new Set([
            "Carpintería",
            "Electricidad",
            "Gasfitería",
            "Albañilería",
            "Pintura",
            "Enfierradura",
            "Terminaciones",
            ...catalog.specialties,
          ]),
        ].map((s) => (
          <option value={s} key={s} />
        ))}
      </datalist>
      <datalist id="network-units">
        {["un", "m", "m²", "m³", "kg", "gl", "jornada"].map((u) => (
          <option value={u} key={u} />
        ))}
      </datalist>
      {receipt && !panel && <Drawer key="resident-receipt" title="Solicitud enviada" wide quick eyebrow="" onClose={() => setReceipt(null)}><ResidentRequestReceipt req={receipt.req} audio={receipt.audio} close={() => setReceipt(null)}/></Drawer>}
      {panel && (
        <Drawer key="network-panel"
          title={
            panel === "detail"
              ? "Detalle del requerimiento"
              : panel === "publication"
                ? "Gestionar aviso"
              : panel === "request-form"
                ? selectedReq
                  ? "Editar requerimiento"
                  : simpleResident ? "Nuevo requerimiento" : "Nueva necesidad"
                : panel === "capacity-form"
                  ? "Publicar contratista con capacidad"
                  : panel === "capacity-detail"
                    ? "Capacidad del contratista"
                    : panel === "award"
                      ? "Adjudicar partida"
                      : panel === "award-progress"
                        ? "Seguimiento de adjudicación"
                        : panel === "amend"
                          ? "Ampliación formal de partida"
                          : "Coordinación entre obras"
          }
          onClose={() => { if (!quickBusy) setPanel(""); }}
          eyebrow={simpleResident && panel === "request-form" && !selectedReq ? "" : undefined}
          wide={panel === "request-form" || panel === "publication"}
          quick={panel === "publication" || (panel === "request-form" && !selectedReq)}
          workspace={panel === "detail"}
          protectUnsaved={panel === "publication" || panel === "request-form" || panel === "capacity-form" || panel === "detail"}
        >
          {panel === "publication" && selectedReq?.can_review_candidates && (
            <NetworkPublicationForm key={selectedReq.id} requirement={selectedReq} done={saved} />
          )}
          {panel === "request-form" && (
            selectedReq
              ? <RequirementForm catalog={catalog} canPublishFacebook={user.role === "admin"} current={selectedReq} done={saved} />
              : simpleResident ? <ResidentQuickRequest catalog={catalog} email={user.email} activeSite={site}
                  cancel={() => setPanel("")} onBusy={setQuickBusy} done={(req, audio) => { saved("Necesidad enviada a gestión.", req); setReceipt({req, audio}); }}/>
                : <NetworkQuickForm catalog={catalog} done={saved} />
          )}
          {panel === "capacity-form" && (
            <CapacityForm
              catalog={catalog}
              current={selectedCap || undefined}
              done={saved}
            />
          )}
          {panel === "award" && selectedReq && selectedItem && (
            <AwardForm
              req={selectedReq}
              item={selectedItem}
              catalog={catalog}
              done={(message) => {
                saved(message);
                void openReq(selectedReq.id);
              }}
            />
          )}
          {panel === "award-progress" && selectedAward && (
            <AwardProgressForm
              award={selectedAward}
              done={(message) => {
                saved(message);
                void openReq(selectedAward.requirement_id);
              }}
            />
          )}
          {panel === "award-revision" && selectedAward && selectedItem && (
            <AwardRevisionForm
              award={selectedAward}
              item={selectedItem}
              done={(message) => {
                saved(message);
                void openReq(selectedAward.requirement_id);
              }}
            />
          )}
          {panel === "amend" && selectedReq && selectedItem && (
            <AmendmentForm
              item={selectedItem}
              done={(message) => {
                saved(message);
                void openReq(selectedReq.id);
              }}
            />
          )}
          {panel === "detail" && selectedReq && (
            <RequirementWorkspace key={selectedReq.id}
              initialFocus={requirementFocus} specialties={catalog.specialties} communes={catalog.communes ?? []}
              canDeleteContact={user.role === "admin"}
              canReview={!!selectedReq.can_review_candidates}
              canDecide={user.role === "admin" || (user.role === "resident" && selectedReq.created_by === user.id)}
              resident={user.role === "resident" && !selectedReq.can_review_candidates}
              userId={user.id}
              requirement={selectedReq}
              onEdit={canWriteRequirements ? () => setPanel("request-form") : undefined}
              canTrack={hasAccountPermission(user, "candidates_write")}
              onReviewPublication={selectedReq.can_review_candidates && (selectedReq.facebook?.can_prepare || selectedReq.facebook?.can_register) ? () => setPanel("publication") : undefined}
              onDelete={canWriteRequirements && selectedReq.can_delete ? () => void removeRequirement(selectedReq) : undefined}
              deleting={deletingReq !== null}
              deleteError={deleteError}
              onCapacity={canCoordinate ? (candidate) => void interest({
                id: candidate.id,
                score: candidate.score,
                reasons: candidate.reasons,
                requirement: selectedReq,
                capacity: candidate.capacity,
              }) : undefined}
            >
            <div className="nw-detail">
              <details className="nwc-legacy-summary">
                <summary>Ver información adicional de la solicitud y difusión</summary>
                <div className="nwc-legacy-summary-body">
              <div className="nw-row nw-wrap">
                <Badge value={selectedReq.priority} />
                <Badge value={selectedReq.state} />
                <Badge value={selectedReq.allocation_state} />
              </div>
              {selectedReq.facebook && (
                <div className="nw-surface" aria-label="Publicación de Facebook">
                  <div className="nw-row nw-wrap">
                    <b>Difusión en Facebook</b>
                    <Badge value={
                      selectedReq.facebook.state === "published" ? "confirmed" :
                      selectedReq.facebook.state === "failed" || selectedReq.facebook.state === "uncertain" ? "urgent" :
                      "pending"
                    } />
                  </div>
                  <p className="nw-muted">
                    {{
                      disabled: "Desactivada en el servidor. No se publicará automáticamente.",
                      not_selected: "Esta necesidad se mantiene solo en GALANT, sin difusión en Facebook.",
                      not_queued: "Aún sin aviso externo. Revisa la solicitud desde Gestionar aviso.",
                      registered: "Aviso registrado manualmente. Pendiente de verificación en Meta.",
                      pending: "En cola para publicarse en la página.",
                      sending: "Enviando a Meta. Evita repetir la operación.",
                      published: "Publicado en la página de Facebook.",
                      failed: "Meta rechazó la solicitud. Revisa la configuración.",
                      uncertain: "No se confirmó el resultado. Comprueba Facebook antes de reintentar.",
                      deleted: "Se retiró el aviso de Facebook.",
                      cancelled: "No se publicó el aviso.",
                    }[selectedReq.facebook.state] || selectedReq.facebook.state}
                  </p>
                  {selectedReq.facebook.error && (
                    <p className="nw-muted">{selectedReq.facebook.error}</p>
                  )}
                  {selectedReq.facebook.post_url && (
                    <a href={selectedReq.facebook.post_url} target="_blank" rel="noopener noreferrer">
                      Ver publicación en Facebook
                    </a>
                  )}
                  {user.role === "admin" && selectedReq.facebook.enabled &&
                    selectedReq.state === "published" &&
                    ["not_queued", "failed", "deleted", "cancelled"].includes(selectedReq.facebook.state) && (
                    <button className="nw-btn" onClick={() => {
                      void change("/requirements/" + selectedReq.id + "/facebook/sync")
                        .then(() => net<Requirement>("/requirements/" + selectedReq.id))
                        .then((req) => { setSelectedReq(req); setNotice("Se solicitó la sincronización con Facebook."); })
                        .catch((err) => setError(errorText(err)));
                    }}>
                      Sincronizar con Facebook
                    </button>
                  )}
                </div>
              )}
              <h2>{selectedReq.title}</h2>
              <p className="nw-muted">
                {selectedReq.site} · {selectedReq.specialty} ·{" "}
                {selectedReq.resident}
              </p>
              <p>
                {selectedReq.description ||
                  (!selectedReq.editable
                    ? "Vista colaborativa limitada. Los adjuntos y antecedentes privados corresponden a la obra responsable."
                    : "Sin descripción adicional.")}
              </p>
              <p>
                {selectedReq.start_date_pending ? "Inicio por confirmar" : dateText(selectedReq.start_date) + " → " + dateText(selectedReq.end_date)} · {selectedReq.workers}{" "}
                trabajadores
              </p>
              {canWriteRequirements && selectedReq.editable && (
                <button
                  className="nw-btn"
                  onClick={() => setPanel("request-form")}
                >
                  Editar y reprogramar
                </button>
              )}
                </div>
              </details>
              <h3>Partidas y contratistas adjudicados</h3>
              {selectedReq.items.map((i) => (
                <div className="nw-detail-item" key={i.id}>
                  <div className="nw-row">
                    <h3>{i.name}</h3>
                    <Badge value={i.state} />
                  </div>
                  <div className="nw-item-totals">
                    <span>
                      <b>{number(i.quantity)}</b> solicitadas
                    </span>
                    <span>
                      <b>{number(i.awarded)}</b> adjudicadas
                    </span>
                    <span>
                      <b>{number(i.pending)}</b> pendientes
                    </span>
                    <span>
                      <b>{number(i.executed)}</b> ejecutadas
                    </span>
                  </div>
                  <p className="nw-muted">Unidad: {i.unit}</p>
                  {i.awards.map((a) => (
                    <div className="nw-award-line" key={a.id}>
                      <b>ADJUDICADO A: {a.contractor}</b>
                      <p>
                        {number(a.quantity)} {a.unit} ·{" "}
                        <Badge value={a.state} />
                      </p>
                      <small>{a.clearance?.label}</small>
                      <p className="nw-muted">
                        {dateText(a.start_date)} → {dateText(a.end_date)} ·
                        Responsable: {a.awarded_by}
                      </p>
                      {selectedReq.can_award &&
                        !["revoked", "completed"].includes(a.state) && (
                          <div className="nw-row nw-wrap">
                            <button
                              className="nw-btn"
                              onClick={() => {
                                setSelectedAward(a);
                                setPanel("award-progress");
                              }}
                            >
                              Actualizar seguimiento
                            </button>
                            <button
                              className="nw-btn"
                              onClick={() => {
                                setSelectedAward(a);
                                setSelectedItem(i);
                                setPanel("award-revision");
                              }}
                            >
                              Modificar cantidad o fechas
                            </button>
                          </div>
                        )}
                    </div>
                  ))}
                  {!i.awards.length && (
                    <p className="nw-muted">
                      {selectedReq.editable
                        ? "Sin contratista adjudicado"
                        : "Las adjudicaciones detalladas se consultan desde la obra responsable."}
                    </p>
                  )}
                  {selectedReq.can_award && (
                    <div className="nw-row nw-wrap">
                      {i.pending > 0 && selectedReq.state === "published" && (
                        <button
                          className="nw-btn nw-primary"
                          onClick={() => {
                            setSelectedItem(i);
                            setPanel("award");
                          }}
                        >
                          Adjudicar partida
                        </button>
                      )}
                      {user.role === "admin" && selectedReq.state !== "archived" && (
                        <button
                          className="nw-btn"
                          onClick={() => {
                            setSelectedItem(i);
                            setPanel("amend");
                          }}
                        >
                          Ampliar cantidad
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
              {(selectedReq.editable || (selectedReq.state === "archived" && catalog.sites.some(s => s.id === selectedReq.site_id && s.editable))) && (
                <>
                  <h3>Documentación complementaria</h3>
                  <AttachmentList files={files} />
                  {canUpload && selectedReq.editable && <FileUpload
                    kind="requirement_id"
                    id={selectedReq.id}
                    done={() =>
                      void net<Attachment[]>(
                        "/attachments?requirement_id=" + selectedReq.id,
                      ).then(setFiles)
                    }
                  />}
                  <div className="nw-history-heading">
                    <h3>Historial y trazabilidad</h3>
                    <span>{history.total} movimientos</span>
                  </div>
                  <div className="nw-timeline" aria-label="Historial del requerimiento">
                    {history.rows.map((h) => (
                      <details className="nw-history" key={h.id}>
                        <summary>
                          <span className="nw-history-marker" aria-hidden="true">
                            <Clock3 size={14} />
                          </span>
                          <span className="nw-history-summary">
                            <strong>{h.title}</strong>
                            <span>{h.actor} · {dateTime(h.at)}</span>
                          </span>
                        </summary>
                        <div className="nw-history-content">
                          {h.reason && <p><b>Motivo:</b> {h.reason}</p>}
                          {h.details.map((detail, i) => (
                            <div className="nw-history-change" key={detail.label + i}>
                              <b>{detail.label}</b>
                              {detail.before !== null && (
                                <span>Antes: {detail.before}</span>
                              )}
                              <span>{detail.before === null ? "Valor: " : "Ahora: "}{detail.after}</span>
                            </div>
                          ))}
                          {!h.details.length && !h.reason && (
                            <p>Actividad registrada correctamente.</p>
                          )}
                        </div>
                      </details>
                    ))}
                    {!history.rows.length && (
                      <p className="nw-muted">Todavía no hay movimientos registrados.</p>
                    )}
                  </div>
                </>
              )}
            </div>
            </RequirementWorkspace>
          )}
          {panel === "capacity-detail" && selectedCap && (
            <div className="nw-detail">
              <Badge value={selectedCap.availability} />
              <h2>{selectedCap.contractor}</h2>
              <p>
                {selectedCap.site} · {selectedCap.specialty}
              </p>
              <p>RUT: {selectedCap.rut || "Sin registro"}</p>
              <p>{labels[selectedCap.situation]}</p>
              <div className="nw-capacity-number">
                <strong>{selectedCap.workers}</strong>
                <span>
                  trabajadores estimados
                  <br />
                  Desde {dateText(selectedCap.available_date)}
                </span>
              </div>
              <p>{selectedCap.notes}</p>
              <p className="nw-callout">
                {selectedCap.expired
                  ? "Publicación caducada. Renueva su vigencia antes de coordinar."
                  : "La capacidad publicada requiere confirmación y coordinación. No constituye una asignación."}
              </p>
              <h3>Partidas pendientes</h3>
              {selectedCap.pending_items.map((i, index) => (
                <p key={index}>
                  {i.name} · {number(i.quantity)} {i.unit} ·{" "}
                  {dateText(i.end_date)}
                </p>
              ))}
              <div className="nw-row nw-wrap">
                {canCoordinate && !selectedCap.expired && selectedCap.state === "published" && !["discarded", "committed"].includes(selectedCap.availability) && <button
                  className="nw-btn nw-primary"
                  onClick={() => void contactCap(selectedCap)}
                >
                  Contactar residente
                </button>}
                {canWriteCapacities && selectedCap.editable && (
                  <>
                    <button
                      className="nw-btn"
                      onClick={() => setPanel("capacity-form")}
                    >
                      Actualizar capacidad
                    </button>
                    <RenewButton cap={selectedCap} done={saved} />
                  </>
                )}
              </div>
              {selectedCap.state === "archived" && <p className="nw-callout">Disponibilidad retirada de la red. Se conserva su historial.</p>}
              {canWriteCapacities && selectedCap.can_delete && <section className="nw-delete-section">
                <h3>Eliminar publicación</h3>
                <p>Retira esta disponibilidad de Red de Obras sin eliminar la ficha del contratista.</p>
                {deleteError && <p role="alert" className="nw-error">{deleteError}</p>}
                <button type="button" className="nw-btn nw-request-delete" disabled={deletingReq !== null} onClick={() => void removeCapacity(selectedCap)}><Trash2 size={16}/> {deletingReq ? "Eliminando…" : "Eliminar disponibilidad"}</button>
              </section>}
            </div>
          )}
          {panel === "coordination" && activeCoord && (
            <CoordinationForm
              current={activeCoord}
              canEdit={canCoordinate}
              openCapacity={() => void openCap(activeCoord.capacity_id)}
              done={saved}
            />
          )}
        </Drawer>
      )}
    </section>
  );
}

function Bars({ values }: { values: Record<string, number> }) {
  const max = Math.max(...Object.values(values), 1);
  return Object.keys(values).length ? (
    <div className="nw-bars">
      {Object.entries(values).map(([label, value]) => (
        <div key={label}>
          <div>
            <span>{label}</span>
            <b>{value}</b>
          </div>
          <progress max={max} value={value} aria-label={label} />
        </div>
      ))}
    </div>
  ) : (
    <p className="nw-muted">Sin requerimientos activos para estos filtros.</p>
  );
}
function AttachmentList({ files }: { files: Attachment[] }) {
  return (
    <div className="nw-attachments">
      {files.map((f) => (
        <a href={"/api/v1/network/attachments/" + f.id + "/file"} key={f.id}>
          {f.filename}
          <small>{number(Math.ceil(f.size / 1024))} KB</small>
        </a>
      ))}
      {!files.length && <p className="nw-muted">Sin archivos adjuntos.</p>}
    </div>
  );
}
function FileUpload({
  kind,
  id,
  done,
}: {
  kind: "requirement_id" | "conversation_id";
  id: string;
  done: () => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  return (
    <div className="nw-upload">
      <label>
        Adjuntar PDF, JPG o PNG
        <input
          type="file"
          accept=".pdf,.jpg,.jpeg,.png"
          disabled={busy}
          onChange={(e) => {
            const file = e.target.files?.[0];
            const input = e.target;
            if (!file) return;
            setBusy(true);
            setError("");
            setNotice("");
            void attach(file, kind, id)
              .then(() => {
                done();
                setNotice("Archivo adjuntado.");
              })
              .catch((err) => setError(errorText(err)))
              .finally(() => {
                setBusy(false);
                input.value = "";
              });
          }}
        />
      </label>
      {busy && <p role="status">Adjuntando archivo…</p>}
      {notice && <p role="status">{notice}</p>}
      {error && (
        <p role="alert" className="nw-error">
          {error}
        </p>
      )}
    </div>
  );
}
function ConversationView({
  id,
  user,
  changed,
}: {
  id: string;
  user: Profile;
  changed: () => void;
}) {
  const [data, setData] = useState<Messages | null>(null),
    [files, setFiles] = useState<Attachment[]>([]),
    [draft, setDraft] = useState("");
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [admins, setAdmins] = useState<
      { id: string; name: string; role: string }[]
    >([]);
  const clientKey = useRef(crypto.randomUUID()),
    scroll = useRef<HTMLDivElement>(null),
    first = useRef(true);
  const lastMarkedRead = useRef<string | null>(null);
  const visibleConversation = useRef(id);
  visibleConversation.current = id;
  const refresh = useCallback(async () => {
    const [next, f] = await Promise.all([
      net<Messages>("/conversations/" + id + "/messages"),
      net<Attachment[]>("/attachments?conversation_id=" + id),
    ]);
    if (visibleConversation.current !== id) return;
    setData((old) => {
      const merged = old && old.rows.length > 50
        ? {
            ...next,
            rows: [
              ...old.rows.filter((r) => !next.rows.some((n) => n.id === r.id)),
              ...next.rows,
            ],
          }
        : next;
      return JSON.stringify(old) === JSON.stringify(merged) ? old : merged;
    });
    setFiles(old => JSON.stringify(old) === JSON.stringify(f) ? old : f);
    const last = next.rows.at(-1);
    const readKey = last ? `${id}:${last.id}` : null;
    if (last && readKey !== lastMarkedRead.current && !document.hidden) {
      await change("/conversations/" + id + "/read?last_message_id=" + last.id);
      if (visibleConversation.current === id) lastMarkedRead.current = readKey;
    }
  }, [id]);
  useEffect(() => {
    let active = true;
    let polling = false;
    const update = () => {
      if (document.hidden || polling) return;
      polling = true;
      void refresh().catch((err) => {
        if (active) setError(errorText(err));
      }).finally(() => { polling = false; });
    };
    update();
    const timer = window.setInterval(update, 4000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [refresh]);
  useEffect(() => {
    if (first.current && data?.rows.length) {
      scroll.current?.scrollTo({ top: scroll.current.scrollHeight });
      first.current = false;
    }
  }, [data]);
  useEffect(() => {
    if (user.role === "admin")
      void net<typeof admins>("/users")
        .then((a) => setAdmins(a.filter((p) => p.role === "admin")))
        .catch((err) => setError(errorText(err)));
  }, [user.role]);
  async function send(e: FormEvent) {
    e.preventDefault();
    if (!draft.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await change("/conversations/" + id + "/messages", {
        body: draft.trim(),
        client_key: clientKey.current,
      });
      setDraft("");
      clientKey.current = crypto.randomUUID();
      await refresh();
      changed();
      scroll.current?.scrollTo({
        top: scroll.current.scrollHeight,
        behavior: "smooth",
      });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="nw-chat">
      <header>
        <h3>Conversación de coordinación</h3>
        <div className="galant-chat-participants" aria-label="Participantes de la conversación">
          {data?.participants.map(p=><span className="galant-person-row galant-participant" key={p.id}>
            <PersonAvatar name={p.name} size="xs" />
            <span><strong>{p.name}</strong><small>{p.sites.length ? p.sites.join(", ") : "Administración"}</small></span>
          </span>)}
        </div>
        {user.role === "admin" && (
          <label>
            Incorporar coordinador
            <select
              aria-label="Incorporar coordinador"
              value=""
              onChange={(e) => {
                if (e.target.value)
                  void change("/conversations/" + id + "/participants", {
                    user_id: e.target.value,
                  })
                    .then(() => refresh())
                    .catch((err) => setError(errorText(err)));
              }}
            >
              <option value="">Seleccionar administrador</option>
              {admins
                .filter((a) => !data?.participants.some((p) => p.id === a.id))
                .map((a) => (
                  <option value={a.id} key={a.id}>
                    {a.name}
                  </option>
                ))}
            </select>
          </label>
        )}
      </header>
      {error && (
        <p className="nw-error" role="alert">
          {error}
        </p>
      )}
      <div
        className="nw-chat-history"
        ref={scroll}
        aria-label="Historial de mensajes"
      >
        {data?.next_before && (
          <button
            className="nw-btn"
            onClick={() =>
              void net<Messages>(
                "/conversations/" + id + "/messages?before=" + data.next_before,
              )
                .then((older) =>
                  setData((old) =>
                    old
                      ? {
                          ...old,
                          rows: [...older.rows, ...old.rows],
                          next_before: older.next_before,
                        }
                      : older,
                  ),
                )
                .catch((err) => setError(errorText(err)))
            }
          >
            Cargar mensajes anteriores
          </button>
        )}
        {data?.rows.map((m) => (
          <article
            className={"nw-message " + (m.sender_id === user.id ? "mine" : "")}
            key={m.id}
          >
            <div className="galant-message-author galant-person-row"><PersonAvatar name={m.sender} size="xs" /><b>{m.sender}</b></div>
            <p>{m.body}</p>
            <small>{dateTime(m.created_at)}</small>
          </article>
        ))}
        {data && !data.rows.length && (
          <Empty title="Inicia la coordinación">
            Confirma fechas, capacidad y las partidas con el residente de
            origen.
          </Empty>
        )}
      </div>
      {hasAccountPermission(user, "messages_send") && <form className="nw-chat-compose" onSubmit={(e) => void send(e)}>
        <label className="nw-sr-only" htmlFor="network-message">
          Escribir mensaje
        </label>
        <textarea
          id="network-message"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Escribe un mensaje al residente…"
          required
          maxLength={10000}
          rows={2}
        />
        <button
          className="nw-btn nw-primary"
          disabled={busy || !draft.trim()}
          aria-label="Enviar mensaje"
        >
          <Send size={18} />
          {busy ? "Enviando…" : "Enviar"}
        </button>
      </form>}
      <details className="nw-chat-files">
        <summary>Archivos de la conversación ({files.length})</summary>
        <AttachmentList files={files} />
        {hasAccountPermission(user, "attachments_upload") && <FileUpload
          kind="conversation_id"
          id={id}
          done={() => void refresh().catch((err) => setError(errorText(err)))}
        />}
      </details>
    </section>
  );
}
function CoordinationForm({
  current,
  canEdit,
  openCapacity,
  done,
}: {
  current: Coordination;
  canEdit: boolean;
  openCapacity: () => void;
  done: (message: string) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const next = steps[steps.indexOf(current.state) + 1];
  return (
    <form
      className="nw-form"
      onSubmit={(e) => {
        e.preventDefault();
        const d = new FormData(e.currentTarget);
        setBusy(true);
        setError("");
        void change(
          "/coordinations/" + current.id,
          {
            state: d.get("state"),
            version: current.version,
            reason: d.get("reason"),
          },
          "PATCH",
        )
          .then(() => done("Coordinación actualizada y notificada."))
          .catch((err) => setError(errorText(err)))
          .finally(() => setBusy(false));
      }}
    >
      <Badge value={current.state} />
      <h3>{current.requirement}</h3>
      <p>{current.contractor}</p>
      <p>
        {current.origin} → {current.site}
      </p>
      <ol className="nw-timeline">
        {steps.map((s, i) => (
          <li
            className={i <= steps.indexOf(current.state) ? "done" : ""}
            key={s}
          >
            {labels[s]}
          </li>
        ))}
      </ol>
      <button type="button" className="nw-btn" onClick={openCapacity}>
        Ver o confirmar capacidad en origen
      </button>
      {canEdit && next &&
        !["rejected", "cancelled", "finished"].includes(current.state) && (
          <>
            <label>
              Próximo estado
              <select name="state">
                <option value={next}>{labels[next]}</option>
                <option value="rejected">Rechazar propuesta</option>
                <option value="cancelled">Cancelar coordinación</option>
              </select>
            </label>
            <label>
              Motivo u observaciones
              <textarea name="reason" maxLength={2000} />
            </label>
            <p className="nw-muted">
              La confirmación corresponde a la obra de origen. La aprobación e
              habilitación requieren autorización administrativa.
            </p>
            {error && (
              <p className="nw-error" role="alert">
                {error}
              </p>
            )}
            <button className="nw-btn nw-primary" disabled={busy}>
              {busy ? "Guardando…" : "Actualizar coordinación"}
            </button>
          </>
        )}
    </form>
  );
}
function AmendmentForm({
  item,
  done,
}: {
  item: Item;
  done: (message: string) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <form
      className="nw-form"
      onSubmit={(e) => {
        e.preventDefault();
        const d = new FormData(e.currentTarget);
        setBusy(true);
        void change("/items/" + item.id + "/amend", {
          quantity: Number(d.get("quantity")),
          reason: d.get("reason"),
        })
          .then(() => done("Ampliación formal registrada."))
          .catch((err) => setError(errorText(err)))
          .finally(() => setBusy(false));
      }}
    >
      <h3>{item.name}</h3>
      <p>
        Cantidad actual: {number(item.quantity)} {item.unit}
      </p>
      <label>
        Nueva cantidad total
        <input
          name="quantity"
          type="number"
          min={item.quantity + 0.001}
          step="0.001"
          required
        />
      </label>
      <label>
        Motivo de la ampliación
        <textarea name="reason" minLength={5} maxLength={2000} required />
      </label>
      {error && (
        <p role="alert" className="nw-error">
          {error}
        </p>
      )}
      <button className="nw-btn nw-primary" disabled={busy}>
        {busy ? "Guardando…" : "Confirmar ampliación"}
      </button>
    </form>
  );
}
function RenewButton({
  cap,
  done,
}: {
  cap: Capacity;
  done: (message: string) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <>
      <button
        className="nw-btn"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          void change("/capacities/" + cap.id + "/renew", {
            version: cap.version,
            validity_days: 14,
          })
            .then(() => done("Vigencia renovada por 14 días."))
            .catch((err) => setError(errorText(err)))
            .finally(() => setBusy(false));
        }}
      >
        {busy ? "Renovando…" : "Renovar 14 días"}
      </button>
      {error && (
        <p className="nw-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
function CalendarView({
  query,
  open,
}: {
  query: string;
  open: (event: CalendarEvent) => void;
}) {
  const [cursor, setCursor] = useState(todayISO()),
    [weekly, setWeekly] = useState(false),
    [events, setEvents] = useState<CalendarEvent[]>([]),
    [error, setError] = useState("");
  const selected = new Date(cursor + "T12:00:00");
  const firstDay = weekly
    ? new Date(selected)
    : new Date(selected.getFullYear(), selected.getMonth(), 1, 12);
  firstDay.setDate(firstDay.getDate() - ((firstDay.getDay() + 6) % 7));
  const iso = (d: Date) =>
    d.getFullYear() +
    "-" +
    String(d.getMonth() + 1).padStart(2, "0") +
    "-" +
    String(d.getDate()).padStart(2, "0");
  const days = Array.from({ length: weekly ? 7 : 42 }, (_, i) => {
    const d = new Date(firstDay);
    d.setDate(d.getDate() + i);
    return iso(d);
  });
  const start = days[0],
    end = days.at(-1)!;
  useEffect(() => {
    let active = true;
    const load = () =>
      void net<CalendarEvent[]>(
        "/calendar?start=" + start + "&end=" + end + (query ? "&" + query : ""),
      )
        .then((r) => {
          if (active) {
            setEvents(r);
            setError("");
          }
        })
        .catch((err) => {
          if (active) setError(errorText(err));
        });
    load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, 10000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [query, start, end]);
  function move(dir: number) {
    const d = new Date(selected);
    if (weekly) d.setDate(d.getDate() + 7 * dir);
    else {
      d.setDate(1);
      d.setMonth(d.getMonth() + dir);
    }
    setCursor(iso(d));
  }
  return (
    <div className="nw-calendar">
      <div className="nw-section-title">
        <h2>
          {selected.toLocaleDateString("es-CL", {
            month: "long",
            year: "numeric",
          })}
        </h2>
        <div className="nw-row nw-wrap">
          <button
            className="nw-icon"
            aria-label="Período anterior"
            onClick={() => move(-1)}
          >
            <ChevronLeft size={18} />
          </button>
          <button className="nw-btn" onClick={() => setCursor(todayISO())}>
            Hoy
          </button>
          <button
            className="nw-icon"
            aria-label="Período siguiente"
            onClick={() => move(1)}
          >
            <ChevronRight size={18} />
          </button>
          <select
            aria-label="Vista de calendario"
            value={weekly ? "week" : "month"}
            onChange={(e) => setWeekly(e.target.value === "week")}
          >
            <option value="month">Mes</option>
            <option value="week">Semana</option>
          </select>
        </div>
      </div>
      <p className="nw-muted">
        Selecciona un evento para ver su detalle y reprogramar desde la obra
        autorizada.
      </p>
      {error && (
        <p className="nw-error" role="alert">
          {error}
        </p>
      )}
      <div className="nw-calendar-scroll">
        <div className="nw-calendar-grid">
          {[
            "Lunes",
            "Martes",
            "Miércoles",
            "Jueves",
            "Viernes",
            "Sábado",
            "Domingo",
          ].map((d) => (
            <b className="nw-calendar-weekday" key={d}>
              {d}
            </b>
          ))}
          {days.map((day) => (
            <div
              className={
                "nw-calendar-day " + (day === todayISO() ? "today" : "")
              }
              key={day}
            >
              <time dateTime={day}>{Number(day.slice(-2))}</time>
              {events
                .filter((e) => e.date <= day && e.end_date >= day)
                .map((ev) => (
                  <button
                    key={ev.kind + ev.id}
                    className={"nw-calendar-event " + ev.kind}
                    onClick={() => open(ev)}
                  >
                    <span>
                      {ev.kind === "capacity"
                        ? "Capacidad"
                        : ev.kind === "award"
                          ? "Adjudicación"
                          : "Necesidad"}
                      {ev.overdue ? " · Revisar plazo" : ""}
                    </span>
                    {ev.title}
                  </button>
                ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
