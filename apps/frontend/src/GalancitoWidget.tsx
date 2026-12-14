import { useEffect, useRef, useState, type FormEvent } from "react";
import { Bot, MessageCircle, Send, ShieldCheck, Sparkles, X, Maximize2, Minimize2, RotateCcw, Download, SlidersHorizontal, CheckCircle2, AlertCircle } from "lucide-react";
import { ApiError, request, downloadInternalReport, deleteInternalConversation } from "./api";
import { change, net } from "./networkApi";
import "./galancito.css";

type ChatLine = { role: "user" | "assistant"; text: string; source?: string; runId?: string; question?: string; rated?: boolean; reportable?: boolean };
type Reply = { name: string; answer: string; source: string; notice?: string; run_id?: string; external_used?: boolean;
  references?: {id: string; version: number; title: string}[]; reportable?: boolean;
  conversation_id?: string | null; history_saved?: boolean };
type Status = { name: string; local_ai_available: boolean; external_ai_available: boolean; read_only: boolean; can_teach?: boolean; internal_available?: boolean; web_available?: boolean; internal_ai_available?: boolean; local_model_status?: "not_configured"|"unavailable"|"connected"|"running"; reply_timeout_seconds?: number; general_model?: string; general_model_ready?: boolean; complex_api_available?: boolean };
type SavedConversation = {id:string;title:string;updated_at:string;expires_at:string;turns:number};
type SavedTurn = {role:"user"|"assistant";text:string;run_id?:string;reportable?:boolean;question?:string};
const EXAMPLES = [
  "¿Qué publicaciones siguen pendientes?",
  "¿Cómo mejorar el seguimiento de candidatos?",
];

