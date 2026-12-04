import { ArrowRight, BriefcaseBusiness, Check, CircleAlert, Clock3, FileCheck2, Plus, Search } from "lucide-react";
import type { ReactNode } from "react";
import type { Catalog, Requirement, RequirementGroup, RequirementHubPage, RequirementFocus, SearchStage } from "./networkApi";
import "./requirements-hub.css";

const GROUPS = [
  ["action", "Requieren tu acción", CircleAlert],
  ["wait", "En gestión", Clock3],
  ["done", "Finalizados", FileCheck2],
] as const;
const STAGES = [
  ["received", "Recibido"], ["management", "Gestión"], ["enabled", "Contactos"],
  ["selected", "Selección"], ["confirmed", "Acuerdo"], ["closed", "Cierre"],
] as const;
const STAGE_INDEX = { received: 0, management: 1, enabled: 2, selected: 3, confirmed: 4, closed: 5 };

function facts(req: Requirement) {
  const stage = req.search_stage ?? "received";
  const closed = stage === "closed";
  const returned = !!req.return_reason && !closed;
  const draft = req.state === "draft" && !returned;
  const action = req.hub_group === "action";
  const label = closed ? req.search_result === "agreement" ? "Búsqueda resuelta" :
    req.search_result === "no_agreement" ? "Cerrado sin acuerdo" :
    req.state === "cancelled" ? "Cancelada" : req.state === "archived" ? "Retirada de la red" : "Finalizado" :
    returned ? "Solicitud por corregir" : draft ? "Borrador sin enviar" :
    stage === "confirmed" ? "Acuerdo confirmado" : stage === "selected" ? "En selección" :
    stage === "enabled" ? "Contactos disponibles" :
    stage === "management" && req.publish_to_facebook ? "En búsqueda" : "Recibido por gestión";
  const names = req.hub_names?.join(", ");
  const next = closed ? req.search_result === "agreement" ? names ? "Elegido: "+names : "Acuerdo registrado" :
    req.search_result === "no_agreement" ? "Sin contratista confirmado" : "Consulta el historial" :
    returned ? req.return_reason : draft ? "Completa y envía la solicitud" :
    stage === "confirmed" ? (names ? names+" · " : "")+"Listo para finalizar" : stage === "selected" ? "Confirma el acuerdo con "+(names || "el contratista") :
    stage === "enabled" ? (req.approved_contacts ?? 0) + " contratista(s) aprobado(s)" :
    req.publish_to_facebook ? "Esperando contactos aprobados" : "Gestión revisará la solicitud";
  const button = closed ? "Ver resultado" : action && (returned || draft) ? "Corregir solicitud" :
    action && stage === "confirmed" ? "Revisar y cerrar" : action && stage === "selected" ? "Confirmar acuerdo" :
    action && stage === "enabled" ? "Revisar prospectos" : action && req.workflow_task?.action === "manage" ? "Gestionar" : "Ver avance";
  const index = returned ? 1 : draft ? 0 : STAGE_INDEX[stage];
  const focus: RequirementFocus | undefined = closed ? "result" :
    action && stage === "confirmed" ? "close" :
    action && stage === "selected" ? "confirm" :
    action && stage === "enabled" ? "prospects" : undefined;
  const completed = new Set<SearchStage>(req.completed_stages ??
    (req.search_result === "agreement" ? STAGES.map(([key]) => key) :
      req.search_result === "no_agreement" ? ["received", "management", "closed"] : []));
  return { closed, returned, draft, action, label, next, button, index, focus, completed };
}

