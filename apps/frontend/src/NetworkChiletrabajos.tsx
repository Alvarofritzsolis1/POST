import { useEffect, useState, type FormEvent } from "react";
import { change, net, type Page, type Requirement } from "./networkApi";
import { dateTime, errorText } from "./NetworkUI";
import { categories, cities } from "./chiletrabajosCatalog";

const fields = [
  ["titulo", "Título público"],
  ["empresa", "Empresa que verá el postulante"],
  ["email", "Correo de postulaciones"],
  ["vacantes", "Cupos"],
] as const;

const endpoint = "/chiletrabajos";
type Publication = {
  state: string; reason?: string; attemptedAt?: string; checkedAt?: string; transport?: string;
  httpStatus?: number; url?: string; offerId?: string; portalStatus?: string; message?: string;
};
type Connection = { state: string; image?: string };
const publicationLabels: Record<string, string> = {
  published: "Chiletrabajos muestra el aviso activo.",
  under_review: "Chiletrabajos recibió el aviso y lo está revisando.",
  rejected: "Chiletrabajos rechazó el aviso. Revisa el motivo en la cuenta de empleador.",
  inactive: "El aviso ya no está activo en Chiletrabajos.",
  registered: "El aviso está registrado. Confirma su estado en Chiletrabajos.",
  correction_required: "El portal rechazó los datos (HTTP 422). Revisa los campos antes de confirmar un nuevo envío.",
  outdated: "La versión del bot de Chiletrabajos no coincide con GALANT. Los envíos están bloqueados hasta sincronizarlos.",
  not_connected: "Conecta la cuenta de empleador para publicar.",
  unavailable: "No se pudo preparar el envío. Consulta el estado antes de volver a intentarlo.",
  unconfigured: "Chiletrabajos aún no está habilitado para esta organización.",
};

const pendingLabels: Record<string, string> = {
  login: "Chiletrabajos pidió iniciar sesión. Vuelve a conectar la cuenta de empleador y consulta el estado.",
  listing_unavailable: "No se pudo abrir el listado de la cuenta de empleador. Vuelve a consultar el estado.",
  listing_unreadable: "GALANT no pudo identificar los avisos del listado. Revisa la oferta en Chiletrabajos.",
  verification_unavailable: "El servidor no pudo completar la consulta. Vuelve a consultar el estado.",
  receipt_pending: "Chiletrabajos devolvió un identificador que aún no pudimos confirmar en el listado.",
  no_post: "El navegador no detectó la solicitud de publicación. Comprueba el listado antes de tomar otra medida.",
  uncertain_post: "No se pudo identificar una única solicitud de publicación.",
  response_missing: "Se detectó el envío, pero la conexión se cortó o el portal no respondió a tiempo.",
  receipt_missing: "Falta el identificador del comprobante. No podemos vincular el aviso solo por el título.",
  unlinked_match: "Hay un aviso del mismo título sin un comprobante que lo vincule a esta solicitud.",
  existing_id: "El identificador ya figuraba en la cuenta antes del envío. Revisa el listado.",
  legacy_unverified: "El registro anterior no conserva el comprobante. Revisa el aviso en la cuenta de empleador.",
  portal_validation: "El formulario de Chiletrabajos indica que faltan datos o hay campos inválidos.",
  portal_error: "El formulario de Chiletrabajos mostró un error al enviar.",
  invalid_response: "Chiletrabajos devolvió un error de validación. Falta descartar que exista un aviso.",
  http_error: "El portal devolvió un error al procesar la solicitud.",
  rate_limited: "El portal limitó las solicitudes. Espera antes de consultar de nuevo.",
  forbidden: "Chiletrabajos denegó el acceso. Revisa los permisos de la cuenta.",
  challenge: "Completa la verificación solicitada por Chiletrabajos en la cuenta de empleador.",
  plans: "Revisa si quedan publicaciones gratuitas en la cuenta de empleador.",
  profile: "Revisa la información de empresa pendiente en Chiletrabajos.",
  no_match: "No encontramos una oferta nueva con el mismo título. Puede tardar en aparecer.",
  incomplete: "Hay una coincidencia, pero no se pudo verificar su estado en Chiletrabajos.",
  ambiguous: "Hay varias ofertas nuevas con el mismo título. Revisa cuál corresponde a esta solicitud.",
  missing_baseline: "Falta el listado previo al intento. Revisa la oferta en Chiletrabajos.",
};