export default function GalancitoWidget() {
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [lastFailed, setLastFailed] = useState("");
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState<ChatLine[]>([]);
  const [status, setStatus] = useState<Status | null>(null);
  const [probing, setProbing] = useState(false);
  const [probeNotice, setProbeNotice] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  async function testModel() {
    if (probing || busy) return;
    setProbing(true); setProbeNotice("");
    try {
      const result = await request<{
        status:string;responsive:boolean;message:string;elapsed_ms?:number;
        installed?:boolean;loaded?:boolean;configured_model?:string;response_model?:string|null;
      }>("/network/galancito/diagnostic", {method:"POST", body:"{}"});
      setProbeNotice((result.responsive ? "Verificado: " : "No verificado: ") +
        result.message +
        (result.responsive && result.response_model ? " · " + result.response_model : "") +
        (typeof result.elapsed_ms === "number" ? " · " + (result.elapsed_ms / 1000).toFixed(1) + " s" : ""));
      const updated = await net<Status>("/galancito/status");
      setStatus(updated);
    } catch (err) {
      setProbeNotice(err instanceof ApiError ? "Error HTTP " + err.status + " al probar Ollama." :
        "No se pudo completar la comprobación del modelo.");
    } finally { setProbing(false); }
  }
  const [webConsent, setWebConsent] = useState(false);
  const [saveMemory, setSaveMemory] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [savedList, setSavedList] = useState<SavedConversation[]>([]);
  const [showSaved, setShowSaved] = useState(false);
  const [memoryBusy, setMemoryBusy] = useState(false);
  async function loadSaved() {
    try {
      const result = await net<{conversations:SavedConversation[]}>("/galancito/conversations");
      setSavedList(result.conversations);
    } catch { setError("No pude cargar tus conversaciones guardadas."); }
  }
  async function restoreSaved(id:string) {
    if (busy || memoryBusy) return;
    setMemoryBusy(true); setError("");
    try {
      const result = await net<{id:string;turns:SavedTurn[]}>("/galancito/conversations/"+encodeURIComponent(id));
      const turns:ChatLine[] = result.turns.map(turn=>turn.role === "assistant"
        ? {role:"assistant",text:turn.text,runId:turn.run_id,reportable:turn.reportable,question:turn.question}
        : {role:"user",text:turn.text});
      setHistory(turns); setConversationId(result.id); setSaveMemory(true); setShowSaved(false);
    } catch { setError("No pude restaurar la conversación seleccionada."); }
    finally { setMemoryBusy(false); }
  }
  async function eraseSaved(id:string) {
    if (busy || memoryBusy) return;
    setMemoryBusy(true); setError("");
    try {
      await deleteInternalConversation(id);
      setSavedList(prev=>prev.filter(item=>item.id!==id));
      if (conversationId===id) {
        setConversationId(null); setHistory([]);
      }
    } catch { setError("No pude eliminar la conversación."); }
    finally { setMemoryBusy(false); }
  }
  const [exporting, setExporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [feedbackBusy, setFeedbackBusy] = useState(false);
  const [feedbackNotice, setFeedbackNotice] = useState("");
  const historyPane = useRef<HTMLDivElement | null>(null);
  const followTail = useRef(true);

  useEffect(() => {
    if (!open) return;
    void net<Status>("/galancito/status").then(setStatus)
      .catch(() => setStatus({name: "Galancito", local_ai_available: false, external_ai_available: false, read_only: true}));
  }, [open]);

  useEffect(() => {
    const pane = historyPane.current;
    if (open && pane && followTail.current) pane.scrollTop = pane.scrollHeight;
  }, [open, history, busy]);

  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const question = message.trim();
    if (busy || question.length < 2) return;
    followTail.current = true;
    setMessage("");
    setError("");
    setLastFailed("");
    setHistory((prev) => [...prev, {role: "user", text: question}]);
    setBusy(true);
    const controller = new AbortController();
    // Permit the local model to load and infer under temporary VPS load.
    // The previous 9-second client deadline cut off requests prematurely.
    // The API advertises the actual Ollama budget, including a margin for
    // database work. Never abort before a permitted model response completes.
    const limitMs = Math.min(510000, Math.max(30000, (status?.reply_timeout_seconds ?? 492) * 1000));
    const deadline = window.setTimeout(() => controller.abort(), limitMs);
    try {
      const reply = await request<Reply>("/network/galancito/chat", {
        method: "POST", signal: controller.signal, body: JSON.stringify({
        message: question, area: "general",
        history: history.filter(item => item.role === "user").slice(-4).map(item =>
          ({role: "user", text: item.text.slice(0, 500)})),
        // The backend alone checks complexity, approved connections, quotas and privacy;
        // never depend on the optional status request having completed.
        allow_external_ai: true,
        // Session authorization, not a forced web search for every message.
        auto_web: webConsent && !!status?.web_available,
        save_history: saveMemory,
        conversation_id: saveMemory ? conversationId : null,
        }),
      });
      if (saveMemory && reply.conversation_id) {
        setConversationId(reply.conversation_id);
        if (reply.history_saved) void loadSaved();
      }
      setHistory((prev) => [...prev, {role: "assistant", runId: reply.run_id, question,
        source: reply.source, reportable: Boolean(reply.reportable), text: reply.answer + (reply.references?.length ? "\nReferencia: " + reply.references.map(r => `${r.title} (v${r.version})`).join(", ") : "") +
        (reply.notice ? "\n" + reply.notice : "")}]);
    } catch (err) {
      setLastFailed(question);
      setHistory((prev) => [...prev, {role: "assistant", text:
        controller.signal.aborted
          ? `La consulta superó los ${Math.round(limitMs / 1000)} segundos. No recibí una respuesta; puedes reintentar cuando el modelo tenga más recursos.`
          : "No pude conectar con GALANT. Revisa la conexión o vuelve a intentar; no se confirmó ningún cambio."}]);
      setError(err instanceof ApiError ? `Error de conexión o servidor (HTTP ${err.status}). Puedes reintentar la última consulta.` : "La consulta no se completó. Puedes reintentar.");
    } finally { window.clearTimeout(deadline); setBusy(false); }
  }

  async function rate(index: number, rating: "useful" | "incorrect", proposed?: string) {
    const line = history[index]; if (!line?.runId) return;
    setFeedbackBusy(true); setFeedbackNotice("");
    try {
      await change(`/galancito/runs/${line.runId}/feedback`, {rating, ...(proposed ? {correction: {
        title: "Corrección: " + (line.question || "Consulta").slice(0, 80), category: "Correcciones",
        kind: "correction", scope: "red_obras", content: proposed,
        phrases: line.question && line.question.length <= 180 ? [line.question] : [],
      }} : {})});
      setHistory(prev => prev.map((row, i) => i === index ? {...row, rated: true} : row));
      setFeedbackNotice(proposed ? "Corrección guardada como pendiente. Apruébala en Conocimientos." : "Evaluación guardada.");
    } catch { setFeedbackNotice("No se pudo guardar. Revisa que la corrección no incluya datos privados."); }
    finally { setFeedbackBusy(false); }
  }

  async function exportLine(question: string, kind: "pdf"|"xlsx"|"docx") {
    if (exporting) return;
    setExporting(true); setError("");
    try {
      const blob = await downloadInternalReport(question, kind);
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = href;
      link.download = "galant-informe-" + new Date().toISOString().slice(0,10) + "." + kind;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(href), 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No fue posible exportar este informe.");
    } finally { setExporting(false); }
  }

  function askExample(value: string) { setMessage(value); setOpen(true); }
  return <aside className={"galancito" + (expanded ? " is-expanded" : "")} aria-label="Asistente Galancito">
    {!open && <button className="galancito-trigger" type="button" onClick={() => setOpen(true)}
        aria-label="Abrir Galancito" title="Abrir Galancito, asistente de GALANT">
      <Bot size={22} /> <span>Galancito</span>
    </button>}
    {open && <section className="galancito-panel" role="dialog" aria-label="Galancito, asistente virtual" aria-modal="false">
      <header className="galancito-header">
        <div className="galancito-bot-icon"><Bot size={22}/></div>
        <div className="galancito-heading"><strong>Galancito</strong><small>Chat general de GALANT</small></div>
        <button className={"galancito-close galancito-settings-trigger" + (settingsOpen ? " selected" : "")}
          type="button" aria-expanded={settingsOpen} aria-controls="galancito-options"
          aria-label={settingsOpen ? "Ocultar opciones del chat" : "Mostrar opciones del chat"}
          title="Opciones y prueba de IA" onClick={() => setSettingsOpen(x => !x)}>
          <SlidersHorizontal size={17}/>
        </button>
        <button className="galancito-close" type="button" onClick={() => setExpanded(value => !value)}
          aria-label={expanded ? "Reducir chat" : "Expandir chat"} title={expanded ? "Reducir" : "Pantalla completa"}>
          {expanded ? <Minimize2 size={18}/> : <Maximize2 size={18}/>}
        </button>
        <button className="galancito-close" type="button" disabled={busy}
          onClick={() => { setHistory([]); setConversationId(null); setError(""); setLastFailed(""); }}
          title="Nueva conversación" aria-label="Nueva conversación"><RotateCcw size={16}/></button>
        <button className="galancito-close" type="button" onClick={() => setOpen(false)} aria-label="Cerrar Galancito"><X size={19}/></button>
      </header>
      <div className="galancito-history" ref={historyPane} onScroll={(e) => { const el = e.currentTarget; followTail.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }} role="log" aria-label="Conversación con Galancito" aria-live="polite">
        {!history.length && <div className="galancito-greeting">
          <MessageCircle size={24}/>
          <b>¡Hola! ¿Qué necesitas revisar?</b>
          <p>Pregúntame sobre GALANT, contratistas o seguimiento.</p>
          <div className="galancito-examples">{EXAMPLES.map(x =>
            <button type="button" key={x} onClick={() => askExample(x)}>{x}</button>)}</div>
        </div>}
        {history.map((entry,i) => <div key={i} className={"galancito-bubble " + entry.role}>
          <span>{entry.role === "assistant" ? "Galancito" : "Tú"}</span>
          <p>{entry.text}</p>
          {entry.role === "assistant" && entry.source && <small className="galancito-source">
            {({
              verified_local: "Datos comprobados de GALANT",
              verified_reasoning: "Análisis sobre datos comprobados",
              local_calculation: "Cálculo local exacto",
              ollama_2b: "Orientación de Qwen3.5 2B",
              ollama_4b: "Orientación de Qwen3.5 4B",
              external_api: "Análisis de API externa",
              public_web: "Búsqueda pública",
              local: "Respuesta directa",
              fallback: "Orientación básica sin modelo",
            } as Record<string,string>)[entry.source] || "Respuesta de Galancito"}
          </small>}
          {entry.reportable && entry.question && <details className="galancito-export">
            <summary><Download size={14}/> Exportar informe</summary>
            <div className="galancito-export-options">
              {(["pdf", "xlsx", "docx"] as const).map(kind => <button type="button" key={kind}
                disabled={exporting} onClick={() => void exportLine(entry.question!, kind)}>
                {kind.toUpperCase()}
              </button>)}
            </div>
          </details>}
          {entry.runId && <div className="galancito-feedback" aria-label="Evaluar respuesta">
            <button type="button" disabled={feedbackBusy || entry.rated} onClick={() => void rate(i, "useful")}>Útil</button>
            <button type="button" disabled={feedbackBusy || entry.rated} onClick={() => void rate(i, "incorrect")}>Incorrecta</button>

          </div>}
        </div>)}
        {feedbackNotice && <p role="status" className="galancito-feedback-notice">{feedbackNotice}</p>}
        {busy && <p className="galancito-thinking"><Sparkles size={14}/> Galancito está consultando y preparando la respuesta… </p>}

      </div>
      {settingsOpen && <div className="galancito-options" id="galancito-options" aria-label="Opciones de Galancito">
        <div className="galancito-options-head">
          {!status ? <Bot size={16} aria-hidden="true"/> : status.general_model_ready
            ? <CheckCircle2 size={16} aria-hidden="true"/>
            : <AlertCircle size={16} aria-hidden="true"/>}
          <strong>{!status ? "Consultando modelo…" : status.general_model_ready ? "Qwen 2B detectado" : "Modelo 2B pendiente de verificar"}</strong>
        </div>
        {status?.can_teach && <div className="galancito-health" role="group" aria-label="Diagnóstico real de Ollama">
          <span>Estado: {({
            running:"cargado", connected:"servicio conectado",
            unavailable:"sin conexión", not_configured:"no habilitado",
          } as const)[status.local_model_status ?? "not_configured"]}</span>
          <button type="button" onClick={() => void testModel()}
            disabled={busy || probing || !status.local_ai_available}>
            {probing ? "Comprobando…" : "Verificar Qwen 2B"}
          </button>
        </div>}
        {probeNotice && <p className="galancito-probe-notice" role="status">{probeNotice}</p>}
        {status?.complex_api_available && <p className="galancito-option-note">
          La API autorizada solo se usa para análisis públicos complejos.
        </p>}
        {status?.web_available && <label className="galancito-privacy">
          <input type="checkbox" checked={webConsent} disabled={busy}
            onChange={e => setWebConsent(e.target.checked)} />
          Autorizar búsqueda pública automática
        </label>}
        <p className="galancito-option-note">Galancito orienta y consulta datos autorizados; no modifica registros.</p>
        {status?.internal_available && <div className="galancito-memory">
        <label><input type="checkbox" checked={saveMemory} disabled={busy || memoryBusy}
          onChange={e=>{ setSaveMemory(e.target.checked); if(!e.target.checked) setConversationId(null); }} />
          Guardar conversación (30 días, sin consultas sensibles)
        </label>
        <button type="button" disabled={busy || memoryBusy}
          onClick={()=>{const next=!showSaved;setShowSaved(next);if(next) void loadSaved();}}>
          {showSaved ? "Ocultar historial" : "Conversaciones guardadas"}
        </button>
        {showSaved && <div className="galancito-memory-list">
          {!savedList.length && <small>No tienes conversaciones guardadas.</small>}
          {savedList.map(saved=><div key={saved.id} className="galancito-memory-entry">
            <button type="button" disabled={busy || memoryBusy} title="Abrir conversación"
              onClick={()=>void restoreSaved(saved.id)}>{saved.title}</button>
            <button type="button" disabled={busy || memoryBusy} aria-label={"Eliminar " + saved.title}
              onClick={()=>void eraseSaved(saved.id)}>Eliminar</button>
          </div>)}
        </div>}
      </div>}
      </div>}
      <form className="galancito-compose" onSubmit={(e) => void send(e)}>
        <div className="galancito-input-row">
          <input aria-label="Escribe tu pregunta a Galancito" value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Ej.: ¿Qué debo hacer primero?" maxLength={800}/>
          <button type="submit" disabled={busy || message.trim().length < 2} aria-label="Enviar pregunta"><Send size={18}/></button>
        </div>
        {error && <div role="alert" className="galancito-error">{error}
          {lastFailed && <button type="button" className="galancito-retry"
            onClick={() => { setMessage(lastFailed); setError(""); }}><RotateCcw size={14}/> Recuperar pregunta</button>}
        </div>}
        <div className="galancito-safety"><ShieldCheck size={13}/> Solo lectura <span aria-hidden="true">·</span> <span>{!status ? "Consultando modelo…" : status.general_model_ready ? "Qwen 2B detectado" : "Modelo pendiente de verificar"}</span></div>
      </form>
    </section>}
  </aside>;
}
