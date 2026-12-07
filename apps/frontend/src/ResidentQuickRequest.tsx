import { useEffect, useRef, useState, type FormEvent, type CSSProperties } from "react";
import { ArrowRight, BriefcaseBusiness, Check, Volume2, VolumeX } from "lucide-react";
import { change, net, type Account, type Catalog, type Requirement } from "./networkApi";
import { errorText, todayISO } from "./NetworkUI";
import { NetworkSpecialtyPicker } from "./NetworkSpecialtyPicker";
import { recruitmentOptions } from "./networkRecruitmentCatalog";
import "./network-quick-premium.css";
import "./resident-quick-request.css";

function soundEnabled() {
  try { return localStorage.getItem("galant-receipt-sound") !== "off"; } catch { return true; }
}
function audioContext() {
  try { const ctx = new AudioContext(); void ctx.resume().catch(() => {}); return ctx; } catch { return null; }
}
function stopAudio(ctx: AudioContext | null) { if (ctx && ctx.state !== "closed") void ctx.close().catch(() => {}); }
function chime(ctx: AudioContext | null) {
  if (!ctx || ctx.state !== "running") return;
  try {
    const now = ctx.currentTime, gain = ctx.createGain();
    gain.gain.setValueAtTime(0.001, now); gain.gain.exponentialRampToValueAtTime(0.065, now + 0.04);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.55); gain.connect(ctx.destination);
    [523.25, 659.25, 783.99].forEach((hz, i) => {
      const osc = ctx.createOscillator(); osc.frequency.value = hz; osc.connect(gain);
      osc.start(now + i * 0.07); osc.stop(now + 0.57);
    });
  } catch { /* sound must never block a saved request */ }
}

