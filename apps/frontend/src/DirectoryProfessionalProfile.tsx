import { useEffect, useState } from "react";
import { change, net } from "./networkApi";
import { dateTime, errorText } from "./NetworkUI";

const SECTIONS = ["Ficha", "Evaluación", "Actividad"] as const;
const EVIDENCE = [
  ["skill", "Dominio del oficio"], ["experience", "Experiencia comprobada"],
  ["quality", "Calidad y referencias"], ["coordination", "Coordinación"],
] as const;
const STAGES: Record<string, string> = {
  incomplete: "Completar ficha", ready: "Por aprobar", enabled: "Entregado a obra", selected: "Seleccionado",
  confirmed: "Confirmado", hold: "En espera", archived: "Archivado",
};
const TEXT_FIELDS = [
  ["name", "Nombre"], ["company", "Nombre comercial"], ["specialty", "Oficio principal"],
  ["work_area", "Comuna o zona"], ["availability", "Disponibilidad o fecha de inicio"],
  ["experience", "Experiencia"], ["phone", "Teléfono compartido"], ["email", "Correo compartido"],
] as const;
const DETAILS_FIELDS = [["tools", "Herramientas"], ["work_summary", "Resumen laboral"], ["notes", "Observaciones internas"]] as const;
type TextField = typeof TEXT_FIELDS[number][0];
type DetailField = typeof DETAILS_FIELDS[number][0];
type ProfessionalProfile = Record<TextField, string> & {
  revision: string; workers: number | null; entity_type: string; team_available: boolean | null;
  details: Partial<Record<DetailField, string>>; can_edit: boolean;
  opt_out: Partial<Record<TextField, boolean>>;
  edits: {id: string; author: string; at: string; reason: string}[];
  records: {
    id: string; title: string; site: string; stage: string; updated_at: string;
    evaluated: boolean; evaluation: {evidence: Partial<Record<typeof EVIDENCE[number][0], string>>} | null;
  }[];
};

export default function DirectoryProfessionalProfile({leadId, trades, summary, onSaved}: {
  leadId: string; trades: string[]; summary: string; onSaved: (name: string) => void;
}) {
  const [section, setSection] = useState<typeof SECTIONS[number]>("Ficha");
  const [profile, setProfile] = useState<ProfessionalProfile | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const path = "/contractors-directory/" + encodeURIComponent(leadId) + "/profile";

  useEffect(() => {
    let active = true;
    setError("");
    net<ProfessionalProfile>(path).then(value => { if (active) setProfile(value); })
      .catch(reason => { if (active) setError(errorText(reason)); });
    return () => { active = false; };
  }, [path, retry]);

  if (!profile) return error ? <div role="alert" className="nw-error">
    {error} <button type="button" onClick={() => setRetry(value => value + 1)}>Reintentar</button>
  </div> : <p role="status">Cargando ficha…</p>;

  return <div className="nw-directory-profile">
    <nav className="nwc-tabs" aria-label="Secciones de la ficha">
      {SECTIONS.map(label => <button key={label} type="button" className={section === label ? "active" : ""}
        aria-pressed={section === label} onClick={() => setSection(label)}>{label}</button>)}
    </nav>
    {section === "Ficha" && (editing ?
      <DirectoryEditor profile={profile} path={path} cancel={() => setEditing(false)}
        onSaved={updated => { setProfile(updated); setEditing(false); onSaved(updated.name); }} />
      : <>
        <div className="nw-row nw-wrap">
          <h3>Ficha profesional</h3>
          {profile.can_edit && <button type="button" className="nw-btn" onClick={() => setEditing(true)}>Editar ficha</button>}
        </div>
        <p>{profile.details.work_summary || summary}</p>
        <dl>
          {TEXT_FIELDS.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{profile[key] || "Por confirmar"}</dd></div>)}
          <div><dt>Otros oficios</dt><dd>{trades.filter(trade => trade !== profile.specialty).join(", ") || "Sin registrar"}</dd></div>
          <div><dt>Dotación</dt><dd>{profile.workers ?? "Por confirmar"}</dd></div>
          <div><dt>Modalidad</dt><dd>{profile.entity_type === "company" ? "Empresa" : profile.entity_type === "individual" ? "Persona individual" : "Por confirmar"}</dd></div>
          <div><dt>Cuadrilla disponible</dt><dd>{profile.team_available === null ? "Por confirmar" : profile.team_available ? "Sí" : "No"}</dd></div>
          <div><dt>Herramientas</dt><dd>{profile.details.tools || "Sin registrar"}</dd></div>
          {profile.can_edit && profile.details.notes && <div><dt>Observaciones internas</dt><dd>{profile.details.notes}</dd></div>}
        </dl>
        <div className="nw-row nw-wrap">
          {profile.phone && <a className="nw-btn" href={"tel:" + profile.phone}>Llamar</a>}
          {profile.email && <a className="nw-btn" href={"mailto:" + profile.email}>Correo</a>}
        </div>
      </>)}
    {section === "Evaluación" && (profile.records.some(record => record.evaluated) ?
      profile.records.filter(record => record.evaluated).map(record => <details className="nwc-profile-extras" key={record.id}>
        <summary>{record.title} · {record.site}</summary>
        {record.evaluation ? <dl>{EVIDENCE.map(([key, label]) => <div key={key}>
          <dt>{label}</dt><dd>{record.evaluation?.evidence[key]}</dd>
        </div>)}</dl> : <p>Evaluación profesional registrada.</p>}
      </details>) : <p>Sin evaluaciones registradas en tus requerimientos visibles.</p>)}
    {section === "Actividad" && (profile.records.length || profile.edits.length ? <ul className="nw-directory-activity">
      {profile.edits.map(edit => <li key={edit.id}><strong>Ficha actualizada</strong>
        <span>{edit.author} · {dateTime(edit.at)}</span>{edit.reason && <span>{edit.reason}</span>}</li>)}
      {profile.records.map(record => <li key={record.id}><strong>{record.title}</strong>
        <span>{record.site} · {STAGES[record.stage] ?? record.stage}</span>
        <span>{dateTime(record.updated_at)}</span></li>)}
    </ul> : <p>Sin actividad registrada en tus requerimientos visibles.</p>)}
  </div>;
}

