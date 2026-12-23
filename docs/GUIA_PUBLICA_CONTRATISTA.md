# Guía pública para contratistas

URL prevista: https://galant.lat/contratista (también /contratista/).

La guía es estática, se sirve desde el frontend existente con una ruta Nginx específica y no invoca la API ni altera el inicio de sesión. Los datos guardados mediante localStorage son solamente los perfiles de trabajo elegidos, tareas marcadas y montos de presupuesto en el navegador del visitante. No solicita datos personales ni documentos. El porcentaje es autodeclarado; no representa una autorización de ingreso. Los precios son referencias fechadas al 23 de diciembre de 2026. Las fotos y el manual se atribuyen en la página.

Los cambios funcionales conservan la versión actual y la publicación se rige por AGENTS.md y docs/COORDINACION_PUBLICACIONES.md. Antes de cerrar la entrega, comprobar en producción que /contratista y /contratista/ muestran la guía sin sesión, que / sigue mostrando el acceso normal, y que GET /api/v1/health informa el SHA instalado.

Pruebas locales de lógica de interfaz realizadas con DOM simulado: perfil personal/empresa, solo/equipo, tareas condicionales, porcentajes, persistencia, totales, enlaces externos y reinicio. La comprobación visual en navegador real y la CI completa siguen pendientes.

## Auditoría y mejoras de automatización

- Diagnóstico por RUT, equipo y domicilio; tarjeta dinámica de siguiente tarea con acceso a su enlace oficial.
- Casco Galilea animado (CSS, sin dependencia externa), con respeto a prefers-reduced-motion.
- Presupuesto parcial explícito, campos vacíos distintos de cero y referencias de un clic solo si el usuario las elige.
- Descarga de lista personal y copia JSON local versionada, importación validada y confirmada; fecha de revisión que exporta un calendario ICS, sin notificaciones automáticas de servidor.
- Al cambiar de perfil se invalidan las tareas que deben ser revisadas nuevamente; desmarcar una tarea retira la confirmación local de ingreso.
- La guía no realiza trámites ni verifica certificados por sí sola. Una futura entrega de carpeta, revisión documental y recordatorios centralizados debe usar el flujo autenticado de GALANT, permisos y consentimiento. Las automatizaciones de trámites oficiales requieren interfaces autorizadas, no credenciales del usuario.
- QA local: `node --test scripts/qa_guia_contratista.mjs` (3 pruebas de lógica sin dependencias) y simulación DOM de navegación, cambios de perfil, enlaces, totales, exportaciones y reinicio. El test nuevo se ejecuta manualmente; no se ha conectado al pipeline. Falta validación visual real y CI de este commit.