export function ResidentQuickRequest({ catalog, email, activeSite, done, cancel, onBusy }: {
  catalog: Catalog; email: string; activeSite: string; done: (req: Requirement, audio: AudioContext | null) => void;
  cancel: () => void; onBusy: (busy: boolean) => void;
}) {
  const sites = catalog.sites.filter(s => s.editable && s.network_active !== false);
  const [siteId, setSiteId] = useState(sites.find(s => s.id === activeSite)?.id || sites[0]?.id || "");
  const site = sites.find(s => s.id === siteId);
  const [name, setName] = useState(email);
  const [specialty, setSpecialty] = useState("");
  const [note, setNote] = useState("");
  const [priority, setPriority] = useState("normal");
  const [start, setStart] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const key = useRef(crypto.randomUUID());
  const tradeOk = specialty.trim().length >= 2;
  const noteOk = note.trim().length >= 8;
  const count = Number(tradeOk) + Number(noteOk) + 1;
  const ready = !!site && tradeOk && noteOk;
  useEffect(() => {
    let live = true;
    void net<Account>("/profile").then(p => { if (live && p.name) setName(p.name); }).catch(() => {});
    return () => { live = false; };
  }, []);
  useEffect(() => { if (!site && sites.length) setSiteId(sites[0].id); }, [site?.id, sites[0]?.id]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    setError("");
    if (!site || !ready) { setError("Completa la obra, el oficio y los comentarios (mínimo 8 caracteres)."); return; }
    pending.current = true; setBusy(true); onBusy(true);
    const audio = soundEnabled() ? audioContext() : null;
    const effective = start || todayISO();
    let succeeded = false;
    try {
      const req = await change<Requirement>("/requirements", {
        site_id: site.id, specialty: specialty.trim(), title: ("Contratistas de " + specialty.trim()).slice(0, 180),
        description: note.trim(), public_summary: "", public_location: site.public_location || "",
        priority, workers: 1, start_date: effective, end_date: effective, deadline: effective,
        start_date_pending: !start, state: "published", review_requested: true, publish_to_facebook: false,
        client_key: key.current, items: [{ name: specialty.trim(), description: note.trim(), quantity: 1,
          unit: "gl", start_date: effective, end_date: effective,
          notes: "Partida preliminar: precisar programación y cantidad antes de adjudicar." }],
      });
      if (!req.id || req.state !== "published" || req.publish_to_facebook) throw new Error("No se pudo confirmar el envío. Reintenta.");
      succeeded = true;
      chime(audio);
      done(req, audio);
    } catch (cause) { setError(errorText(cause)); }
    finally {
      if (!succeeded) stopAudio(audio);
      pending.current = false; setBusy(false); onBusy(false);
    }
  }
  return <form className="rqr-layout" onSubmit={e => void submit(e)}>
    <header className="rqr-heading"><div><h2>Necesito contratista</h2><p>Completa la solicitud. Gestión se encarga de publicarla.</p></div>
      <div className="rqr-progress"><b aria-live="polite">{count} de 3 completos</b><div><i style={{width: (count / 3 * 100) + "%"}}/></div></div></header>
    <div className="rqr-grid">
      <section className="rqr-panel"><div className="rqr-section-title"><h3>Datos del trabajo</h3><small>* Obligatorio</small></div>
        <fieldset disabled={busy} className="rqr-input-grid">
          <div className={"rqr-field " + (tradeOk ? "rqr-valid" : "rqr-pending")}><NetworkSpecialtyPicker value={specialty} onChange={setSpecialty} suggestions={recruitmentOptions(catalog.specialties)} invalid={!tradeOk}/></div>
          <label className="rqr-field">Inicio estimado <small>(opcional)</small><input aria-label="Inicio estimado" type="date" value={start} onChange={e => setStart(e.target.value)}/></label>
          <label className="rqr-field rqr-valid">Prioridad * <span>✓ Listo</span><select aria-label="Prioridad" value={priority} onChange={e => setPriority(e.target.value)}><option value="normal">Normal</option><option value="urgent">Urgente</option></select></label>
          <label className={"rqr-field rqr-comments " + (noteOk ? "rqr-valid" : "rqr-pending")}>Comentarios del trabajo * <span>{noteOk ? "✓ Listo" : "Pendiente"}</span><textarea aria-label="Comentarios del trabajo" value={note} maxLength={10000} rows={4} onChange={e => setNote(e.target.value)} placeholder="Ej. Pintura interior de 10 viviendas. Se requiere cuadrilla con herramientas propias."/></label>
        </fieldset>
        {error && <div role="alert" className="rqr-error">{error}</div>}
      </section>
      <aside className="rqr-panel rqr-aside"><div className="rqr-section-title"><h3>Obra solicitante</h3><span className="rqr-miniicon"><BriefcaseBusiness size={19}/></span></div>
        {sites.length > 1 ? <label className="rqr-field">Obra de origen *<select aria-label="Obra" disabled={busy} value={siteId} onChange={e => setSiteId(e.target.value)}>{sites.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label> : <h2>{site?.name || "Sin obra habilitada"}</h2>}
        <p>{site?.network_zone || site?.public_location || ""}</p>
        <div className="rqr-aside-line"><small>Solicitado por</small><b>{name}</b></div>
        <div className="rqr-aside-line"><small>Reciben el requerimiento</small>
          {site?.management_recipients?.map(p => <div className="rqr-recipient" key={p.id}>{p.role === "admin" ? "Administrador" : "Supervisor"} · {p.name}</div>)}
          {!site?.management_recipients?.length && <div>Sin gestores disponibles en el catálogo.</div>}
          {site?.management_recipients?.length ? null : <small>Consulta con administración si no tienes gestor asignado.</small>}
        </div>
        {site && <div className="rqr-auto"><Check size={15}/> Ubicación asignada automáticamente</div>}
      </aside>
    </div>
    <footer className="rqr-footer"><p>{ready ? "Solicitud lista para enviar." : "Completa los campos obligatorios."}</p><div>
      <button type="button" disabled={busy} onClick={() => { if ((!specialty && !note && !start && priority === "normal") || window.confirm("Hay cambios sin guardar. ¿Quieres salir y descartarlos?")) cancel(); }}>Cancelar</button>
      <button type="submit" className="rqr-primary" disabled={busy || !ready}>{busy ? "Enviando…" : "Enviar a gestión"} <ArrowRight size={17}/></button>
    </div></footer>
  </form>;
}

export function ResidentRequestReceipt({ req, audio, close }: { req: Requirement; audio: AudioContext | null; close: () => void }) {
  const [sound, setSound] = useState(soundEnabled);
  const [seconds, setSeconds] = useState(5);
  const action = useRef<HTMLButtonElement>(null);
  const closeRef = useRef(close); closeRef.current = close;
  const audioRef = useRef(audio);
  const audioCleanup = useRef<number | null>(null);
  useEffect(() => {
    if (audioCleanup.current !== null) window.clearTimeout(audioCleanup.current);
    action.current?.focus();
    const started = Date.now();
    const timer = window.setInterval(() => {
      const remaining = Math.max(0, 5 - Math.floor((Date.now() - started) / 1000));
      setSeconds(remaining);
      if (!remaining) { window.clearInterval(timer); closeRef.current(); }
    }, 100);
    return () => { window.clearInterval(timer); audioCleanup.current = window.setTimeout(() => stopAudio(audioRef.current), 0); };
  }, []);
  function toggleSound() {
    const next = !sound; setSound(next);
    try { localStorage.setItem("galant-receipt-sound", next ? "on" : "off"); } catch { /* optional preference */ }
    stopAudio(audioRef.current); audioRef.current = next ? audioContext() : null;
    if (next && audioRef.current) void audioRef.current.resume().then(() => chime(audioRef.current)).catch(() => {});
  }
  return <section className="rqr-receipt" aria-label="Confirmación de solicitud">
    <div className="rqr-effects" aria-hidden="true"><div className="rqr-origin">
      {[0,1,2].map(i => <i className="rqr-ring" key={i} style={{animationDelay: i * .16 + "s"}}/>)}
      {Array.from({length:84}, (_, i) => {
        const a = i * 2.39996323, r = 150 + (i * 73 % 360), w = 4 + i % 6;
        return <i className="rqr-particle" key={i} style={{"--x": Math.round(Math.cos(a)*r*1.25)+"px", "--y": Math.round(Math.sin(a)*r*.75+30)+"px", "--rot": (180+i*19%540)+"deg", width:w, height:i%3===0?w*2:w, borderRadius:i%3===0?"2px":"50%", background:["#caffd5","#f8ffed","#64e8b0","#a9e7d5","#f5d68c","#fff"][i%6], animationDuration:(1.35+(i%6)*.12)+"s", animationDelay:(.13+(i%9)*.025)+"s"} as CSSProperties}/>;
      })}
    </div></div>
    <div className="rqr-receipt-card"><div className="rqr-logo-wrap">
      <svg viewBox="0 0 48 48" role="img" aria-label="Símbolo GALANT"><defs><linearGradient id="rqr-brand-gradient" x1="0" y1="0" x2=".85" y2="1"><stop stopColor="#294a60"/><stop offset=".52" stopColor="#183246"/><stop offset="1" stopColor="#0c1d2c"/></linearGradient></defs><rect x=".5" y=".5" width="47" height="47" rx="12" fill="url(#rqr-brand-gradient)" stroke="#496477"/><rect x="2.5" y="2.5" width="43" height="43" rx="10" fill="none" stroke="white" strokeOpacity=".08"/><path d="M13 19v-3a3 3 0 0 1 3-3h3 M29 13h3a3 3 0 0 1 3 3v3 M35 29v3a3 3 0 0 1-3 3h-3 M19 35h-3a3 3 0 0 1-3-3v-3 M19 24h10" fill="none" stroke="#f4d7a1" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
      <span><Check size={20}/></span></div>
      <b className="rqr-brandword">GALANT</b><h2 role="status">¡Requerimiento recibido!</h2><p>Tu solicitud ya está en gestión.</p>
      <div className="rqr-receipt-data"><div><b>{req.specialty}</b> · {req.site}</div><small>Folio {req.id}</small></div>
      <button ref={action} type="button" onClick={close}>Ir a seguimiento <ArrowRight size={18}/></button>
      <div className="rqr-rail" aria-hidden="true"><i/></div>
      <div className="rqr-receipt-under"><span>Redirección automática en {seconds} s</span><button type="button" aria-pressed={sound} onClick={toggleSound}>{sound ? <Volume2 size={15}/> : <VolumeX size={15}/>} {sound ? "Sonido activado" : "Sonido desactivado"}</button></div>
      <small>Solicitud guardada · pendiente de publicación.</small>
    </div>
  </section>;
}