export default function RequirementsHub({ page, filter, onFilter, search, onSearch, site, onSite, zone, onZone, sites, canCreate,
  resident, mine, onMine, onClear, extraFilters, loading, latest, open, edit, create, pagination }: {
  page: RequirementHubPage; filter: RequirementGroup; onFilter: (value: RequirementGroup) => void;
  search: string; onSearch: (value: string) => void; site: string; onSite: (value: string) => void;
  zone: string; onZone: (value:string)=>void;
  sites: Catalog["sites"]; canCreate: boolean; resident: boolean; mine: boolean;
  onMine: (value: boolean) => void; onClear: () => void; extraFilters: boolean; loading: boolean; latest: string;
  open: (id: string, focus?: RequirementFocus) => void; edit: (id: string) => void; create: () => void; pagination: ReactNode;
}) {
  const cards = [["all", "Todos", BriefcaseBusiness], ...GROUPS] as const;
  const scope = resident && mine ? sites.filter(work => work.editable) : sites;
  const zones = [...new Set(scope.map(s=>s.public_location).filter((v):v is string=>!!v))].sort();
  return <section className="nwh" aria-label="Bandeja de requerimientos">
    <header className="nwh-head">
      <div><h2>{resident ? "Mis requerimientos" : "Gestión de requerimientos"}</h2>
        <p>{resident ? (mine ? (scope.length === 1 ? scope[0].name : "Tus obras autorizadas") : "Toda la red") + " · Sigue el avance de tus solicitudes" : "Supervisa las solicitudes de las obras"}</p></div>
      {canCreate && <button className="nw-btn nw-primary" type="button" onClick={create}><Plus size={17}/> Nueva solicitud</button>}
    </header>
    {latest && page.rows.some(r => r.id === latest && r.state === "published") &&
      <div className="nwh-received" role="status"><Check size={18}/> Requerimiento recibido. Sigue su avance aquí.</div>}
    <div className="nwh-metrics" role="group" aria-label="Filtrar por estado">
      {cards.map(([key, label, Icon]) => <button key={key} type="button" className={"nwh-metric nwh-" + key}
        aria-pressed={filter === key} onClick={() => onFilter(key)}>
        <span className="nwh-icon"><Icon size={18}/></span><strong>{page.counts?.[key] ?? "—"}</strong>
        <span>{!resident && key === "action" ? "Requieren acción" : label}</span>
      </button>)}
    </div>
    <div className="nwh-tools">
      <label className="nwh-search"><Search size={17}/><input aria-label="Buscar requerimientos"
        placeholder="Buscar especialidad, obra o contratista…" value={search} onChange={e => onSearch(e.target.value)}/></label>
      {zones.length>1 && <select aria-label="Filtrar por zona" value={zone} onChange={e=>onZone(e.target.value)}><option value="">Todas las zonas</option>{zones.map(z=><option key={z} value={z}>{z}</option>)}</select>}
      {scope.length > 1 && <select aria-label="Filtrar por obra" value={site} onChange={e => onSite(e.target.value)}>
        <option value="">Todas las obras</option>{scope.filter(s=>!zone||s.public_location===zone).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>}
      {resident && <select aria-label="Alcance de requerimientos" value={mine ? "mine" : "all"} onChange={e => onMine(e.target.value === "mine")}>
        <option value="mine">Mis obras</option><option value="all">Toda la red</option>
      </select>}
      {(search || site || zone || extraFilters || filter !== "all") && <button className="nw-btn" type="button" onClick={onClear}>Limpiar filtros</button>}
      <small>{loading ? "Actualizando…" : page.total + " solicitudes"}</small>
    </div>
    {!page.rows.length && <div className="nwh-empty" role="status">{loading ? "Cargando solicitudes…" : "No hay solicitudes para estos filtros."}</div>}
    {GROUPS.map(([key, label, Icon]) => {
      const rows = page.rows.filter(r => r.hub_group === key);
      if (!rows.length || (filter !== "all" && filter !== key)) return null;
      const heading = !resident && key === "action" ? "Requieren acción" : label;
      return <section key={key} className="nwh-group" aria-label={heading}>
        <h3><Icon size={15}/> {heading} · {page.matched_counts?.[key] ?? page.counts?.[key] ?? rows.length}</h3>
        {rows.map(req => {
          const f = facts(req);
          return <article key={req.id} className={"nwh-row nw-card nw-feed-card" + (req.id === latest ? " nwh-latest" : "")}>
            <div className="nwh-identity"><span className="nwh-icon"><BriefcaseBusiness size={20}/></span>
              <div><button type="button" className="nwh-title" onClick={() => open(req.id)}>{req.title}</button>
                <small>{req.site}{req.hub_zone ? " · "+req.hub_zone : ""}{req.title !== req.specialty ? " · " + req.specialty : ""}</small>
                {req.priority === "urgent" && <small className="nwh-urgent">Urgente</small>}
              </div></div>
            <div className={"nwh-status" + (f.returned ? " nwh-error" : f.closed ? " nwh-closed" : "")}>
              <strong>{f.label}</strong><small>{f.next}</small>
              {req.workflow_task?.owner_role && <small>Responsable: {req.workflow_task.owner_role === "resident" ? req.resident : req.workflow_task.owner_name || "Gestión / Supervisor · sin asignar"}</small>}
            </div>
            <ol className="nwh-track" aria-label={"Avance: " + f.label}>
              {STAGES.map(([key, label], i) => {
                const complete = !f.draft && (f.closed ? f.completed.has(key) : i < f.index);
                const current = !f.closed && !f.draft && i === f.index;
                return <li key={key} className={complete ? "complete" : current ? "current" : ""}
                  aria-current={current ? "step" : undefined}>
                  <span aria-hidden="true">{complete ? <Check size={12}/> : i + 1}</span><small>{label}</small>
                </li>;
              })}
            </ol>
            <button type="button" className={"nw-btn nwh-advance" + (f.action ? " nw-primary" : "")}
              onClick={() => f.action && (f.returned || f.draft) ? edit(req.id) : open(req.id, f.focus)}>
              {f.button} <ArrowRight size={15}/>
            </button>
          </article>;
        })}
      </section>;
    })}
    {page.total > 10 && pagination}
  </section>;
}
