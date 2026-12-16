import { useEffect, useState, type FormEvent } from "react";
import { net, type Page, type Requirement } from "./networkApi";
import { errorText } from "./NetworkUI";

const fields = [
  ["titulo", "Título público"],
  ["empresa", "Empresa que verá el postulante"],
  ["email", "Correo de postulaciones"],
  ["ubicacion", "Ciudad en Chiletrabajos"],
  ["categoria", "Categoría en Chiletrabajos"],
  ["vacantes", "Cupos"],
] as const;

function OfferDraft({ requirement }: { requirement: Requirement }) {
  const [downloaded, setDownloaded] = useState(false);

  function download(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const fields = Object.fromEntries([...form].map(([key, value]) => [key, String(value).trim()]));
    const draft = {
      schema: "galant.chiletrabajos.offer.v1",
      requirementId: requirement.id,
      offer: { ...fields, pais: "Chile" },
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "aviso-chiletrabajos.json";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setDownloaded(true);
  }

  const defaults: Record<string, string> = {
    titulo: requirement.title,
    ubicacion: requirement.public_location,
    vacantes: String(requirement.workers),
  };

  return (
    <form className="nw-card nw-form" onSubmit={download} onChange={() => setDownloaded(false)}>
      <h3>Preparar aviso para {requirement.site}</h3>
      {fields.map(([key, label]) => (
        <label key={key}>
          {label}
          <input name={key} required defaultValue={defaults[key]}
            type={key === "email" ? "email" : key === "vacantes" ? "number" : "text"}
            min={key === "vacantes" ? 1 : undefined} max={key === "vacantes" ? 9999 : undefined} />
        </label>
      ))}
      <label>Jornada
        <select name="tipo_trabajo" required defaultValue="">
          <option value="">Seleccionar jornada</option>
          <option>Full-time</option><option>Part-time</option><option>Part-time &amp; Full-time</option>
        </select>
      </label>
      <label>Oferta confidencial
        <select name="confidencial" required defaultValue="">
          <option value="">Seleccionar</option><option>Si</option><option>No</option>
        </select>
      </label>
      <label>Descripción pública
        <textarea name="descripcion" required rows={5} defaultValue={requirement.public_summary} />
      </label>
      <label><input type="checkbox" required /> Revisé los datos de esta vacante real.</label>
      <div><button className="nw-btn primary" type="submit">Descargar aviso para ChileBot</button></div>
      {downloaded && <p role="status">Abre el archivo en ChileBot, comprueba la vista previa del portal y confirma el envío.</p>}
    </form>
  );
}

export default function NetworkChiletrabajos() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<Requirement[]>([]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const requirement = rows.find(row => row.id === selected);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ limit: "50", hub: "true", q: search });
    net<Page<Requirement>>("/requirements?" + params.toString()).then(data => {
      if (active) setRows(data.rows.filter(row => row.state === "published" && !row.search_closed && !row.search_outcome));
    }).catch(err => {
      if (active) setError(errorText(err));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [search]);

  return (
    <section aria-labelledby="chiletrabajos-title" className="nw-card">
      <h2 id="chiletrabajos-title">Chiletrabajos</h2>
      <p>Prepara un aviso desde una solicitud abierta de Red de Obras. ChileBot usa tu sesión de empleador para enviarlo.</p>
      <form className="nw-row" onSubmit={event => {
        event.preventDefault();
        const value = query.trim();
        if (value === search) return;
        setSelected("");
        setRows([]);
        setError("");
        setLoading(true);
        setSearch(value);
      }}>
        <input aria-label="Buscar solicitudes" value={query} onChange={event => setQuery(event.target.value)} />
        <button className="nw-btn" type="submit">Buscar</button>
      </form>
      {loading && <p role="status">Cargando solicitudes…</p>}
      {error && <p role="alert" className="nw-error">{error}</p>}
      {!loading && !error && rows.length === 0 && <p>No hay solicitudes abiertas para esta búsqueda.</p>}
      {rows.length > 0 && <div className="nw-form">
        <label htmlFor="chiletrabajos-requirement">Solicitud</label>
        <select id="chiletrabajos-requirement" value={selected} onChange={event => setSelected(event.target.value)}>
          <option value="">Seleccionar solicitud</option>
          {rows.map(row => <option key={row.id} value={row.id}>{row.title} · {row.site}</option>)}
        </select>
      </div>}
      {requirement && <OfferDraft key={requirement.id} requirement={requirement} />}
    </section>
  );
}