function DirectoryEditor({profile, path, onSaved, cancel}: {
  profile: ProfessionalProfile; path: string; onSaved: (updated: ProfessionalProfile) => void; cancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form className="nwc-track" onSubmit={async event => {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const changes: Record<string, string> = {};
    for (const [key] of TEXT_FIELDS) {
      const value = data.get(key);
      if (typeof value === "string" && value.trim() !== profile[key]) {
        changes[key === "phone" ? "contact_phone" : key === "email" ? "contact_email" : key] = value.trim();
      }
    }
    for (const key of ["workers", "entity_type", "team_available"] as const) {
      const value = String(data.get(key) || "");
      if (value && value !== String(profile[key])) changes[key] = value;
    }
    setBusy(true);
    setError("");
    try {
      const updated = await change<ProfessionalProfile>(path, {
        changes, revision: profile.revision, evidence: data.get("evidence"),
        tools: data.get("tools"), work_summary: data.get("work_summary"), notes: data.get("notes"),
      }, "PATCH");
      onSaved(updated);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }}>
    <div className="nwc-trackfields">
      {TEXT_FIELDS.map(([key, label]) => <label key={key}>{label}
        {key === "experience" ? <textarea name={key} rows={3} maxLength={1200} defaultValue={profile[key]}/> :
          <input name={key} disabled={profile.opt_out[key]} defaultValue={profile[key]}/>}
      </label>)}
      <label>Dotación<input name="workers" type="number" min={1} max={5000} defaultValue={profile.workers ?? ""}/></label>
      <label>Modalidad<select name="entity_type" defaultValue={profile.entity_type}>
        <option value="unknown">Por confirmar</option><option value="individual">Persona individual</option><option value="company">Empresa</option>
      </select></label>
      <label>Cuadrilla disponible<select name="team_available" defaultValue={profile.team_available === null ? "" : String(profile.team_available)}>
        <option value="">Por confirmar</option><option value="true">Sí</option><option value="false">No</option>
      </select></label>
    </div>
    {DETAILS_FIELDS.map(([key, label]) => <label key={key}>{label}
      <textarea name={key} rows={2} maxLength={key === "notes" ? 2000 : key === "tools" ? 700 : 1200} defaultValue={profile.details[key]}/>
    </label>)}
    <label>Fuente de los cambios<textarea name="evidence" rows={2} minLength={8} maxLength={2000} required/></label>
    {error && <p className="nw-error" role="alert">{error}</p>}
    <div className="nwc-trackactions nwc-decision-actions">
      <button type="button" disabled={busy} onClick={cancel}>Cancelar</button>
      <button type="submit" disabled={busy}>{busy ? "Guardando…" : "Guardar ficha"}</button>
    </div>
  </form>;
}
