import { useEffect, useState } from "react";
import { change, net, type Catalog } from "./networkApi";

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
    post_url: string | null; facebook_state: string; bne_state?: string | null;
    last_interaction?: string; can_bne?: boolean; facebook_selected?: boolean;
  }[];
  counts: Partial<Record<State, number>>;
  total: number;
};

export default function NetworkPublicationQueue({ sites, open, review, openBne }: {
  sites: Catalog["sites"]; open: (id: string) => void; review: (id: string) => void; openBne?: (id: string) => void;
}) {
  const [chosen, setChosen] = useState<Queue["rows"][number] | null>(null);
  const [fb, setFb] = useState(true);
  const [bne, setBne] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [now, setNow] = useState(Date.now());
  useEffect(() => {const timer=window.setInterval(()=>setNow(Date.now()),60000);return()=>window.clearInterval(timer);},[]);
  const [q, setQuery] = useState("");
  const [site, setSite] = useState("");
  const [zone, setZone] = useState("");
  const [state, setState] = useState<State | "all">("all");
  const [page, setPage] = useState(0);
  const [revision, refresh] = useState(0);
  const [data, setData] = useState<Queue>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const zones = [...new Set(sites.flatMap(work => work.network_zone ? [work.network_zone] : []))].sort();

  useEffect(() => {
    const update = () => refresh(value => value + 1);
    window.addEventListener("galant-network-changed", update);
    const timer = window.setInterval(update,30000);
    return () => { window.removeEventListener("galant-network-changed", update); window.clearInterval(timer); };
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

  async function chooseChannels() {
    if (!chosen || busy || (!fb && !bne)) return;
    setBusy(true);setActionError("");
    try {
      if (bne) await change("/bne/requirements/" + encodeURIComponent(chosen.id) + "/draft");
      const id=chosen.id;setChosen(null);refresh(n=>n+1);
      if(fb) review(id); else openBne?.(id);
    } catch (err) {setActionError(err instanceof Error ? err.message : "No se pudo guardar el canal");}
    finally {setBusy(false);}
  }
  function age(row: Queue["rows"][number]) {
    const hours=Math.max(0,(now-Date.parse(row.last_interaction || row.created_at))/3600000);
    const pending = row.state==="review" || row.facebook_state==="uncertain" || row.facebook_state==="failed" || ["draft","rejected","uncertain","review_text","sending","close_uncertain","close_rejected","closing"].includes(row.bne_state || "");
    if(!pending) return <small>Sin gestión interna pendiente</small>;
    if(!Number.isFinite(hours)) return <small>Fecha no disponible</small>;
    const cls=hours>=48?"late":hours>=24?"warn":"fresh";
    return <div className={"bne-sla "+cls}><strong>{Math.floor(hours)} h sin gestión</strong><small>{hours>=48?"Plazo vencido":Math.ceil(48-hours)+" h restantes"}</small><progress max={48} value={Math.min(48,hours)} /></div>;
  }
  return <section className="nwh nwh-management" aria-label="Central de publicaciones">
    <header className="nwh-head"><div><h2>Central de publicaciones</h2><p>Difusión multicanal · plazo de gestión interna: 48 horas corridas.</p></div></header>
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
        <option value="">Todas las obras</option>{sites.filter(work => !zone || work.network_zone === zone)
          .map(work => <option key={work.id} value={work.id}>{work.name}</option>)}
      </select>
      <button type="button" className="nw-btn" onClick={() => {
        setQuery(""); setSite(""); setZone(""); setState("all"); setPage(0);
      }}>Limpiar</button>
    </div>
    {chosen && <div className="bne-channel-panel" role="group" aria-label="Elegir canales">
      <h3>{chosen.title} · canales de difusión</h3>
      <label><input type="checkbox" checked={fb} disabled={!chosen.can_manage||busy} onChange={e=>setFb(e.target.checked)}/> Facebook · flujo habitual</label>
      <label><input type="checkbox" checked={bne} disabled={!chosen.can_bne||busy} onChange={e=>setBne(e.target.checked)}/> BNE · solo ofertas de empleo reales · TEST</label>
      <p>Ambos: se guarda un borrador BNE y se abre la revisión de Facebook. Confirma cada publicación por separado.</p>
      {actionError && <p role="alert">{actionError}</p>}
      <div className="nw-row"><button type="button" className="nw-btn nw-primary" disabled={busy||(!fb&&!bne)} onClick={()=>void chooseChannels()}>Continuar</button><button type="button" className="nw-btn" disabled={busy} onClick={()=>setChosen(null)}>Cancelar</button></div>
    </div>}
    {error && <p role="alert">{error} <button type="button" className="nw-btn" onClick={() => refresh(value => value + 1)}>Reintentar</button></p>}
    {!error && <div className="nwh-management-table">
      <table aria-label="Avisos de las obras" aria-busy={loading}>
        <thead><tr>{["Oficio / solicitud", "Obra solicitante", "Ingreso / inicio", "Canales / estado", "Plazo", "Acciones"]
          .map(name => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>{data?.rows.map(row => <tr key={row.id}>
          <td><strong>{row.specialty}</strong><small>{row.title}</small>
            {row.priority === "urgent" && <small className="nwh-urgent">Urgente</small>}</td>
          <td><strong>{row.site}</strong><small>{row.zone}</small></td>
          <td>{new Intl.DateTimeFormat("es-CL", { dateStyle: "short", timeZone: "America/Santiago" }).format(new Date(row.created_at))}
            <small>{row.start_date ? "Inicio " + row.start_date.split("-").reverse().join("-") : "Inicio por confirmar"}</small></td>
          <td><span className="nwh-management-state">{row.facebook_state === "failed" ? "Error de publicación" :
            row.state === "published" ? "Publicación registrada" : label[row.state]}</span><div className="bne-channels">{row.facebook_selected && <span>Facebook</span>}{row.bne_state && <span>BNE · TEST · {row.bne_state === "pending_validation" ? "En validación" : row.bne_state === "draft" ? "Borrador" : row.bne_state}</span>}</div></td><td>{age(row)}</td>
          <td><div className="nw-row nw-wrap">
            <button type="button" className="nw-btn" onClick={() => open(row.id)}>Ver solicitud</button>
            {(row.can_manage || (openBne && row.can_bne)) && <button type="button" className="nw-btn nw-primary" onClick={() => {if(!openBne){review(row.id);return;}setChosen(row);setFb(row.can_manage&&!row.facebook_selected);setBne(!row.can_manage||!!row.bne_state);setActionError("");}}>Gestionar aviso</button>}
            {openBne && row.bne_state && <button className="nw-btn" type="button" onClick={()=>openBne?.(row.id)}>Abrir BNE</button>}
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
