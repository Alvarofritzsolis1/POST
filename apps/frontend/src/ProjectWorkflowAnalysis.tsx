import { useEffect, useState } from "react";
import { change, net, type Catalog } from "./networkApi";
import { dateText, dateTime, errorText } from "./NetworkUI";

type Metric = { count: number; days: number | null };
type Breakdown = {group: string; created: number; agreement: number; no_agreement: number};
type Analysis = {
  start: string;
  end: string;
  created: number;
  active: number;
  agreements: number;
  without_agreement: number;
  overdue: number;
  closed_on_time: {count: number; total: number};
  by_site: Breakdown[];
  by_area: Breakdown[];
  weekly: Breakdown[];
  monthly: Breakdown[];
  durations: Record<string, Metric>;
  people: { id: string; name: string; role: string; enabled: boolean; sites: string[];
    last_action: string | null; actions: number; decisions: number; pending: number }[];
  deadline_total: number;
  deadlines: { id: string; title: string; site: string; action: string; responsible: string | null; responsible_role?: string | null;
    deadline: string; days_remaining: number; days_open: number }[];
};

const SECTIONS = [["results", "Resultados"], ["people", "Usuarios"], ["deadlines", "Plazos"]] as const;
const DURATIONS = [
  ["approve", "Primer contacto aprobado"], ["select", "Primera selección"],
  ["confirm", "Primer acuerdo confirmado"], ["network_candidate_search_closed", "Cierre"],
];
const ROLES: Record<string, string> = {
  admin: "Administrador", resident: "Residente", supervisor: "Supervisor", analyst: "Analista",
};

export default function ProjectWorkflowAnalysis({ query, open }: { query: string; open: (id: string) => void }) {
  const [section, setSection] = useState<typeof SECTIONS[number][0]>("results");
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let current = true;
    setAnalysis(null);
    setError("");
    net<Analysis>("/project-analysis?" + query)
      .then(value => { if (current) setAnalysis(value); })
      .catch(reason => { if (current) setError(errorText(reason)); });
    return () => { current = false; };
  }, [query, retry]);

  return <section className="nw-surface nw-workflow-analysis">
    <nav className="nwc-tabs" aria-label="Secciones del análisis">
      {SECTIONS.map(([id, label]) => <button type="button" key={id} className={section === id ? "active" : ""}
        aria-pressed={section === id} onClick={() => setSection(id)}>{label}</button>)}
      <a className="nw-btn" href={"/api/v1/network/project-analysis?" +
        (query ? query + "&" : "") + "export=" + section}>Descargar análisis</a>
    </nav>
    {error ? <p className="nw-error" role="alert">{error} <button type="button" onClick={() => setRetry(value => value + 1)}>Reintentar</button></p>
      : !analysis ? <p role="status">Consultando datos de Red de Obras…</p> : <>
        <p className="nw-muted">Periodo de actividad {dateText(analysis.start)} al {dateText(analysis.end)}</p>
        {section === "results" && <>
          <div className="nw-operational-strip">
            <span><b>{analysis.created}</b> creados en el periodo</span>
            <span><b>{analysis.active}</b> activos hoy</span>
            <span><b>{analysis.agreements}</b> cierres con acuerdo</span>
            <span><b>{analysis.without_agreement}</b> cierres sin acuerdo</span>
            <span><b>{analysis.overdue}</b> activos vencidos</span>
            <span><b>{analysis.closed_on_time.total ? analysis.closed_on_time.count + "/" + analysis.closed_on_time.total : "Sin cierres"}</b> dentro del plazo</span>
          </div>
          <div className="nw-analysis-table">
            <table>
              <caption>Días desde la creación hasta el primer hito registrado durante el periodo</caption>
              <thead><tr><th>Hito</th><th>Días promedio</th><th>Solicitudes con registro</th></tr></thead>
              <tbody>{DURATIONS.map(([id, label]) => <tr key={id}><th scope="row">{label}</th>
                <td>{analysis.durations[id]?.days ?? "Sin registros"}</td>
                <td>{analysis.durations[id]?.count ?? 0}</td></tr>)}</tbody>
            </table>
          </div>
          <AnalysisBreakdown title="Resultados por obra" rows={analysis.by_site}/>
          <AnalysisBreakdown title="Resultados por zona" rows={analysis.by_area}/>
          <AnalysisBreakdown title="Evolución semanal" rows={analysis.weekly} chronological/>
          <AnalysisBreakdown title="Evolución mensual" rows={analysis.monthly} chronological/>
        </>}
        {section === "people" && <div className="nw-analysis-table">
          <table>
            <caption>Actividad de gestión registrada por usuario</caption>
            <thead><tr><th>Usuario</th><th>Perfil</th><th>Obras asignadas</th><th>Última acción</th>
              <th>Acciones</th><th>Decisiones</th><th>Solicitudes pendientes</th></tr></thead>
            <tbody>{analysis.people.map(person => <tr key={person.id}>
              <th scope="row">{person.name}{!person.enabled && " · Inactivo"}</th>
              <td>{ROLES[person.role] ?? person.role}</td><td>{person.sites.join(", ") || "Sin asignación por obra"}</td>
              <td>{person.last_action ? dateTime(person.last_action) : "Sin actividad en el periodo"}</td>
              <td>{person.actions}</td><td>{person.decisions}</td><td>{person.pending}</td>
            </tr>)}</tbody>
          </table>
        </div>}
        {section === "deadlines" && (analysis.deadlines.length ? <div className="nw-analysis-table">
          <table>
            <caption>{analysis.deadlines.length} de {analysis.deadline_total} solicitudes activas, ordenadas por plazo</caption>
            <thead><tr><th>Solicitud</th><th>Acción siguiente</th><th>Responsable</th><th>Plazo</th>
              <th>Días abierta</th><th>Estado del plazo</th></tr></thead>
            <tbody>{analysis.deadlines.map(row => <tr key={row.id}>
              <th scope="row"><button type="button" className="nw-text-button" onClick={() => open(row.id)}>{row.title}</button>
                <small>{row.site}</small></th>
              <td>{row.action}</td><td>{row.responsible ?? "Sin responsable asignado"}{row.responsible_role && <small>{ROLES[row.responsible_role] ?? row.responsible_role}</small>}</td>
              <td>{dateText(row.deadline)}</td><td>{row.days_open}</td>
              <td>{row.days_remaining < 0 ? "Vencida por " + Math.abs(row.days_remaining) + " día(s)"
                : row.days_remaining === 0 ? "Vence hoy" : row.days_remaining + " día(s) restantes"}</td>
            </tr>)}</tbody>
          </table>
        </div> : <p>Sin solicitudes activas para estos filtros.</p>)}
      </>}
  </section>;
}