function EmployerConnection({ admin, connection, refresh }: { admin: boolean; connection: string; refresh: () => Promise<void> }) {
  const [frame, setFrame] = useState<Connection | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function browser(path: string, input?: object) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await change<Connection>(endpoint + path, input ?? {});
      setFrame(next);
      if (next.state === "connected") await refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return <section className="nw-card" aria-label="Conexión de empleador">
    <h3>Conexión de empleador</h3>
    <p role="status">{connection === "connected" ? "Conectado a Chiletrabajos." : connection === "unconfigured"
      ? "El navegador de Chiletrabajos todavía no está habilitado en el servidor."
      : connection === "outdated" ? publicationLabels.outdated
      : connection === "loading" ? "Comprobando conexión…" : "Sesión de empleador pendiente."}</p>
    {admin && connection === "not_connected" && <button type="button" className="nw-btn" disabled={busy} onClick={() => void browser("/login/open")}>Conectar cuenta</button>}
    {error && <p role="alert" className="nw-error">{error}</p>}
    {frame?.state === "login" && frame.image && connection !== "connected" && <div>
      <p>Selecciona el campo en la pantalla de Chiletrabajos. Luego ingresa su texto aquí. Completa la verificación en esa pantalla si el portal la solicita.</p>
      <button type="button" disabled={busy} aria-label="Pantalla de inicio de sesión de Chiletrabajos"
        onClick={event => {
          const box = event.currentTarget.getBoundingClientRect();
          if (event.detail === 0) return;
          const x = Math.floor((event.clientX - box.left) * 1200 / box.width);
          const y = Math.floor((event.clientY - box.top) * 900 / box.height);
          void browser("/login-input", { kind: "click", x, y });
        }} style={{ display: "block", maxWidth: "100%", border: 0, padding: 0 }}>
        <img alt="Pantalla de ingreso de Chiletrabajos" src={"data:image/jpeg;base64," + frame.image}
          width={1200} height={900} style={{ display: "block", maxWidth: "100%", height: "auto" }} />
      </button>
      <form className="nw-row" onSubmit={event => {
        event.preventDefault();
        const value = text;
        if (!value) return;
        setText("");
        void browser("/login-input", { kind: "text", text: value });
      }}>
        <label>Texto para el campo seleccionado <input type="password" autoComplete="off" maxLength={256}
          value={text} onChange={event => setText(event.target.value)} /></label>
        <button className="nw-btn" type="submit" disabled={busy || !text}>Escribir</button>
      </form>
      <div className="nw-row">
        <button className="nw-btn" type="button" disabled={busy} onClick={() => void browser("/login-input", { kind: "key", key: "Tab" })}>Siguiente campo</button>
        <button className="nw-btn" type="button" disabled={busy} onClick={() => void browser("/login-input", { kind: "key", key: "Enter" })}>Aceptar</button>
        <button className="nw-btn" type="button" disabled={busy} onClick={() => void browser("/login/frame")}>Actualizar pantalla</button>
      </div>
    </div>}
  </section>;
}

