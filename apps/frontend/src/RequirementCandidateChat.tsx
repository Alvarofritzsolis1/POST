import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowLeft, CircleAlert, Clock3, LoaderCircle, MessageCircle, RefreshCw, Send } from "lucide-react";
import { change, net } from "./networkApi";
import { errorText } from "./NetworkUI";

type Message = {
  id: string; direction: "inbound" | "outbound"; state: string;
  body: string; automated: boolean; error: string | null;
  created_at: string; updated_at: string;
  channel?: "messenger" | "internal"; author_name?: string; author_role?: string;
};
type Thread = { lead_id: string; name: string; messages: Message[];
  can_reply: boolean; can_write: boolean; reply_notice: string; revision: string;
  reply_mode?: "standard" | "human_agent" | "unavailable" };
type ThreadResponse = Omit<Thread, "messages"> & {messages: Message[] | null};
const stateLabel = (state: string) => ({
  pending: "En cola", ai_pending: "Preparando", drafting: "Preparando",
  sending: "Enviando", sent: "Enviado por Meta",
  received: "Recibido", failed: "Error al enviar",
  uncertain: "Confirmación pendiente", cancelled: "Cancelado",
}[state] || state);
const time = (stamp: string) => {
  const date = new Date(stamp);
  return Number.isFinite(date.getTime()) ? date.toLocaleString("es-CL", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  }) : "";
};