function AnalysisBreakdown({title, rows, chronological = false}: {title: string; rows: Breakdown[]; chronological?: boolean}) {
  return <details className="nw-analysis-breakdown">
    <summary>{title}</summary>
    {rows.length ? <div className="nw-analysis-table">
      <table><thead><tr><th>{chronological ? "Periodo desde" : "Área"}</th><th>Creados</th>
        <th>Cierres con acuerdo</th><th>Cierres sin acuerdo</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.group}><th scope="row">{chronological ? dateText(row.group) : row.group}</th>
          <td>{row.created}</td><td>{row.agreement}</td><td>{row.no_agreement}</td></tr>)}</tbody>
      </table>
    </div> : <p>Sin registros en el periodo.</p>}
  </details>;
}

export function NetworkWorksiteSettings({sites, refresh}: {
  sites: Catalog["sites"];
  refresh: () => Promise<void>;
}) {
  return <details className="nw-surface nw-analysis-breakdown">
    <summary>Obras y zonas públicas</summary>
    <div className="nw-site-zones">
      {sites.map(site => <WorksiteZone key={site.id + ":" + (site.public_location ?? "")} site={site} refresh={refresh}/>)}
    </div>
  </details>;
}

function WorksiteZone({site, refresh}: {site: Catalog["sites"][number]; refresh: () => Promise<void>}) {
  const [location, setLocation] = useState(site.public_location ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return <form onSubmit={async event => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await change("/sites/" + encodeURIComponent(site.id) + "/public-location", {
        public_location: location.trim(), previous_location: site.public_location ?? "",
      }, "PATCH");
      await refresh();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }}>
    <label>{site.name}<input value={location} maxLength={120} placeholder="Comuna o sector aproximado"
      onChange={event => setLocation(event.target.value)}/></label>
    <button className="nw-btn" type="submit" disabled={busy || location.trim() === (site.public_location ?? "")}>
      {busy ? "Guardando…" : "Guardar zona"}
    </button>
    {error && <p className="nw-error" role="alert">{error}</p>}
  </form>;
}