function OfferDraft({ requirement, connection, onDisconnect }: {
  requirement: Requirement; connection: string; onDisconnect: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Publication | null>(null);
  const [error, setError] = useState("");
  const path = endpoint + "/requirements/" + encodeURIComponent(requirement.id);
  const [checking, setChecking] = useState(false);
  const pending = result?.state === "verification_pending";
  const correcting = result?.state === "correction_required";
  const locked = !!result && !["new", "correction_required", "validation_error", "not_connected"].includes(result.state);
  const tracked = locked && result?.state !== "outdated" && result?.state !== "unavailable";
  const connected = connection === "connected";
  const canQuery = !["unconfigured", "loading", "outdated"].includes(connection);

  useEffect(() => {
    let active = true;
    if (!canQuery) return;
    setChecking(true);
    net<Publication>(path).then(value => {
      if (active) setResult(value);
    }).catch(err => {
      if (active) setError(errorText(err));
    }).finally(() => {
      if (active) setChecking(false);
    });
    return () => { active = false; };
  }, [canQuery, path]);

  async function refresh() {
    setChecking(true);
    setError("");
    try {
      // The receipt tab can lack the navigation links used to detect a session.
      // Always check the employer listing for a pending attempt.
      const next = tracked ? await change<Publication>(path + "/verify", {}) : await net<Publication>(path);
      setResult(next);
      if (tracked && next.reason === "login") onDisconnect();
    }
    catch (err) { setError(errorText(err)); }
    finally { setChecking(false); }
  }

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!connected || busy || checking || !result || locked) return;
    const data = new FormData(event.currentTarget);
    const fields = Object.fromEntries([...data].map(([name, value]) => [name, String(value).trim()]));
    const prompt = correcting
      ? "¿Confirmas enviar los datos corregidos con el plan gratuito tras el rechazo del intento anterior?"
      : "¿Confirmas publicar esta vacante real en Chiletrabajos con el plan gratuito?";
    if (!window.confirm(prompt)) return;
    setBusy(true);
    setError("");
    try {
      const next = await change<Publication>(path + "/publish", {
        ...fields, ...(correcting ? { retryOf: result.attemptedAt } : {}), vacantes: Number(fields.vacantes), version: requirement.version, confirmed: true,
      });
      if (correcting && next.state === "validation_error") setError(next.message ?? "Revisa los datos corregidos.");
      else setResult(next);
      if (next.state === "not_connected" || next.reason === "login") onDisconnect();
    } catch (err) {
      await refresh();
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const defaults: Record<string, string> = {
    titulo: requirement.title,
    vacantes: String(requirement.workers),
  };

  return (
    <form className="nw-card nw-form" onSubmit={publish}>
      <h3>Preparar aviso para {requirement.site}</h3>
      <fieldset disabled={busy || locked}>
      {fields.map(([key, label]) => (
        <label key={key}>
          {label}
          <input name={key} required defaultValue={defaults[key]}
            type={key === "email" ? "email" : key === "vacantes" ? "number" : "text"}
            min={key === "vacantes" ? 1 : undefined} max={key === "vacantes" ? 9999 : undefined} />
        </label>
      ))}
      <label>Ciudad en Chiletrabajos
        <select aria-label="Ciudad en Chiletrabajos" name="ubicacion" required defaultValue={cities.find(city => city.toLowerCase() === requirement.public_location?.trim().toLowerCase()) ?? ""}>
          <option value="">Seleccionar ciudad</option>
          {cities.map(city => <option key={city}>{city}</option>)}
        </select>
      </label>
      <label>Categoría en Chiletrabajos
        <select aria-label="Categoría en Chiletrabajos" name="categoria" required defaultValue="">
          <option value="">Seleccionar categoría</option>
          {categories.map(category => <option key={category}>{category}</option>)}
        </select>
      </label>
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
      <div className="nw-row"><input id="chiletrabajos-reviewed" type="checkbox" required /><label htmlFor="chiletrabajos-reviewed">Revisé los datos de esta vacante real.</label></div>
      </fieldset>
      <div className="nw-row">
        {!locked && <button className="nw-btn primary" type="submit" disabled={!connected || busy || checking || !result}>
          {busy ? "Comprobando el envío…" : correcting ? "Confirmar envío corregido" : "Publicar en Chiletrabajos"}
        </button>}
        {canQuery && <button className="nw-btn" type="button" disabled={busy || checking} onClick={() => void refresh()}>
          {checking ? "Consultando…" : "Consultar estado"}
        </button>}
      </div>
      {error && <p role="alert" className="nw-error">{error}</p>}
      {pending && <div role="status">
        <p>Publicación sin confirmar{result.attemptedAt ? " · " + dateTime(result.attemptedAt) : ""}</p>
        <p>{pendingLabels[result.reason ?? ""] ?? "Consulta el estado para comprobar si Chiletrabajos registró el aviso."}</p>
        <p>Consultar el estado no vuelve a enviar el aviso. Evita publicarlo de nuevo.</p>
      </div>}
      {result && !pending && result.state !== "new" && <p role="status" className={result.state === "validation_error" ? "nw-error" : undefined}>{publicationLabels[result.state] ?? result.message ?? "Consulta la conexión de empleador."}</p>}
      {tracked && result && <div>
        {result.httpStatus && <p>Respuesta del envío · HTTP {result.httpStatus}</p>}
        {result.checkedAt && <p>Última consulta · {dateTime(result.checkedAt)}</p>}
        <div className="nw-row">
          {result.state === "published" && result.url
            ? <a href={result.url} target="_blank" rel="noreferrer">Ver aviso {result.offerId}</a>
            : result.offerId && <span>Aviso {result.offerId}</span>}
          {result.portalStatus && <span>Estado en Ofertas creadas: {result.portalStatus}</span>}
          <a href="https://www.chiletrabajos.cl/empleadores/ofertas" target="_blank" rel="noreferrer">Revisar Ofertas creadas en Chiletrabajos</a>
        </div>
      </div>}
    </form>
  );
}

export default function NetworkChiletrabajos({ admin }: { admin: boolean }) {
  const [connection, setConnection] = useState("loading");
  async function refreshConnection() {
    try { setConnection((await net<Connection>(endpoint + "/connection")).state); }
    catch { setConnection("not_connected"); }
  }
  useEffect(() => { void refreshConnection(); }, []);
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
      <p>Publica ofertas desde una solicitud abierta de Red de Obras y consulta su estado dentro de GALANT.</p>
      <EmployerConnection admin={admin} connection={connection} refresh={refreshConnection} />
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
      {requirement && <OfferDraft key={requirement.id} requirement={requirement} connection={connection} onDisconnect={() => setConnection("not_connected")} />}
    </section>
  );
}
