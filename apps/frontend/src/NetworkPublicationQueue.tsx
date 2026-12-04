import { useEffect, useState } from "react";
import { net, type Catalog } from "./networkApi";

const STATES = [
  ["review", "Por gestionar"], ["preparing", "En preparación"],
  ["published", "Publicados"], ["returned", "Devueltos"],
] as const;
const label = Object.fromEntries(STATES);
const PAGE_SIZE = 12;
type State = (typeof STATES)[number][0];
type Queue = {
  rows: {
    id: string; title: string; specialty: string; site: string; zone: string; priority: string;
    created_at: string; start_date: string | null; state: State; can_manage: boolean;
    post_url: string | null; facebook_state: string;
  }[];
  counts: Partial<Record<State, number>>;
  total: number;
};

export default function NetworkPublicationQueue({ sites, open, review }: {
  sites: Catalog["sites"]; open: (id: string) => void; review: (id: string) => void;
}) {
  const [q, setQuery] = useState("");
  const [site, setSite] = useState("");
  const [zone, setZone] = useState("");
  const [state, setState] = useState<State | "all">("all");
  const [page, setPage] = useState(0);
  const [revision, refresh] = useState(0);
  const [data, setData] = useState<Queue>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const zones = [...new Set(sites.flatMap(work => work.public_location ? [work.public_location] : []))].sort();

  useEffect(() => {
    const update = () => refresh(value => value + 1);
    window.addEventListener("galant-network-changed", update);
    return () => window.removeEventListener("galant-network-changed", update);
  }, []);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError("");
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ q, site_id: site, zone, state, limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) });
      net<Queue>("/publication-queue?" + params).then(result => {
        if (!current) return;
        if (page > 0 && !result.rows.length) {
          setPage(Math.max(0, Math.ceil(result.total / PAGE_SIZE) - 1));
          return;
        }
        setData(result);
      }).catch(() => {
        if (current) setError("No se pudo cargar la central de publicaciones.");
      }).finally(() => {
        if (current) setLoading(false);
      });
    }, 180);
    return () => { current = false; window.clearTimeout(timer); };
  }, [q, site, zone, state, page, revision]);

  return <section className="nwh nwh-management" aria-label="Central de publicaciones">
    <header className="nwh-head"><div><h2>Central de publicaciones</h2><p>Gestiona los avisos de tus obras.</p></div></header>
    <div className="nwh-management-metrics">
      {STATES.map(([id, name]) => <button key={id} type="button" aria-pressed={state === id}
        onClick={() => { setState(state === id ? "all" : id); setPage(0); }}>
        {name}<strong>{data ? data.counts[id] ?? 0 : "—"}</strong>
      </button>)}
    </div>
    <div className="nwh-tools">
      <label className="nwh-search"><input aria-label="Buscar avisos" value={q} placeholder="Buscar oficio, obra o comuna…"
        onChange={event => { setQuery(event.target.value); setPage(0); }}/></label>
      <select aria-label="Zona del aviso" value={zone} onChange={event => { setZone(event.target.value); setSite(""); setPage(0); }}>
        <option value="">Todas las zonas</option>{zones.map(value => <option key={value}>{value}</option>)}
      </select>
      <select aria-label="Obra del aviso" value={site} onChange={event => { setSite(event.target.value); setPage(0); }}>
        <option value="">Todas las obras</option>{sites.filter(work => !zone || work.public_location === zone)
          .map(work => <option key={work.id} value={work.id}>{work.name}</option>)}
      </select>
      <button type="button" className="nw-btn" onClick={() => {
        setQuery(""); setSite(""); setZone(""); setState("all"); setPage(0);
      }}>Limpiar</button>
    </div>
    {error && <p role="alert">{error} <button type="button" className="nw-btn" onClick={() => refresh(value => value + 1)}>Reintentar</button></p>}
    {!error && <div className="nwh-management-table">
      <table aria-label="Avisos de las obras" aria-busy={loading}>
        <thead><tr>{["Oficio / solicitud", "Obra solicitante", "Ingreso / inicio", "Estado", "Acciones"]
          .map(name => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>{data?.rows.map(row => <tr key={row.id}>
          <td><strong>{row.specialty}</strong><small>{row.title}</small>
            {row.priority === "urgent" && <small className="nwh-urgent">Urgente</small>}</td>
          <td><strong>{row.site}</strong><small>{row.zone}</small></td>
          <td>{new Intl.DateTimeFormat("es-CL", { dateStyle: "short", timeZone: "America/Santiago" }).format(new Date(row.created_at))}
            <small>{row.start_date ? "Inicio " + row.start_date.split("-").reverse().join("-") : "Inicio por confirmar"}</small></td>
          <td><span className="nwh-management-state">{row.facebook_state === "failed" ? "Error de publicación" :
            row.state === "published" ? "Publicación registrada" : label[row.state]}</span></td>
          <td><div className="nw-row nw-wrap">
            <button type="button" className="nw-btn" onClick={() => open(row.id)}>Ver solicitud</button>
            {row.can_manage && <button type="button" className="nw-btn nw-primary" onClick={() => review(row.id)}>Gestionar aviso</button>}
            {row.post_url && <a className="nw-btn" href={row.post_url} target="_blank" rel="noreferrer">Ver publicación</a>}
          </div></td>
        </tr>)}</tbody>
      </table>
    </div>}
    {!error && !data?.rows.length && <p className="nwh-empty" role="status">{loading ? "Cargando avisos…" : "No hay avisos para estos filtros."}</p>}
    {!!data && (page > 0 || data.total > PAGE_SIZE) && <div className="nw-row">
      <button className="nw-btn" type="button" disabled={loading || !page} onClick={() => setPage(page - 1)}>Anterior</button>
      <span>Página {page + 1}</span>
      <button className="nw-btn" type="button" disabled={loading || (page + 1) * PAGE_SIZE >= data.total}
        onClick={() => setPage(page + 1)}>Siguiente</button>
    </div>}
  </section>;
}
