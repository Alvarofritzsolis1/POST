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
  stage_metrics?: {label:string; count:number; hours:number|null}[];
  stage_overdue?: number;
  pending_by_role?: Record<string,number>;
  activity_scope?: string;
  stage_compliance: {on_time:number;measured:number};
  participation: {used:number;eligible:number};
  cohort_resolved: number;
  completed_stages: {id:string;title:string;site:string;action:string;responsible:string;
    stage_hours:number;target_hours:number;stage_overdue:boolean;at:string}[];
  people: { id: string; name: string; role: string; enabled: boolean; sites: string[];
    last_action: string | null; actions: number; decisions: number; pending: number;
    recent_actions?: {requirement_id:string; title:string; action:string; at:string}[];
  }[];
  deadline_total: number;
  deadlines: { id: string; title: string; site: string; action: string; responsible: string | null; responsible_role?: string | null;
    deadline: string; days_remaining: number; days_open: number; stage_hours?:number|null; target_hours?:number; stage_overdue?:boolean|null }[];
};

const SECTIONS = [["results", "Resultados"], ["people", "Usuarios"], ["deadlines", "Plazos"]] as const;
const DURATIONS = [
  ["approve", "Primer contacto aprobado"], ["select", "Primera selección"],
  ["confirm", "Primer acuerdo confirmado"], ["network_candidate_search_closed", "Cierre"],
];
const ROLES: Record<string, string> = {
  admin: "Administrador", resident: "Residente", supervisor: "Supervisor", analyst: "Analista",
};

