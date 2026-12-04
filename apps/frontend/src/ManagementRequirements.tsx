import { Plus, Search } from "lucide-react";
import type { ReactNode } from "react";
import type { Catalog, ManagementFilter, Requirement, RequirementHubPage } from "./networkApi";

const FILTERS = [
  ["active", "Activos", "Activos"],
  ["ready", "Fichas por aprobar", "Por aprobar"],
  ["incomplete", "Fichas incompletas", "Incompletos"],
  ["contacts", "Contactos habilitados", "Con contactos"],
  ["done", "Finalizados", "Finalizados"],
] as const;

function status(row: Requirement) {
  if (row.search_closed) return row.search_result === "agreement" ? "Resuelto" : "Finalizado";
  if (row.state === "cancelled") return "Cancelado";
  if (row.state === "archived") return "Archivado";
  if (row.return_reason) return "Devuelto";
  if (row.approved_contacts) return "Contactos habilitados";
  if (row.management_review?.ready) return "Por aprobar";
  if (row.management_review?.incomplete) return "Datos pendientes";
  return row.state === "draft" && !row.workflow_task ? "Borrador" : "Por gestionar";
}

export default function ManagementRequirements({ page, sites, filter, onFilter, search, onSearch, site, onSite,
  zone, onZone, open, create, loading, pagination }: {
  page: RequirementHubPage; sites: Catalog["sites"];
  filter: ManagementFilter; onFilter: (value: ManagementFilter) => void;
  search: string; onSearch: (value: string) => void;
  site: string; onSite: (value: string) => void;
  zone: string; onZone: (value: string) => void;
  open: (id: string) => void; create?: () => void; loading: boolean; pagination: ReactNode;
}) {
  const zones = [...new Set(sites.flatMap(work => work.public_location ? [work.public_location] : []))].sort();
  return <section className="nwh nwh-management" aria-label="Bandeja de gestión de requerimientos">
    <header className="nwh-head">
      <div><h2>Gestión de requerimientos</h2><p>Revisa prospectos y el avance de los contactos con la obra.</p></div>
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
        <option value="">Todas las obras</option>{sites.filter(work => !zone || work.public_location === zone)
          .map(work => <option key={work.id} value={work.id}>{work.name}</option>)}
      </select>
    </div>
    {page.management_source_limited && <p className="nw-muted">Las fichas y la afinidad se calculan con los 1.500 contactos más recientes y los prospectos vinculados.</p>}
    <div className="nwh-management-table">
      <table aria-label="Requerimientos por gestionar" aria-busy={loading}>
        <thead><tr>{["Oficio / obra", "Estado", "Por aprobar", "Contactos habilitados", "Mejor afinidad", "Acción"]
          .map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{page.rows.map(row => <tr key={row.id}>
          <td><strong>{row.specialty}</strong><small>{row.site}{row.hub_zone ? " · " + row.hub_zone : ""}</small>
            {row.title !== row.specialty && <small>{row.title}</small>}
            {row.priority === "urgent" && <small className="nwh-urgent">Urgente</small>}</td>
          <td><span className="nwh-management-state">{status(row)}</span></td>
          <td><strong>{row.management_review?.ready ?? 0}</strong>
            <small>{row.management_review?.incomplete ? row.management_review.incomplete + " fichas incompletas" : "Sin fichas incompletas"}</small></td>
          <td><strong>{row.approved_contacts ?? 0}</strong></td>
          <td>{row.management_review?.best_affinity != null
            ? <><strong>{row.management_review.best_affinity}%</strong><small>Estimada</small></> : "—"}</td>
          <td><button className="nw-btn nw-primary" type="button" aria-label={"Gestionar " + row.title}
            onClick={() => open(row.id)}>Gestionar</button></td>
        </tr>)}</tbody>
      </table>
    </div>
    {!page.rows.length && <p className="nwh-empty" role="status">{loading ? "Cargando solicitudes…" : "No hay solicitudes para estos filtros."}</p>}
    {pagination}
  </section>;
}
