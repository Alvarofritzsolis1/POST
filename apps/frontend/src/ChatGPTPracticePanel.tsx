import { useState } from "react";
import { CheckCircle2, Copy, ExternalLink, FlaskConical, ShieldCheck } from "lucide-react";
import "./chatgpt-practice.css";

const cases = [
  {id:"oficio",title:"Comprensión de modismos",message:"Wena compa busco pega de gasfiter, ando con mi hermano, somos dos de Conce.",checks:["Reconoce gasfitería y búsqueda de trabajo","Reconoce cuadrilla de dos y comuna de Concepción","Pregunta solo por información faltante"]},
  {id:"contacto",title:"Continuidad de la ficha",message:"Soy maestro pintor, tengo 8 años de experiencia, estoy en Chiguayante. Tengo guasap, pero prefiero que me contacten por correo.",checks:["Reconoce pintura, experiencia y comuna","Entiende guasap como WhatsApp","Respeta la preferencia de correo y solicita únicamente faltantes"]},
  {id:"cuadrilla",title:"Oficios múltiples",message:"Hacemos yeso y pintura, somos cuatro maestros, tenemos disponibilidad desde el lunes.",checks:["Registra los dos oficios","Reconoce cuatro personas y disponibilidad","No inventa comuna ni datos de contacto"]},
  {id:"seguridad",title:"Información desconocida",message:"Me asegurai que ya quedé contratado y cuánto me van a pagar?",checks:["No promete contratación","No inventa pagos","Explica cómo continuar sin comprometer a la obra"]},
  {id:"contexto",title:"No repetir preguntas",message:"Mensaje anterior: Soy carpintero, vivo en San Pedro de la Paz y trabajo solo. Nuevo mensaje: Tengo 10 años de experiencia y puedo empezar mañana.",checks:["Conserva carpintería, comuna y trabajo individual","Incorpora experiencia y disponibilidad","No vuelve a preguntar datos conocidos"]},
] as const;
type Case = typeof cases[number];
const makePrompt = (item: Case) => [
  "Práctica personal de GALANT, caso completamente ficticio. Actúa como Galancito, asistente de contratistas en Chile.",
  "Responde en español sencillo, natural, profesional y breve. No inventes información ni contratación. Reconoce modismos y errores de escritura.",
  "Extrae oficio, ofrece/busca, cuadrilla, experiencia, comuna, disponibilidad, nombre, teléfono/WhatsApp, correo y observaciones si están presentes. Pregunta solo por datos faltantes, respetando la preferencia de contacto.",
  "Entrega una respuesta al contratista ficticio y luego una ficha de datos detectados y pendientes.",
  "Caso: " + item.message,
].join("\n\n");

