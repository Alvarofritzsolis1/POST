import { Check, CircleAlert, CircleDot, Clock3, Plus, Search } from "lucide-react";
import type { ReactNode } from "react";
import type { Catalog, ManagementFilter, Requirement, RequirementHubPage } from "./networkApi";

const FILTERS = [
  ["active", "Activos", "Activos"],
  ["ready", "Fichas por aprobar", "Por aprobar"],
  ["incomplete", "Fichas incompletas", "Incompletos"],
  ["contacts", "Contactos habilitados", "Con contactos"],
  ["done", "Finalizados", "Finalizados"],
] as const;

function status(row: Requirement): { tone: "good" | "wait" | "bad" | "info"; label: string; next: string } {
  const ready = row.management_review?.ready ?? 0;
  const incomplete = row.management_review?.incomplete ?? 0;
  const contacts = row.approved_contacts ?? 0;
  const names = row.hub_names?.join(", ");
  if (row.search_closed) return row.search_result === "agreement"
    ? { tone: "good", label: "Resuelto", next: names || "Acuerdo registrado" }
    : { tone: "good", label: "Finalizado", next: row.search_result === "no_agreement" ? "Sin acuerdo" : "Gestión cerrada" };
  if (row.state === "cancelled" || row.state === "archived")
    return { tone: "good", label: row.state === "cancelled" ? "Cancelado" : "Archivado", next: "Consulta el historial" };
  if (row.return_reason) return { tone: "bad", label: "Devuelto", next: "Esperar corrección" };
  if (row.search_stage === "confirmed") return { tone: "good", label: "Confirmado", next: names || "Decisión de la obra" };
  if (ready) return { tone: "wait", label: "Por aprobar", next: ready + (ready === 1 ? " ficha lista para revisar" : " fichas listas para revisar") };
  if (incomplete) return { tone: row.priority === "urgent" && !contacts ? "bad" : "wait", label: "Datos pendientes", next: incomplete + (incomplete === 1 ? " ficha requiere revisión" : " fichas requieren revisión") };
  if (contacts) return { tone: "good", label: "Contacto habilitado", next: "Esperar decisión de obra" };
  if (row.state === "draft" && !row.workflow_task) return { tone: "info", label: "Borrador", next: "Completar y enviar solicitud" };
  if (row.facebook?.state === "failed") return { tone: "bad", label: "Error de publicación", next: "Revisar aviso" };
  if (row.facebook?.state === "published") return { tone: "info", label: "En búsqueda", next: "Esperar interesados" };
  return row.priority === "urgent"
    ? { tone: "bad", label: "Urgente por gestionar", next: "Gestionar búsqueda o aviso" }
    : { tone: "info", label: "Por gestionar", next: "Preparar búsqueda o aviso" };
}
const STATE_ICONS = { good: Check, wait: Clock3, bad: CircleAlert, info: CircleDot };

export default function ManagementRequirements({ page, sites, filter, onFilter, search, onSearch, site, onSite,
  zone, onZone, open, create, loading, pagination }: {
  page: RequirementHubPage; sites: Catalog["sites"];
  filter: ManagementFilter; onFilter: (value: ManagementFilter) => void;
  search: string; onSearch: (value: string) => void;
  site: string; onSite: (value: string) => void;
  zone: string; onZone: (value: string) => void;
  open: (id: string) => void; create?: () => void; loading: boolean; pagination: ReactNode;
}) {
  const zones = [...new Set(sites.flatMap(work => work.network_zone ? [work.network_zone] : []))].sort();
  return <section className="nwh nwh-management" aria-label="Bandeja de gestión de requerimientos">
    <header className="nwh-head">
      <div><h2>Gestión de requerimientos</h2><p>Revisa prospectos y habilita el contacto con la obra.</p></div>
      {create && <button className="nw-btn nw-primary" type="button" onClick={create}><Plus size={17}/> Nueva solicitud</button>}
    </header>
    <div className="nwh-management-metrics" aria-label="Indicadores de gestión">
      {FILTERS.map(([id, label]) => <button type="button" key={id} data-filter={id}
        aria-pressed={filter === id} onClick={() => onFilter(filter === id ? "all" : id)}>
        {label}<strong>{page.management_counts?.[id] ?? "—"}</strong>
      </button>)}
    </div>
    <div className="nwh-tools">
      <div className="nwh-management-filters" role="group" aria-label="Estado de gestión">
        <button type="button" aria-pressed={filter === "all"} onClick={() => onFilter("all")}>Todos</button>
        {FILTERS.map(([id, , label]) => <button type="button" key={id} aria-pressed={filter === id} onClick={() => onFilter(id)}>{label}</button>)}
      </div>
      <label className="nwh-search"><Search size={16}/><input aria-label="Buscar requerimientos"
        placeholder="Buscar oficio u obra…" value={search} onChange={event => onSearch(event.target.value)}/></label>
      <select aria-label="Filtrar por zona" value={zone} onChange={event => onZone(event.target.value)}>
        <option value="">Todas las zonas</option>{zones.map(value => <option key={value}>{value}</option>)}
      </select>
      <select aria-label="Filtrar por obra" value={site} onChange={event => onSite(event.target.value)}>
        <option value="">Todas las obras</option>{sites.filter(work => !zone || work.network_zone === zone)
          .map(work => <option key={work.id} value={work.id}>{work.name}</option>)}
      </select>
    </div>
    {page.management_source_limited && <p className="nw-muted">Las fichas y la afinidad se calculan con los 1.500 contactos más recientes y los prospectos vinculados.</p>}
    <div className="nwh-management-table nwh-master-table">
      <table aria-label="Requerimientos por gestionar" aria-busy={loading}>
        <thead><tr>{["Oficio / obra", "Estado", "Por aprobar", "Contactos habilitados", "Mejor afinidad", "Acción"]
          .map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{page.rows.map(row => { const state = status(row); const Icon = STATE_ICONS[state.tone]; return <tr key={row.id} data-tone={state.tone} data-urgent={row.priority === "urgent"}>
          <td><strong title={row.title}>{row.specialty}</strong><small>{row.site}{row.hub_zone ? " · " + row.hub_zone : ""}</small>
            {row.priority === "urgent" && <small className="nwh-urgent">Urgente</small>}</td>
          <td><span className="nwh-management-state" data-tone={state.tone}><Icon size={12} aria-hidden="true"/>{state.label}</span><small className="nwh-next">{state.next}</small></td>
          <td><strong className={row.management_review?.ready ? "nwh-ready" : "nwh-zero"}>{row.management_review?.ready ?? 0}</strong>
            {row.management_review?.incomplete ? <small className="nwh-incomplete"><CircleAlert size={12} aria-hidden="true"/> {row.management_review.incomplete} fichas incompletas</small> : <small>Sin datos pendientes</small>}</td>
          <td><strong className={row.approved_contacts ? "nwh-contact-count" : "nwh-zero"}>{row.approved_contacts ?? 0}</strong></td>
          <td>{row.management_review?.best_affinity != null
            ? <><strong>{row.management_review.best_affinity}%</strong><small>Estimada</small></> : "—"}</td>
          <td><button className="nw-btn nw-primary" type="button" aria-label={"Gestionar " + row.title}
            onClick={() => open(row.id)}>Gestionar</button></td>
        </tr>; })}</tbody>
      </table>
    </div>
    {!page.rows.length && <p className="nwh-empty" role="status">{loading ? "Cargando solicitudes…" : "No hay solicitudes para estos filtros."}</p>}
    {pagination}
  </section>;
}
