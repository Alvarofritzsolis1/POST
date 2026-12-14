import React from "react"
import {createRoot} from "react-dom/client"
import App from "./App"
import VercelDiagnostic from "./VercelDiagnostic"
import "./styles.css"
import "./premium.css"
import "./operations.css"
import "./platform.css"
import "./v91.css"
import "./ux-2026.css"
import "./v15-premium.css"
import "./signature-login.css"
import "./galant-premium-motion.css"
import "./galant-human-motion.css"
import "./galant-sidebar-auto.css"

// Respaldo si el proxy exterior sustituye el Host antes de llegar a Caddy.
if (window.location.hostname === "www.galant.lat") {
  const {pathname, search, hash} = window.location
  window.location.replace("https://galant.lat" + pathname + search + hash)
} else {
  window.scrollTo({top:0,left:0,behavior:"instant"})
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>{import.meta.env.MODE === "vercel-diagnostic" || window.location.hostname.endsWith(".vercel.app") ? <VercelDiagnostic/> : <App/>}</React.StrictMode>
  )
}