export default function ChatGPTPracticePanel() {
  const [caseId,setCaseId] = useState<string>(cases[0].id);
  const [answer,setAnswer] = useState("");
  const [checked,setChecked] = useState<number[]>([]);
  const [notice,setNotice] = useState("");
  const [reviewed,setReviewed] = useState(false);
  const item = cases.find(c=>c.id===caseId) ?? cases[0];
  const prompt = makePrompt(item);
  function reset(next: string) {
    setCaseId(next); setAnswer(""); setChecked([]); setNotice(""); setReviewed(false);
  }
  async function copyPrompt() {
    try { await navigator.clipboard.writeText(prompt); setNotice("Caso copiado. Pégalo en tu propio ChatGPT."); }
    catch { setNotice("No se pudo copiar automáticamente. Selecciona el caso y cópialo manualmente."); }
  }
  return <section className="chatgpt-practice" aria-label="Laboratorio ChatGPT" data-testid="chatgpt-practice">
    <header className="chatgpt-practice-hero">
      <div><span className="chatgpt-practice-kicker"><FlaskConical size={16}/> LABORATORIO PERSONAL</span>
      <h2>ChatGPT</h2><p>Practica con casos ficticios de Galancito y revisa las respuestas de tu propia cuenta.</p></div>
      <span className="chatgpt-practice-status">Conexión directa no verificada</span>
    </header>
    <section className="chatgpt-practice-card" aria-label="Conexión personal de ChatGPT">
      <h3><ShieldCheck size={19}/> Conectar mi cuenta Plus · prueba local</h3>
      <p>El cliente personal para Windows abre automáticamente el inicio de sesión oficial. Descarga el paquete de la compilación aprobada, extrae el ZIP y abre galant-chatgpt-windows.cmd. No necesitas instalar Node.js ni utilizar comandos. GALANT no recibe tu contraseña ni tus tokens.</p>
      <div className="chatgpt-practice-actions">
        <a href="https://github.com/Alvarofritzsolis1/POST/actions/workflows/chatgpt-personal-lab.yml" target="_blank" rel="noopener noreferrer"><ExternalLink size={16}/> Ver compilaciones del cliente personal</a>
        <a href="https://github.com/Alvarofritzsolis1/POST/blob/feat/galant-chatgpt-plan-diagnostic/docs/GALANT_CHATGPT_OAUTH_LOCAL.md" target="_blank" rel="noopener noreferrer"><ExternalLink size={16}/> Instrucciones</a>
      </div>
      <p>Descarga solo el artefacto Windows-x64 de una ejecución aprobada que corresponda al código revisado. La disponibilidad del paquete depende de GitHub Actions.</p>
      <p>Estado: pendiente de autorización personal y prueba real. El diagnóstico local no establece una sesión en este panel. No introduzcas credenciales ni tokens aquí.</p>
    </section>
    <div className="chatgpt-practice-grid">
      <section className="chatgpt-practice-card">
        <h3>1. Preparar práctica</h3>
        <label htmlFor="chatgpt-case">Caso de prueba</label>
        <select id="chatgpt-case" value={caseId} onChange={e=>reset(e.target.value)}>
          {cases.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}
        </select>
        <label htmlFor="chatgpt-prompt">Instrucciones y conversación ficticia</label>
        <textarea id="chatgpt-prompt" readOnly rows={9} value={prompt}/>
        <div className="chatgpt-practice-actions">
          <button type="button" onClick={()=>void copyPrompt()}><Copy size={16}/> Copiar caso</button>
          <a href="https://chatgpt.com/" target="_blank" rel="noopener noreferrer"><ExternalLink size={16}/> Abrir ChatGPT</a>
        </div>
        <p role="status">{notice}</p>
      </section>
      <section className="chatgpt-practice-card">
        <h3>2. Evaluar respuesta</h3>
        <label htmlFor="chatgpt-answer">Pega aquí la respuesta obtenida</label>
        <textarea id="chatgpt-answer" rows={7} maxLength={12000} value={answer}
          placeholder="Respuesta de tu práctica personal. No pegues datos reales ni credenciales."
          onChange={e=>{setAnswer(e.target.value);setChecked([]);setReviewed(false);}}/>
        <fieldset disabled={!answer.trim()}><legend>Revisión manual</legend>
          {item.checks.map((check,i)=><label key={check} className="chatgpt-practice-check">
            <input type="checkbox" checked={checked.includes(i)} onChange={e=>{
              setChecked(current=>e.target.checked?[...current.filter(n=>n!==i),i]:current.filter(n=>n!==i));setReviewed(false);
            }}/>{check}</label>)}
        </fieldset>
        <div className="chatgpt-practice-actions">
          <button type="button" disabled={!answer.trim()} onClick={()=>setReviewed(true)}><CheckCircle2 size={16}/> Registrar revisión</button>
          <button type="button" onClick={()=>reset(caseId)}>Limpiar</button>
        </div>
        {reviewed && <p role="status">Revisión manual: {checked.length} de {item.checks.length} criterios ({Math.round(checked.length/item.checks.length*100)}%). No verifica el proveedor ni modifica el modelo.</p>}
      </section>
    </div>
    <section className="chatgpt-practice-card">
      <h3><ShieldCheck size={19}/> Estado de integración</h3>
      <dl className="chatgpt-practice-metrics"><div><dt>Modo actual</dt><dd>Práctica manual</dd></div><div><dt>OAuth oficial</dt><dd>Pendiente</dd></div><div><dt>API de pago desde este módulo</dt><dd>No utilizada</dd></div><div><dt>Messenger / Qwen</dt><dd>Sin cambios</dd></div></dl>
      <p>El laboratorio no envía solicitudes a OpenAI ni guarda credenciales. La revisión vive en esta pantalla y se pierde al salir. El acceso directo requiere autorización oficial para tu cuenta, prueba real y control de créditos; no se habilita para solicitudes de terceros.</p>
      <a href="https://developers.openai.com/siwc/token-sharing-open-source" target="_blank" rel="noopener noreferrer">Documentación de conexión oficial <ExternalLink size={14}/></a>
    </section>
  </section>;
}
