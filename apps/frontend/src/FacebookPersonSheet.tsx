import { useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import {
  AlertCircle, ArrowRight, BriefcaseBusiness, CalendarClock, CheckCircle2,
  ClipboardList, Clock3, Link2, MapPin, MessageCircle, Phone, Mail, Save,
  ShieldCheck, Sparkles, UserRound, Users, X,
} from "lucide-react";
import { change, net } from "./networkApi";
import { errorText } from "./NetworkUI";
import "./facebook-person-sheet.css";
import PersonAvatar from "./PersonAvatar";
import DeleteContractorProfile from "./DeleteContractorProfile";

export type TrackingPerson = {
  id: string; name: string; company: string; category: string; stage: string;
  urgency: "high" | "normal" | "none"; next_action: string;
  profile_state?: string; trades?: string[]; needs_support: boolean;
  links?: { id: string; title: string; specialty: string }[];
  matches?: { id: string; title: string; specialty: string; reasons: string[]; linked: boolean }[];
};
type Lead = {
  id: string; name: string; company: string; specialty: string; trades?: string[];
  workers: number | null; availability: string; experience: string; documents_state: string;
  status: string; requirement_id: string | null; linked_needs?: string[];
  entity_type: string; interest_type: string; team_available: boolean | null;
  has_employees: boolean | null; work_area: string; work_communes?: string[];
  follow_up_on: string | null; follow_up_note: string; last_inbound_at: string | null;
  contact_phone?: string | null; phone_source?: string | null; phone_requested_at?: string | null;
  phone_opt_out?: boolean; contact_email?: string | null;
  email_source?: string | null; email_opt_out?: boolean; can_reply: boolean;
  profile: { summary: string; percent: number; completed:number; total:number; missing: string[]; evidence: string;
    galilea_experience?: string | null;
    notice_trade?: string | null;
    additional_services_pending?: boolean;
    declared_context?: {
      crew_size?: { value: string }; declared_origin?: { value: string };
      preferred_contact?: { value: "whatsapp" | "messenger" | "email" };
    };
  };
};
type Detail = { lead: Lead };
type RecoveryPreview = {
  changes: Record<string, {before: unknown; after: unknown}>;
  evidence: Record<string, unknown>;
};
const recoveryLabels: Record<string, string> = {
  display_name: "Nombre", specialty: "Oficio principal", entity_type: "Tipo de contratista",
  interest_type: "Tipo de interés", team_available: "Equipo de trabajo", workers: "Dotación",
  has_employees: "Personal contratado", employee_count: "Cantidad de empleados",
  experience: "Experiencia", work_area: "Cobertura de trabajo", work_communes: "Comunas",
  availability: "Disponibilidad", trades: "Oficios", phone_recorded: "Teléfono", email_recorded: "Correo",
  "declared_context.crew_size": "Dotación aproximada", "declared_context.declared_origin": "Procedencia",
  "declared_context.preferred_contact": "Canal preferido", "declared_context.crew_expandable": "Ampliación de cuadrilla",
  "declared_context.worked_at_galilea": "Experiencia en Galilea",
  "declared_context.galilea_experience_detail": "Detalle de experiencia en Galilea",
  "declared_context.notice_trade": "Oficio del aviso",
  "declared_context.additional_services_pending": "Otros servicios",
};
type BriefFact = { key:string; label:string; value:string; source:"chat"|"manual"|"registrado";
  at:string|null; source_message_id:string|null };
type Brief = { summary:string; facts:BriefFact[]; missing:string[];
  evidence:{id:string;text:string;at:string|null;source_message_id:string|null}[];
  message_count:number; messages_reviewed:number; limited:boolean; fingerprint:string;
  ai_eligible:boolean; ai:{summary:string;evidence_ids:string[];review_required:boolean}|null; };
const briefAttempts = new Set<string>();

type Match = { id:string; title:string; specialty:string; site?:string; reasons:string[]; linked?:boolean };
type Insights = { contact_id:string; next_action:string; matches:Match[] };
type Trace = {event:string; trade:string|null; at:string; source:string};
type Props = {
  person: TrackingPerson;
  onClose: () => void;
  onChanged: () => void;
  onOpenChat: (id:string) => void;
};
const dateText = (v?:string|null) => {
  if (!v) return "Por programar";
  // A date-only value is a calendar date, not UTC midnight (Chile would show the day before).
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) {
    const [year,month,day] = v.split("-");
    return `${day}-${month}-${year}`;
  }
  const date = new Date(v);
  return Number.isNaN(date.getTime()) ? v : new Intl.DateTimeFormat("es-CL", {
    day:"2-digit", month:"short", year:"numeric", timeZone:"America/Santiago",
  }).format(date);
};
const nameOf = (lead:Lead) => lead.name && lead.name !== "Interesado de Facebook" ?
  lead.name : lead.company || "Contacto sin nombre";