export default function RequirementCandidateChat({
  requirementId, leadId, name, contactMissing, onBack, onDraftDirty,
}: {
  requirementId?: string; leadId: string; name: string;
  contactMissing: boolean; onBack: () => void; onDraftDirty: (value: boolean) => void;
}) {
  const [thread, setThread] = useState<Thread | null>(null);
  const [draft, setDraft] = useState("");
  const [preferredChannel, setPreferredChannel] = useState<"messenger" | "internal" | null>(null);
  const channel = preferredChannel ?? (thread?.can_reply ? "messenger" : "internal");
  const canSubmit = Boolean(thread?.can_write && (channel === "internal" || thread.can_reply));
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);
  const followBottom = useRef(true);
  const revisionRef = useRef<string | null>(null);
  const requestSequence = useRef(0);
  const refreshBusy = useRef(false);
  const sendingRef = useRef(false);
  const mounted = useRef(false);
  useEffect(() => { onDraftDirty(Boolean(draft.trim())); }, [draft, onDraftDirty]);
  const chatPath = requirementId
    ? "/requirements/" + encodeURIComponent(requirementId) + "/candidates/" + encodeURIComponent(leadId) + "/chat"
    : "/contractors-directory/" + encodeURIComponent(leadId) + "/chat";

  const refresh = useCallback(async (quiet = false) => {
    if (quiet && refreshBusy.current) return;
    const sequence = ++requestSequence.current;
    refreshBusy.current = true;
    if (!quiet) setLoading(true);
    try {
      const revision = quiet ? revisionRef.current : null;
      const result = await net<ThreadResponse>(chatPath + (revision ? "?known_revision=" + encodeURIComponent(revision) : ""));
      if (!mounted.current || sequence !== requestSequence.current) return;
      revisionRef.current = result.revision;
      setThread(previous => ({...result, messages: result.messages ?? previous?.messages ?? []}));
      // Polling must never turn a private draft into a Meta reply.
      setPreferredChannel(previous => previous ?? (result.can_reply ? "messenger" : "internal"));
      if (!quiet) setError("");
    } catch (err) {
      if (mounted.current && sequence === requestSequence.current && !quiet) setError(errorText(err));
    } finally {
      if (sequence === requestSequence.current) {
        refreshBusy.current = false;
        if (mounted.current) setLoading(false);
      }
    }
  }, [chatPath]);

  useEffect(() => {
    mounted.current = true;
    revisionRef.current = null;
    setThread(null);
    followBottom.current = true;
    setPreferredChannel(null);
    setDraft("");
    setError("");
    setNotice("");
    void refresh();
    return () => { mounted.current = false; ++requestSequence.current; refreshBusy.current = false; };
  }, [refresh]);
  useEffect(() => {
    const poll = () => { if (!document.hidden && !sendingRef.current) void refresh(true); };
    const interval = window.setInterval(poll, 6000);
    window.addEventListener("focus", poll);
    return () => { window.clearInterval(interval); window.removeEventListener("focus", poll); };
  }, [refresh]);
  useEffect(() => {
    if (!loading && followBottom.current && endRef.current?.parentElement) {
      const list = endRef.current.parentElement;
      list.scrollTop = list.scrollHeight;
    }
  }, [loading, thread?.messages.length]);

  async function send() {
    const message = draft.trim();
    if (!message || sendingRef.current || !canSubmit) return;
    const humanResponse = channel === "messenger" && thread?.reply_mode === "human_agent";
    if (humanResponse && !window.confirm("¿Confirmas que es una respuesta manual a la consulta del contacto, sin publicidad ni promociones?")) return;
    sendingRef.current = true;
    setBusy(true); setNotice(""); setError("");
    try {
      const saved = await change<Message>(chatPath, {message, channel, human_response: humanResponse});
      if (!mounted.current) return;
      ++requestSequence.current;
      refreshBusy.current = false;
      revisionRef.current = null;
      setThread(previous => previous ? {...previous, messages: [...previous.messages.filter(item => item.id !== saved.id), saved]} : previous);
      followBottom.current = true;
      setDraft("");
      setNotice(channel === "internal" ? "Mensaje interno guardado. No se envió al contacto." : "Mensaje en cola. Revisa su estado para confirmar el envío.");
      await refresh(true);
    } catch (err) { if (mounted.current) setError(errorText(err)); }
    finally { sendingRef.current = false; if (mounted.current) setBusy(false); }
  }
  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  }
  function chooseChannel(next: "messenger" | "internal") {
    if (next === channel) return;
    if (draft.trim() && !window.confirm(next === "messenger"
      ? "El texto actual pasará a ser una respuesta al contacto. ¿Cambiar a Messenger?"
      : "El texto actual quedará como mensaje privado del equipo. ¿Cambiar a interno?")) return;
    setPreferredChannel(next);
  }
  function suggest() {
    setDraft("Podemos seguir coordinando por acá. Si te acomoda, también puedes dejar un teléfono o correo para que el equipo pueda contactarte. Es opcional.");
    setNotice("Sugerencia editable. Revisa el mensaje antes de enviarlo.");
  }
  return <div className="nwc-chat" aria-label={"Conversación con " + name}>
    <div className="nwc-chat-heading">
      <button type="button" className="nwc-chat-back" onClick={onBack}>
        <ArrowLeft size={17}/> Volver a la ficha
      </button>
      <div><strong><MessageCircle size={18}/> Chat · {name}</strong>
        <small>Messenger y mensajes internos · Historial del contacto</small></div>
      <button type="button" className="nwc-chat-reload" onClick={() => void refresh()}
        aria-label="Actualizar conversación" title="Actualizar"><RefreshCw size={17}/></button>
    </div>
    {error && <div className="nwc-error" role="alert"><CircleAlert size={16}/>{error}
      <button type="button" onClick={()=>void refresh()}>Reintentar</button></div>}
    {loading && !thread ?
      <div className="nwc-empty"><LoaderCircle size={22} className="nwc-spin"/> Cargando mensajes…</div> :
      <div className="nwc-chat-timeline" role="log" aria-label="Historial de Messenger y mensajes internos" aria-live="polite" onScroll={event => { const list = event.currentTarget; followBottom.current = list.scrollHeight - list.scrollTop - list.clientHeight < 60; }}>
        {thread?.messages.length ? thread.messages.map(message =>
          <div key={message.id} className={"nwc-chat-line " + (message.direction === "outbound" ? "out" : "in") + (message.channel === "internal" ? " internal" : message.author_name ? " human" : "")}>
            <div className="nwc-chat-bubble">
              {message.author_name && <strong className="nwc-chat-author">{message.author_name}{message.author_role === "resident" ? " · Residente" : message.author_role === "admin" ? " · Administración" : ""}</strong>}
              <p>{message.body || "Mensaje sin texto"}</p>
              <small>{time(message.created_at)} · {message.direction === "inbound" ?
                "Recibido" : message.channel === "internal" ? "Interno · no enviado" : stateLabel(message.state)}{message.automated ? " · Galancito" : ""}</small>
              {message.error && <small className="nwc-chat-failed">{message.error}</small>}
            </div>
          </div>
        ) : <div className="nwc-empty">No hay mensajes sincronizados para este contacto.</div>}
        <div ref={endRef}/>
      </div>}
    <form className="nwc-chat-compose" onSubmit={(e:FormEvent)=>{e.preventDefault();void send();}}>
      {(!thread?.can_reply || (channel === "messenger" && thread?.reply_mode === "human_agent")) && <div className="nwc-chat-blocked"><Clock3 size={16}/>
        {thread?.reply_notice || "Cargando autorización para responder…"}</div>}
      {thread?.can_write && <div className="nwc-chat-modes" role="group" aria-label="Destino del mensaje">
        <button type="button" disabled={!thread.can_reply || busy} aria-pressed={channel === "messenger"}
          onClick={() => chooseChannel("messenger")}>Messenger</button>
        <button type="button" disabled={busy} aria-pressed={channel === "internal"}
          onClick={() => chooseChannel("internal")}>Mensaje interno</button>
      </div>}
      {contactMissing && thread?.can_reply && thread.reply_mode !== "human_agent" && channel === "messenger" && <button type="button" className="nwc-chat-suggestion"
        disabled={busy} onClick={suggest}>Sugerir cómo pedir un medio de contacto <span>Opcional</span></button>}
      <label htmlFor="nwc-chat-text">{channel === "internal" ? "Mensaje interno · visible para el equipo autorizado" : "Mensaje al contacto"}</label>
      <div className="nwc-chat-compose-row">
        <textarea id="nwc-chat-text" rows={3} maxLength={550}
          placeholder={thread?.can_write ? "Escribe tu mensaje…" : "Solo lectura"}
          disabled={!thread?.can_write || busy} value={draft}
          onChange={e=>setDraft(e.target.value)} onKeyDown={keyDown}/>
        <button type="submit" disabled={!canSubmit || busy || !draft.trim()}
          title={channel === "internal" ? "Guardar mensaje interno" : "Enviar mensaje por Messenger"}>
          {busy ? <LoaderCircle size={17} className="nwc-spin"/> : <Send size={17}/>} {channel === "internal" ? "Guardar" : "Enviar"}
        </button>
      </div>
      {notice && <small className="nwc-chat-notice" role="status">{notice}</small>}
      <small>Enter {channel === "internal" ? "guarda" : "envía"} · Shift+Enter agrega una línea.</small>
    </form>
  </div>;
}
