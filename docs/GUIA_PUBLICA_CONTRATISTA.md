# Guía pública para contratistas

URL prevista: https://galant.lat/contratista (también /contratista/).

La guía es estática, se sirve desde el frontend existente con una ruta Nginx específica y no invoca la API ni altera el inicio de sesión. Los datos guardados mediante localStorage son solamente los perfiles de trabajo elegidos, tareas marcadas y montos de presupuesto en el navegador del visitante. No solicita datos personales ni documentos. El porcentaje es autodeclarado; no representa una autorización de ingreso. Los precios son referencias fechadas al 23 de diciembre de 2026. Las fotos y el manual se atribuyen en la página.

Los cambios funcionales conservan la versión actual y la publicación se rige por AGENTS.md y docs/COORDINACION_PUBLICACIONES.md. Antes de cerrar la entrega, comprobar en producción que /contratista y /contratista/ muestran la guía sin sesión, que / sigue mostrando el acceso normal, y que GET /api/v1/health informa el SHA instalado.

Pruebas locales de lógica de interfaz realizadas con DOM simulado: perfil personal/empresa, solo/equipo, tareas condicionales, porcentajes, persistencia, totales, enlaces externos y reinicio. La comprobación visual en navegador real y la CI completa siguen pendientes.