export default function ProjectWorkflowAnalysis({ query, open, sites, site, onSite }: {
  query:string; open:(id:string)=>void; sites:Catalog["sites"]; site:string; onSite:(value:string)=>void;
}) {
  const [section, setSection] = useState<typeof SECTIONS[number][0]>("results");
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [days,setDays] = useState("30");
  const [attention,setAttention] = useState<"pending"|"late"|"done">("pending");
  const [personId,setPersonId] = useState("");
  const [deadlineFilter,setDeadlineFilter] = useState("all");
  const requestQuery = query + (query ? "&" : "") + "days=" + days;
  const person = analysis?.people.find(row=>row.id===personId);

  useEffect(() => {
    let current = true;
    setAnalysis(null);
    setError("");
    net<Analysis>("/project-analysis?" + requestQuery)
      .then(value => { if (current) setAnalysis(value); })
      .catch(reason => { if (current) setError(errorText(reason)); });
    return () => { current = false; };
  }, [requestQuery, retry]);

  return <section className="nw-surface nw-workflow-analysis">
    <nav className="nwc-tabs" aria-label="Secciones del análisis">
      {SECTIONS.map(([id, label]) => <button type="button" key={id} className={section === id ? "active" : ""}
        aria-pressed={section === id} onClick={() => setSection(id)}>{label}</button>)}
      <a className="nw-btn" href={"/api/v1/network/project-analysis?" +
        requestQuery + "&export=" + section}>Exportar CSV</a>
      <label>Periodo <select aria-label="Periodo del análisis" value={days} onChange={e=>setDays(e.target.value)}><option value="7">7 días</option><option value="30">30 días</option><option value="90">90 días</option></select></label>
      <label>Obra <select aria-label="Obra del análisis" value={site} onChange={e=>onSite(e.target.value)}>
        <option value="">Todas las obras</option>{sites.map(work=><option value={work.id} key={work.id}>{work.name}</option>)}
      </select></label>
    </nav>
    {error ? <p className="nw-error" role="alert">{error} <button type="button" onClick={() => setRetry(value => value + 1)}>Reintentar</button></p>
      : !analysis ? <p role="status">Consultando datos de Red de Obras…</p> : <>
        <p className="nw-muted">Periodo de actividad {dateText(analysis.start)} al {dateText(analysis.end)}</p>
        {section === "results" && <>
          <WorkflowResults analysis={analysis} attention={attention} select={setAttention} open={open}/>
          <div className="nw-operational-strip">
            <span><b>{analysis.created}</b> creados en el periodo</span>
            <span><b>{analysis.active}</b> activos hoy</span>
            <span><b>{analysis.agreements}</b> cierres con acuerdo</span>
            <span><b>{analysis.without_agreement}</b> cierres sin acuerdo</span>
            <span><b>{analysis.overdue}</b> activos vencidos</span>
            <span><b>{analysis.stage_overdue??"—"}</b> sobre meta de etapa</span>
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
          <h3>Tiempo transcurrido entre etapas</h3>
          <MetricBars rows={(analysis.stage_metrics??[]).map(row=>({label:row.label,value:row.hours,caption:row.count+" casos · horas"}))}/>
          <h3>Obligaciones pendientes por cargo</h3>
          <MetricBars rows={Object.entries(analysis.pending_by_role??{}).map(([role,value])=>({label:ROLES[role]??role,value,caption:"solicitudes"}))}/>
          <h3>Evolución semanal · cierres con acuerdo</h3>
          <MetricBars rows={analysis.weekly.map(row=>({label:dateText(row.group),value:row.agreement,caption:"de "+row.created+" nuevas en esa semana"}))}/>
          <AnalysisBreakdown title="Resultados por obra" rows={analysis.by_site}/>
          <AnalysisBreakdown title="Resultados por zona" rows={analysis.by_area}/>
          <AnalysisBreakdown title="Evolución semanal" rows={analysis.weekly} chronological/>
          <AnalysisBreakdown title="Evolución mensual" rows={analysis.monthly} chronological/>
        </>}
        {section === "people" && <div className="nw-analysis-table">
          <table>
            <caption>Actividad de gestión registrada por usuario</caption>
            <thead><tr><th>Usuario</th><th>Perfil</th><th>Obras asignadas</th><th>Última acción</th>
              <th>Acciones</th><th>Decisiones</th><th>Solicitudes pendientes</th><th>Detalle</th></tr></thead>
            <tbody>{analysis.people.map(person => <tr key={person.id}>
              <th scope="row">{person.name}{!person.enabled && " · Inactivo"}</th>
              <td>{ROLES[person.role] ?? person.role}</td><td>{person.sites.join(", ") || "Sin asignación por obra"}</td>
              <td>{person.last_action ? dateTime(person.last_action) : "Sin actividad en el periodo"}</td>
              <td>{person.actions}</td><td>{person.decisions}</td><td>{person.pending}</td><td><button className="nw-btn" onClick={()=>setPersonId(person.id)}>Detalle</button></td>
            </tr>)}</tbody>
          </table>
        </div>}
        {section === "people" && person && <section className="nw-surface"><div className="nw-section-title"><h3>{person.name}</h3><button className="nw-btn" onClick={()=>setPersonId("")}>Cerrar detalle</button></div><p>{ROLES[person.role]??person.role} · {person.pending} solicitudes pendientes</p><h4>Actividad reciente</h4>{person.recent_actions?.length ? person.recent_actions.map((a,i)=><p key={i}><button className="nw-text-button" onClick={()=>open(a.requirement_id)}>{a.title}</button> · {a.action} · {dateTime(a.at)}</p>):<p>Sin registros en el periodo</p>}</section>}
        {section === "deadlines" && <label>Mostrar <select value={deadlineFilter} onChange={e=>setDeadlineFilter(e.target.value)}><option value="all">Todas las pendientes</option><option value="late">Vencidas</option><option value="current">En plazo</option></select></label>}
        {section === "deadlines" && (analysis.deadlines.length ? <div className="nw-analysis-table">
          <table>
            <caption>{analysis.deadlines.length} de {analysis.deadline_total} solicitudes activas, ordenadas por plazo</caption>
            <thead><tr><th>Solicitud</th><th>Acción siguiente</th><th>Responsable</th><th>Plazo</th>
              <th>Días abierta</th><th>Meta de etapa</th><th>Estado del plazo</th></tr></thead>
            <tbody>{analysis.deadlines.filter(row=>deadlineFilter==="all" || (deadlineFilter==="late" ? row.days_remaining<0 : row.days_remaining>=0)).map(row => <tr key={row.id}>
              <th scope="row"><button type="button" className="nw-text-button" onClick={() => open(row.id)}>{row.title}</button>
                <small>{row.site}</small></th>
              <td>{row.action}</td><td>{row.responsible ?? "Sin responsable asignado"}{row.responsible_role && <small>{ROLES[row.responsible_role] ?? row.responsible_role}</small>}</td>
              <td>{dateText(row.deadline)}</td><td>{row.days_open}</td><td>{row.stage_hours==null?"Sin hito fiable":row.stage_hours+" / "+row.target_hours+" h"}{row.stage_overdue&&<small style={{color:"#a2342c"}}>Meta vencida</small>}</td>
              <td>{row.days_remaining < 0 ? "Vencida por " + Math.abs(row.days_remaining) + " día(s)"
                : row.days_remaining === 0 ? "Vence hoy" : row.days_remaining + " día(s) restantes"}</td>
            </tr>)}</tbody>
          </table>
        </div> : <p>Sin solicitudes activas para estos filtros.</p>)}
      </>}
  </section>;
}

