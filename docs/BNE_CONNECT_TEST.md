# GALANT BNE CONNECT — piloto funcional TEST
Manual BNE v1.1 diciembre 2026, capítulos 2–10 y 16–18.
## Activación
1. BNE Empresas, Credenciales y autorizaciones API, generar credenciales del ambiente TEST.
2. Configurar variables BNE_ENABLED=true, BNE_ORG_ID (UUID GALANT), BNE_COMPANY_ID (idEmpresario), BNE_CONSUMER_KEY y BNE_CONSUMER_SECRET en archivo privado del VPS; nunca subir claves a GitHub.
3. Ejecutar el proceso coordinado de migración y recreación de api con respaldo verificado. No cambiar la versión oficial ni desplegar desde esta rama.
4. Centro BNE → Probar conexión (admin). Solo una empresa configurada, TEST fijo. Seleccionar BNE desde Central de publicaciones, completar los catálogos reales y confirmar explícitamente el envío de prueba.
5. HTTP 201 implica pendiente de validación, no publicación real; revisar en BNE. Si resultado incierto o envío interrumpido, conciliar manualmente antes de cualquier nueva alta.
## Alcance
Canales independientes. Facebook conserva su flujo; ambos seleccionados preparan borrador BNE y abren la revisión Facebook. Reloj de 48 h corridas indicativo basado en creación/gestión de canal disponible; no garantiza escalamiento o notificaciones, ni es el plazo de validación BNE. Respeta permisos existentes de revisión (admin y supervisores de contratistas con permiso can_review_network). Sin cambios de notificaciones del requerimiento original.
Solo ofertas de empleo reales de la empresa configurada; no publicar licitaciones de subcontratos. No se descargan CV, adjuntos, ni se persisten candidatos. Consulta de candidatos paginada bajo demanda; contacto manual mediante teléfono/WhatsApp/correo. Pendientes: sincronización, CV y documentos, conciliación y cierre, perfil B/C, registro de contacto, SLA con auditoría de interacción completa y escalamiento, certificación BNE TEST, revisión de CI e infraestructura antes de producción.
