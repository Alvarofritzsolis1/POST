import { useState } from "react";

export default function VercelDiagnostic() {
  const [state, setState] = useState<"idle" | "checking" | "ok" | "error">("idle");
  async function check() {
    setState("checking");
    try {
      const response = await fetch("/api/galant-connectivity", {
        method: "GET", credentials: "omit", cache: "no-store", redirect: "error",
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) throw new Error("API unavailable");
      const body = await response.json();
      setState(body.status === "ok" && body.mode === "read-only" ? "ok" : "error");
    } catch { setState("error"); }
  }
  return <main style={{maxWidth:640,margin:"10vh auto",padding:24,fontFamily:"system-ui",lineHeight:1.6}}>
    <p style={{fontWeight:700,color:"#166534"}}>GALANT · LABORATORIO VERCEL</p>
    <h1>Diagnóstico de conexión con Contabo</h1>
    <p>Entorno de prueba. No permite iniciar sesión, consultar expedientes ni enviar datos reales.</p>
    <button type="button" disabled={state === "checking"} onClick={check} style={{padding:"12px 20px",borderRadius:8,border:"none",background:"#166534",color:"white",fontWeight:600}}>{state === "checking" ? "Comprobando…" : "Comprobar conexión"}</button>
    <p role="status" aria-live="polite">{state === "ok" ? "Conexión de solo lectura confirmada: la API respondió correctamente." : state === "error" ? "No se pudo confirmar la conexión. No se enviaron credenciales ni documentos." : state === "checking" ? "Consultando exclusivamente el estado público de la API." : "Pendiente de comprobación."}</p>
    <p>Los módulos operativos permanecen deshabilitados hasta disponer de un backend QA aislado.</p>
  </main>;
}