function WorkflowResults({analysis, attention, select, open}: {
  analysis:Analysis; attention:"pending"|"late"|"done"; select:(value:"pending"|"late"|"done")=>void; open:(id:string)=>void;
}) {
  const percent=(n:number,d:number)=>d ? Math.round(n/d*100)+"%" : "—";
  const compliance=analysis.stage_compliance;
  const participation=analysis.participation;
  const rows=attention==="done" ? analysis.completed_stages :
    analysis.deadlines.filter(row=>attention==="pending" || row.stage_overdue);
  return <>
    <div className="nw-analysis-kpis">
      <article><small>Resueltas</small><strong>{analysis.agreements}</strong><small>{percent(analysis.cohort_resolved,analysis.created)} de las {analysis.created} solicitudes creadas en el periodo</small></article>
      <article><small>Vencidas</small><strong>{analysis.stage_overdue ?? 0}</strong><small>{analysis.active} solicitudes abiertas</small></article>
      <article><small>Cumplimiento</small><strong>{percent(compliance.on_time,compliance.measured)}</strong><small>{compliance.on_time}/{compliance.measured} etapas completadas y medidas</small></article>
      <article><small>Participación</small><strong>{percent(participation.used,participation.eligible)}</strong><small>{participation.used}/{participation.eligible} usuarios habilitados con acciones registradas</small></article>
    </div>
    <section className="nw-analysis-attention nw-surface">
      <header className="nw-settings-heading"><h3>Qué requiere atención</h3>
        <div className="nw-row nw-wrap" role="group" aria-label="Estado de las etapas">
          {([["pending","Pendientes"],["late","Vencidas"],["done","Realizadas"]] as const).map(([key,label])=>
            <button className="nw-btn" key={key} type="button" aria-pressed={attention===key} onClick={()=>select(key)}>{label}</button>)}
        </div>
      </header>
      {rows.length ? <div className="nw-analysis-table"><table>
        <thead><tr><th>Requerimiento</th><th>{attention==="done" ? "Quién realizó la etapa" : "Quién debe continuar"}</th><th>Etapa</th><th>{attention==="done" ? "Duración" : "Espera"}</th><th>Meta</th><th>Estado</th><th>Acción</th></tr></thead>
        <tbody>{rows.slice(0,8).map(row=>{
          const overdue=row.stage_overdue;
          return <tr key={row.id+row.action}><th scope="row">{row.title}<small>{row.site}</small></th>
            <td>{row.responsible || ("responsible_role" in row && row.responsible_role ? (ROLES[row.responsible_role] ?? row.responsible_role)+" · sin asignación" : "Sin asignación")}</td>
            <td>{row.action}</td><td>{row.stage_hours == null ? "Sin hito registrado" : row.stage_hours+" h"}</td>
            <td>{row.target_hours ? row.target_hours+" h" : "—"}</td>
            <td>{overdue ? "Vencida" : attention==="done" ? "Realizada en plazo" : row.stage_hours == null ? "Pendiente de medir" : "En plazo"}</td>
            <td><button type="button" className="nw-btn" onClick={()=>open(row.id)} aria-label={"Ver "+row.title}>Ver →</button></td>
          </tr>;
        })}</tbody>
      </table></div> : <p>No hay etapas en este estado para los filtros actuales.</p>}
    </section>
  </>;
}

function MetricBars({rows}: {rows:{label:string;value:number|null;caption:string}[]}) {
  const max=Math.max(1,...rows.map(row=>row.value??0));
  return <div className="nw-surface" style={{display:"grid",gap:8}}>
    {!rows.length && <p>Sin registros</p>}
    {rows.map(row=><div key={row.label} style={{display:"grid",gap:4}}>
      <div style={{display:"flex",justifyContent:"space-between",gap:8}}><span>{row.label}</span><strong>{row.value??"Sin medición"}</strong></div>
      <div style={{height:8,background:"#e5ece9",borderRadius:8,overflow:"hidden"}}><div style={{height:"100%",width:(row.value??0)/max*100+"%",background:"#087e73"}}/></div><small>{row.caption}</small>
    </div>)}
  </div>;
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

export function WorksiteZone({site, refresh}: {site: Catalog["sites"][number]; refresh: () => Promise<void>}) {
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
    <label>Comuna o sector público<input value={location} maxLength={120} placeholder="Comuna o sector aproximado"
      onChange={event => setLocation(event.target.value)}/></label>
    <button className="nw-btn" type="submit" disabled={busy || location.trim() === (site.public_location ?? "")}>
      {busy ? "Guardando…" : "Guardar comuna"}
    </button>
    {error && <p className="nw-error" role="alert">{error}</p>}
  </form>;
}


export function NetworkConfigurationHistory() {
  const [rows, setRows] = useState<{ id: string; action: string; actor: string; at: string }[] | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    net<NonNullable<typeof rows>>("/configuration/history").then(value => { if (active) setRows(value); })
      .catch(reason => { if (active) setError(errorText(reason)); });
    return () => { active = false; };
  }, [retry]);
  return <section aria-label="Historial de configuración">
    <h3>Historial de configuración</h3>
    {error ? <p role="alert">{error} <button className="nw-btn" onClick={() => setRetry(value => value + 1)}>Reintentar</button></p>
      : rows === null ? <p role="status">Cargando historial…</p> : rows.length ? <ul className="nw-directory-activity">
        {rows.map(row => <li key={row.id}><strong>{row.action}</strong><span>{row.actor} · {dateTime(row.at)}</span></li>)}
      </ul> : <p>Sin cambios de configuración registrados.</p>}
  </section>;
}