const interest = (v:string) => ({employment:"Busca empleo",service_offer:"Ofrece servicios",
  both:"Busca empleo y ofrece servicios"} as Record<string,string>)[v] || "Por confirmar";
const typeLabel = (v:string) => ({company:"Empresa declarada",individual:"Persona natural",
  unknown:"Por confirmar"} as Record<string,string>)[v] || "Por confirmar";
const traceLabel = (value:string) => value==="need_linked" ? "Necesidad vinculada" :
  value==="need_unlinked" ? "Necesidad desvinculada" : value==="trade_added" ?
  "Oficio registrado" : value==="trade_removed" ? "Oficio corregido" : "Ficha actualizada";
const validPhone = (text:string) => !text.trim() ||
  /^(?:\+?56[\s.-]?)?9[\s.-]?\d{4}[\s.-]?\d{4}$/.test(text.trim());
const Cell = ({title,value}:{title:string;value:string|number|null|undefined}) =>
  <div className="fbps-cell"><span>{title}</span><strong>{value===null||value===undefined||value===""?"Por confirmar":value}</strong></div>;

export default function FacebookPersonSheet({person,onClose,onChanged,onOpenChat}:Props) {
  const [data,setData]=useState<Detail|null>(null);
  const [insights,setInsights]=useState<Insights|null>(null);
  const [trace,setTrace]=useState<Trace[]>([]);
  const [brief,setBrief]=useState<Brief|null>(null);
  const [briefLoading,setBriefLoading]=useState(true);
  const [summaryBusy,setSummaryBusy]=useState(false);
  const [briefError,setBriefError]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [saving,setSaving]=useState(false);
  const [editing,setEditing]=useState(false);
  const [recovery,setRecovery]=useState<RecoveryPreview|null>(null);
  const [phone,setPhone]=useState("");
  const [email,setEmail]=useState("");
  const [date,setDate]=useState("");
  const [notes,setNotes]=useState("");
  const dialog=useRef<HTMLDivElement>(null);
  const closeButton=useRef<HTMLButtonElement>(null);
  const onCloseRef=useRef(onClose);
  onCloseRef.current=onClose;
  // Evitar que un clic externo o un cambio al chat descarte datos pendientes.
  const unsavedRef=useRef(false);
  const editingRef=useRef(false);
  editingRef.current=editing;
  unsavedRef.current=Boolean(editing && data && (
    phone.trim()!==(data.lead.contact_phone||"") ||
    email.trim()!==(data.lead.contact_email||"") ||
    date!==(data.lead.follow_up_on||"") ||
    notes.trim()!==(data.lead.follow_up_note||"")
  ));
  const confirmExit=()=>{
    if (unsavedRef.current && !window.confirm("Hay cambios sin guardar. ¿Salir sin guardarlos?")) return false;
    return true;
  };
  const exitSheet=()=>{if(confirmExit())onCloseRef.current();};
  useEffect(()=>{
    const oldFocus=document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const scroll=document.body.style.overflow;
    document.body.style.overflow="hidden";
    closeButton.current?.focus();
    function keydown(event:KeyboardEvent){
      if(event.key==="Escape"){event.preventDefault();exitSheet();}
      if(event.key!=="Tab"||!dialog.current)return;
      const controls=Array.from(dialog.current.querySelectorAll<HTMLElement>(
        "button:not([disabled]), input:not([disabled]), textarea:not([disabled]), summary, a[href]"
      )).filter(el=>el.getClientRects().length>0);
      if(!controls.length)return;
      if(event.shiftKey&&document.activeElement===controls[0]){
        event.preventDefault();controls[controls.length-1].focus();
      }else if(!event.shiftKey&&document.activeElement===controls[controls.length-1]){
        event.preventDefault();controls[0].focus();
      }
    }
    document.addEventListener("keydown",keydown);
    return()=>{document.removeEventListener("keydown",keydown);document.body.style.overflow=scroll;oldFocus?.focus();};
  },[]);
  async function reload(){
    const [detail,insight,history,snapshot]=await Promise.all([
      net<Detail>("/facebook/leads/"+person.id+"?include_messages=false"),
      net<Insights>("/facebook/leads/"+person.id+"/insights").catch(()=>null),
      net<Trace[]>("/facebook/leads/"+person.id+"/trace").catch(()=>[]),
      net<Brief>("/facebook/leads/"+person.id+"/conversation-brief").catch(()=>null),
    ]);
    setData(detail);setInsights(insight);setTrace(history);
    if(snapshot)setBrief(snapshot);
    setPhone(detail.lead.contact_phone||"");setEmail(detail.lead.contact_email||"");
    setDate(detail.lead.follow_up_on||"");
    setNotes(detail.lead.follow_up_note||"");
  }
  useEffect(()=>{
    let enabled=true;
    setData(null);setInsights(null);setTrace([]);setEditing(false);setRecovery(null);setError("");setNotice("");
    const path="/facebook/leads/"+person.id;
    let refreshing=true;
    void net<Detail>(path+"?include_messages=false").then(detail=>{
      if(!enabled)return;
      setData(detail);
      setPhone(detail.lead.contact_phone||"");setEmail(detail.lead.contact_email||"");
      setDate(detail.lead.follow_up_on||"");setNotes(detail.lead.follow_up_note||"");
    }).catch(e=>{if(enabled)setError(errorText(e));}).finally(()=>{refreshing=false;});
    void net<Insights>(path+"/insights").then(insight=>{
      if(enabled)setInsights(insight);
    }).catch(()=>{});
    void net<Trace[]>(path+"/trace").then(history=>{
      if(enabled)setTrace(history);
    }).catch(()=>{});
    let recoveryAttempted=false;
    const refreshFacts=async()=>{
      if(!enabled||document.hidden||editingRef.current||refreshing)return;
      refreshing=true;
      try{
        let detail=await net<Detail>("/facebook/leads/"+person.id+"?include_messages=false");
        if(!enabled||editingRef.current)return;
        if(!recoveryAttempted&&((!detail.lead.contact_phone&&!detail.lead.phone_opt_out)||
                                  (!detail.lead.contact_email&&!detail.lead.email_opt_out))){
          recoveryAttempted=true;
          await change("/facebook/leads/"+person.id+"/recover-contact",{});
          detail=await net<Detail>("/facebook/leads/"+person.id+"?include_messages=false");
        }
        if(!enabled||editingRef.current)return;
        setData(detail);
        setPhone(detail.lead.contact_phone||"");setEmail(detail.lead.contact_email||"");
        setDate(detail.lead.follow_up_on||"");setNotes(detail.lead.follow_up_note||"");
      }catch{/* Keep the last confirmed record; normal reload remains available. */}
      finally{refreshing=false;}
    };
    const timer=window.setInterval(refreshFacts,15000);
    window.addEventListener("focus",refreshFacts);
    return()=>{enabled=false;window.clearInterval(timer);window.removeEventListener("focus",refreshFacts);};
  },[person.id]);
  useEffect(()=>{
    let active=true;
    setBrief(null);setBriefLoading(true);setBriefError("");setSummaryBusy(false);
    let briefRequestActive=false;
    const loadSummary = () => {
      if (briefRequestActive || !active || document.hidden) return;
      briefRequestActive=true;
      void net<Brief>("/facebook/leads/"+person.id+"/conversation-brief")
      .then(snapshot=>{
        if(!active)return;
        setBrief(previous => previous?.fingerprint === snapshot.fingerprint &&
          previous.ai?.summary === snapshot.ai?.summary ? previous : snapshot);
        setBriefLoading(false);
        if(!snapshot.ai_eligible || snapshot.ai || !snapshot.evidence.length)return;
        const attemptKey=person.id+":"+snapshot.fingerprint;
        if(briefAttempts.has(attemptKey))return;
        briefAttempts.add(attemptKey);
        setSummaryBusy(true);
        // This is an additional, consent-gated interpretation; the factual
        // summary is visible immediately without waiting for the provider.
        change<Brief>("/facebook/leads/"+person.id+"/conversation-brief",{})
          .then(generated=>{if(active)setBrief(generated);})
          .catch(()=>{if(active)setBriefError("No se pudo generar la interpretación IA. Los datos registrados siguen disponibles.");})
          .finally(()=>{if(active)setSummaryBusy(false);});
      }).catch(e=>{if(active){setBriefLoading(false);setBriefError(errorText(e));}})
      .finally(()=>{briefRequestActive=false;});
    };
    loadSummary();
    const timer=window.setInterval(loadSummary,45000);
    window.addEventListener("focus",loadSummary);
    return()=>{
      active=false;window.clearInterval(timer);
      window.removeEventListener("focus",loadSummary);
    };
  },[person.id]);
  async function save(e:FormEvent){
    e.preventDefault();
    if(saving||!data)return;
    if(!validPhone(phone)){setError("Número inválido. Usa +56 9 1234 5678 o deja vacío.");return;}
    if(email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())){setError("Correo electrónico inválido.");return;}
    setSaving(true);setError("");setNotice("");
    try{
      // Do not overwrite a contact captured while this form was open unless
      // the operator explicitly edited that field.
      const patch:Record<string,string|null>={};
      if(phone.trim()!==(data.lead.contact_phone||""))patch.contact_phone=phone.trim();
      if(email.trim()!==(data.lead.contact_email||""))patch.contact_email=email.trim();
      if(date!==(data.lead.follow_up_on||""))patch.follow_up_on=date||null;
      if(notes.trim()!==(data.lead.follow_up_note||""))patch.follow_up_note=notes.trim();
      if(Object.keys(patch).length)await change("/facebook/leads/"+person.id,patch,"PATCH");
      await reload();setEditing(false);setNotice("Ficha actualizada.");onChanged();
    }catch(e){setError(errorText(e));}
    finally{setSaving(false);}
  }
  async function link(id:string,unlink:boolean){
    if(saving)return;setSaving(true);setError("");setNotice("");
    try{
      await change("/facebook/leads/"+person.id+"/needs/"+id+(unlink?"/unlink":"/link"),{});
      await reload();setNotice(unlink?"Vínculo retirado.":"Necesidad vinculada para revisión.");onChanged();
    }catch(e){setError(errorText(e));}finally{setSaving(false);}
  }
  async function requestPhone(){
    if(saving)return;setSaving(true);setError("");setNotice("");
    try{
      await change("/facebook/leads/"+person.id+"/request-phone",{});
      setNotice("Solicitud de número puesta en cola de Messenger.");onChanged();
    }catch(e){setError(errorText(e));}finally{setSaving(false);}
  }
  async function recoverProfile(apply: boolean){
    if(saving||editing)return;
    setSaving(true);setError("");setNotice("");
    const route="/facebook/leads/"+person.id+"/refresh-profile";
    try{
      if(apply){
        await change(route,{});
        setRecovery(null);
        await reload();
        setNotice("Recuperación aplicada a la ficha.");
        onChanged();
      }else{
        setRecovery(await change<RecoveryPreview>(route+"?dry_run=true",{}));
      }
    }catch(e){setError(errorText(e));}
    finally{setSaving(false);}
  }
  const recoveryFields = recovery ? Object.entries(recoveryLabels).flatMap(([field,label]) => {
    const [parent,child]=field.split(".");
    const change=recovery.changes[parent];
    if(!change)return [];
    if(!child)return [label];
    const before=(change.before as Record<string,unknown>|null)?.[child];
    const after=(change.after as Record<string,unknown>|null)?.[child];
    return before!==after && recovery.evidence[field] ? [label] : [];
  }) : [];
  const lead=data?.lead;
  const linked=new Set(lead?.linked_needs || (lead?.requirement_id?[lead.requirement_id]:[]));
  const matches=insights?.matches||person.matches||[];
  return createPortal(<div className="fbps-overlay">
    <div ref={dialog} className="fbps-dialog" role="dialog" aria-modal="true"
      aria-label={"Ficha de "+(lead?nameOf(lead):person.name)}>
      <div className="fbps-titlebar"><span><UserRound size={16}/> Ficha inteligente · Red de Obras</span>
        <button ref={closeButton} type="button" className="fbps-close" onClick={exitSheet} aria-label="Cerrar ficha">
          <X size={19}/></button></div>
      {!lead?<div className="fbps-loading" role="status">{error||"Cargando ficha…"}</div>:<>
        <header className="fbps-header">
          <PersonAvatar name={nameOf(lead)} size="lg" className="fbps-avatar-portrait" />
          <div className="fbps-person"><h2>{nameOf(lead)}</h2><div className="fbps-tags">
            <span className="fbps-tag trade">{lead.trades && lead.trades.length > 1 ? `${lead.trades.length} oficios declarados` : lead.specialty||person.category||"Oficio por confirmar"}</span>
            <span className={"fbps-tag "+(person.needs_support?"amber":person.urgency==="high"?"rose":"mint")}>
              {person.stage}</span>
            <span className="fbps-tag pale">{lead.profile.completed}/{lead.profile.total} datos básicos</span>
          </div><p>Información declarada · Pendiente de verificación</p></div>
          <div className="fbps-actions">
            <button type="button" className="fbps-button" onClick={()=>{if(editing&&!confirmExit())return;setEditing(v=>!v);}}>
              <ClipboardList size={16}/>{editing?"Cerrar edición":"Editar seguimiento"}</button>
            <button type="button" className="fbps-button main" onClick={()=>{if(confirmExit())onOpenChat(person.id);}}>
              <MessageCircle size={16}/> Ver chat</button>
          </div>
        </header>
        {error&&<p className="fbps-error" role="alert">{error}</p>}
        {notice&&<p className="fbps-notice" role="status"><CheckCircle2 size={16}/>{notice}</p>}
        <div className="fbps-scroll">
          {editing&&<form className="fbps-editor" onSubmit={save}>
            <div><h3>Editar seguimiento</h3><small>Los cambios solo se guardan en GALANT.</small></div>
            <label>Teléfono voluntario<input type="tel" inputMode="tel" autoComplete="off"
              value={phone} onChange={e=>setPhone(e.target.value)} maxLength={26}
              placeholder="+56 9 1234 5678"/></label>
            <label>Correo voluntario<input type="email" autoComplete="off"
              value={email} onChange={e=>setEmail(e.target.value)} maxLength={254}
              placeholder="contacto@ejemplo.cl"/></label>
            <label>Fecha de seguimiento<input type="date" value={date} onChange={e=>setDate(e.target.value)}/></label>
            <label className="fbps-notes-field">Nota interna<textarea rows={2} maxLength={240}
              value={notes} onChange={e=>setNotes(e.target.value)}/></label>
            <button type="submit" disabled={saving} className="fbps-button main"><Save size={16}/>
              {saving?"Guardando…":"Guardar"}</button>
          </form>}
          <div className="fbps-grid">
            <section className="fbps-card fbps-ai fbps-conversation" aria-label="Análisis de la conversación">
              <div className="fbps-conversation-heading">
                <h3><Sparkles size={19}/> Galancito · Resumen del chat</h3>
                <span className="fbps-analysis-label">{brief?.ai ? "Interpretación IA · verificar" :
                  summaryBusy ? "IA analizando…" : "Síntesis basada en datos"}</span>
              </div>
              {briefLoading?<p role="status" className="fbps-muted">Leyendo conversación y datos registrados…</p>:
                <p className="fbps-chat-summary">{brief?.ai?.summary||brief?.summary||
                    "Aún no hay suficiente información para elaborar un resumen."}</p>}
              {brief?.summary && brief.ai &&
                <p className="fbps-recorded-facts"><b>Datos registrados:</b> {brief.summary}</p>}
              {briefError&&<small className="fbps-muted" role="status">{briefError}</small>}
              <div className="fbps-evidence">
                <b>Qué dijo la persona</b>
                {brief?.evidence.length?brief.evidence.slice(-3).map(item=>
                  <blockquote key={item.id}><span>“{item.text}”</span>
                    <small>{dateText(item.at)} · Messenger</small></blockquote>):
                  <p className="fbps-muted">No hay declaraciones profesionales recientes que se puedan citar.</p>}
              </div>
              <small className="fbps-muted">Información orientativa, sin acreditación laboral ni documental.
                {brief?.limited?" Se revisaron los últimos 75 mensajes recibidos.":""}</small>
            </section>
            <section className="fbps-card fbps-next">
              <h3><ClipboardList size={18}/> Próximo paso</h3>
              <p>{insights?.next_action||person.next_action||"Confirmar oficio y disponibilidad."}</p>
              <div className="fbps-next-pending"><b>Por confirmar</b>
                {(brief?.missing||lead.profile.missing).slice(0,4).map(item=><span key={item}>
                  <AlertCircle size={14}/>{item}</span>)}
                {!(brief?.missing||lead.profile.missing).length&&
                  <small>Datos básicos registrados. Falta validar antecedentes.</small>}
              </div>
            </section>
            <section className="fbps-card fbps-facts">
              <h3><ShieldCheck size={18}/> Datos identificados en la conversación</h3>
              {brief?.facts?.length?<div className="fbps-fact-grid">
                {brief.facts.map(fact=><div key={fact.key} className="fbps-fact">
                  <span>{fact.label}</span><strong>{fact.value}</strong>
                  <small className={"fbps-fact-source "+fact.source}>
                    {fact.source==="chat"?"Declarado en chat":
                    fact.source==="manual"?"Ingresado manualmente":"Dato registrado"}</small>
                </div>)}
              </div>:<p className="fbps-muted">Sin datos extraídos todavía. La conversación se puede consultar en «Ver chat».</p>}
            </section>

            <section className="fbps-card"><h3><UserRound size={18}/> Datos generales</h3><div className="fbps-fields">
              <Cell title="Nombre" value={lead.name==="Interesado de Facebook"?"Por confirmar":lead.name}/>
              <Cell title="Perfil" value={typeLabel(lead.entity_type)}/>
              <Cell title="Interés" value={interest(lead.interest_type)}/>
              <Cell title="Empresa declarada" value={lead.company}/>
              <div className={!lead.contact_phone?"fbps-contact-pending":""}>
                <Cell title="Teléfono" value={lead.contact_phone||"Pendiente"}/>
              </div>
              <div className={!lead.contact_email?"fbps-contact-pending":""}>
                <Cell title="Correo electrónico" value={lead.contact_email||"Pendiente"}/>
              </div>
              {!lead.contact_phone && !lead.contact_email && <p className="fbps-contact-help">
                <Mail size={14}/> Falta teléfono o correo para coordinar fuera de Messenger.
                Se pueden solicitar solo de manera opcional cuando corresponda.
              </p>}
              {lead.profile.declared_context?.preferred_contact &&
                <Cell title="Canal preferido" value={lead.profile.declared_context.preferred_contact.value === "whatsapp" ? "WhatsApp" : lead.profile.declared_context.preferred_contact.value === "email" ? "Correo electrónico" : "Messenger"}/>}
              <Cell title="Origen del número" value={lead.phone_source==="message"?"Enviado voluntariamente":
                lead.phone_source==="manual"?"Registrado por administración":"Sin dato"}/>
              {!lead.contact_phone&&!lead.phone_opt_out&&!lead.phone_requested_at&&lead.can_reply&&
                <button type="button" className="fbps-inline-action" onClick={()=>void requestPhone()} disabled={saving}>
                  <Phone size={15}/> Solicitar número para coordinación</button>}
              {!lead.contact_phone && lead.phone_requested_at &&
                <small className="fbps-muted">Solicitud creada · comprobar envío en chat · {dateText(lead.phone_requested_at)}</small>}
              {!lead.contact_phone && lead.phone_opt_out &&
                <small className="fbps-muted">Prefiere continuar sin compartir teléfono</small>}
            </div></section>
            <section className="fbps-card"><h3><BriefcaseBusiness size={18}/> Oficios y experiencia</h3>
              <div className="fbps-tags">{[...new Set(lead.trades?.length?lead.trades:
                (lead.specialty?[lead.specialty]:[]))].map(t=><span key={t} className="fbps-tag trade">{t}</span>)}</div>
              {lead.profile.additional_services_pending ? <p className="fbps-muted">Servicios adicionales por precisar</p> : null}
              <div className="fbps-fields"><Cell title="Experiencia" value={lead.experience}/>
                {lead.profile.notice_trade ? <Cell title="Interés en aviso" value={lead.profile.notice_trade}/> : null}
                <Cell title="Experiencia previa en Galilea" value={lead.profile.galilea_experience}/>
                <Cell title="Trabaja con equipo" value={lead.team_available===null?"Por confirmar":lead.team_available?"Sí":"No"}/>
                <Cell title="Cuadrilla declarada" value={lead.profile.declared_context?.crew_size?.value ?? lead.workers}/>
                <Cell title="Tiene empleados" value={lead.has_employees===null?"Por confirmar":lead.has_employees?"Sí":"No"}/>
              </div></section>
            <section className="fbps-card"><h3><MapPin size={18}/> Disponibilidad y cobertura</h3>
              <div className="fbps-fields"><Cell title="Disponibilidad" value={lead.availability}/>
                <Cell title="Comunas de trabajo" value={lead.work_communes?.length?lead.work_communes.join(", "):lead.work_area}/>
                {lead.profile.declared_context?.declared_origin &&
                  <Cell title="Procedencia" value={lead.profile.declared_context.declared_origin.value}/>}
                <Cell title="Último mensaje" value={dateText(lead.last_inbound_at)}/>
                <Cell title="Próximo seguimiento" value={dateText(lead.follow_up_on)}/></div></section>
            <section className="fbps-card"><h3><ShieldCheck size={18}/> Estado del proceso</h3>
              <div className="fbps-fields"><Cell title="Situación" value={person.stage}/>
                <Cell title="Necesidades vinculadas" value={linked.size}/>
                <Cell title="Documentación" value={lead.documents_state==="verified"?"Revisada":
                  lead.documents_state==="declared"?"Declarada":"Sin revisar"}/>
                <Cell title="Siguiente acción" value={insights?.next_action||person.next_action}/></div></section>
            <section className="fbps-card"><h3><AlertCircle size={18}/> Por confirmar
              <span className="fbps-count">{lead.profile.missing.length}</span></h3>
              {lead.profile.missing.length?
                <div className="fbps-missing">{lead.profile.missing.map(t=><div key={t}>
                  <AlertCircle size={15}/>{t}</div>)}</div>:
                <p className="fbps-muted">Sin campos básicos pendientes. Los antecedentes requieren validación.</p>}
              <button type="button" className="fbps-inline-action" disabled={saving||editing}
                onClick={()=>void recoverProfile(false)}><ClipboardList size={15}/> Revisar datos del chat</button>
              {recovery&&<div role="status">
                <p>{recoveryFields.length
                  ? "Se encontraron declaraciones para actualizar estos campos."
                  : "El historial revisado no aporta datos nuevos para la ficha."}</p>
                {!!recoveryFields.length&&<>
                  <ul>{recoveryFields.map(label=><li key={label}>{label}</li>)}</ul>
                  <button type="button" className="fbps-button main" disabled={saving||editing}
                    onClick={()=>void recoverProfile(true)}>Aplicar recuperación</button>
                </>}
                <button type="button" className="fbps-button" disabled={saving}
                  onClick={()=>setRecovery(null)}>Cerrar revisión</button>
              </div>}
            </section>
            <section className="fbps-card"><h3><Link2 size={18}/> Necesidades relacionadas</h3>
              {!matches.length&&!(person.links||[]).length&&
                <p className="fbps-muted">No hay necesidades relacionadas con los datos actuales.</p>}
              <div className="fbps-needs">{matches.map(m=><div className="fbps-need" key={m.id}>
                <div><b>{m.title}</b><small>{m.specialty||"Necesidad de obra"}</small></div>
                <button type="button" disabled={saving} onClick={()=>void link(m.id,linked.has(m.id))}>
                  {linked.has(m.id)?"Desvincular":"Vincular"}</button></div>)}
                {(person.links||[]).filter(l=>!matches.some(m=>m.id===l.id)).map(l=>
                  <div className="fbps-need" key={l.id}><div><b>{l.title}</b><small>Vinculada anteriormente</small></div>
                    <button type="button" disabled={saving} onClick={()=>void link(l.id,true)}>Desvincular</button>
                  </div>)}</div><small>La coincidencia no implica contratación.</small></section>
            <section className="fbps-card"><h3><Clock3 size={18}/> Últimos movimientos</h3>
              {!trace.length&&<p className="fbps-muted">Aún no se registran movimientos.</p>}
              <div className="fbps-timeline">{trace.slice(0,8).map((t,i)=><div key={i}>
                <span className="fbps-dot"/><div><b>{traceLabel(t.event)}</b>
                  <small>{t.trade?t.trade+" · ":""}{dateText(t.at)}</small></div></div>)}</div></section>
            <section className="fbps-card"><h3><Users size={18}/> Observaciones</h3>
              <p className="fbps-muted">{lead.follow_up_note||"Sin observaciones registradas."}</p>
              <button type="button" className="fbps-inline-action" onClick={()=>setEditing(true)}>
                <ArrowRight size={15}/> Agregar observación</button>
            </section>
            <DeleteContractorProfile key={lead.id} id={lead.id} name={nameOf(lead)} onRemoved={()=>{onClose();onChanged();}}/>
          </div>
        </div>
      </>}
    </div>
  </div>, document.body);
}
