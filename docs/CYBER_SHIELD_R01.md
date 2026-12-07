# CYBER SHIELD — R01 (candidata funcional, no publicación)
Base inventariada: db41e585520452086d1d5ded04ddc99821169292. Árbol: 765 archivos Git, 21 directorios. El inventario no equivale a revisión de contenido.
Estado: NO APTO PARA PRODUCCIÓN hasta verificar CI completa y auditoría pendiente.
No se modifica la numeración centralizada ni se autoriza despliegue.

## Alcance de R01
- Control de intentos de acceso con memoria acotada, reserva sincronizada y caducidad.
- Validación estricta de atributos de sesión emitidos y rechazo de configuración débil.
- Protección contra framing coherente en nginx.
- Cinco pruebas unitarias nuevas, ejecución pendiente de CI.
- El limitador es local al proceso, no distribuido; el límite global puede afectar disponibilidad si se alcanza. Verificar proxy confiable y diseñar protección distribuida por identidad/origen antes de producción.
- No se incluyen evidencias detalladas de vulnerabilidades pendientes en este repositorio público.

## Puertas obligatorias antes de publicación
1. Revisar todos los archivos y endpoints con evidencia, incluidos permisos por organización y obra.
2. Escanear secretos del historial y dependencias, imágenes, workflows; conservar resultados sensibles en canal privado.
3. Auditar VPS por acceso autorizado, puertos efectivos, firewall, SSH, TLS, Docker, servicios IA, PostgreSQL y respaldos. No aplicar cambios remotos sin reversión.
4. Comprobar configuración efectiva de cookies HTTPS, autorización, MFA administrativa y protección de ramas y entorno.
5. Auditar webhooks, datos de entrenamiento, archivos y APIs de terceros.
6. Ejecutar pruebas funcionales y de seguridad, revisar hallazgos independientemente.
7. Confirmar procedimiento de publicación centralizado y aprobación explícita.

## Seguimiento
- Inventario de árbol: obtenido. Cobertura de revisión integral: no calculada.
- Pruebas nuevas: escritas, no verificadas en este commit todavía.
- VPS, datos reales y despliegues: no accedidos ni modificados.

## R02 — controles de autorización y recuperación de cuentas
- Se amplía la cobertura de permisos configurables en operaciones de candidatos y directorio, preservando las políticas de cada endpoint.
- Recuperación y establecimiento de contraseña reutilizan el limitador sincronizado con capacidad acotada y separación por propósito.
- Cuatro pruebas adicionales propuestas; CI y prueba integral de autorización por obra pendientes.
- No se considera terminada la revisión de APIs ni se autoriza producción.

## R03–R07 — protección transversal (candidata)
- Rutas privadas: verificación de pertenencia a directorio de organización; descargas de adjuntos y OCR revisadas. Requiere comprobar compatibilidad con rutas históricas y montajes.
- Validación HTTP: errores con estructura sin valores originales; límites de campos de acceso. Validar compatibilidad de mensajes de frontend.
- Webhooks: límite aplicado durante recepción antes de acumular el cuerpo; se conserva la comprobación de firma.
- Contexto Docker: excluir material privado local adicional. Restauración: rechazar miembros duplicados y archivos especiales.
- Script de inventario local sin cambios ni secretos, todavía no ejecutado en VPS.
- PostgreSQL: revisión de configuración declarada y rol inicial; separación real de propietario/migración/aplicación y privilegios efectivos pendientes de ensayo en copia aislada.
- Cinco nuevas pruebas unitarias propuestas; CI completa, integraciones y auditoría remota pendientes.

## R08 — dependencias, respuestas IA y protección de registros
- Nuevo control de dependencias separado y bloqueante: npm alta/crítica y pip cualquier aviso conocido. Fallos de herramienta no se tratan como éxito. No publica informes detallados en el nuevo workflow.
- Las respuestas JSON de proveedores se limitan estrictamente y se rechazan formatos incompletos; el buscador valida estructura y enlaces antes de devolver resultados.
- SQLAlchemy oculta parámetros de consultas en excepciones. No sustituye auditoría de logs ni separación de roles DB.
- Cinco pruebas nuevas propuestas; comprobación CI pendiente. El workflow debe configurarse como requisito de rama y del proceso de publicación después de validar compatibilidad.
- La visibilidad, reglas de rama, credenciales, estado de firewall y privilegios productivos no se modificaron.

## R09 — corrección de dependencia y puerta de publicación
- Se actualizan los tres manifiestos de cryptography (API, entrenamiento CPU y GPU) a 51.0.1; la compatibilidad debe comprobarse con CI y entornos opcionales.
- La puerta estricta se integra en CI reutilizable, que ya es requisito de despliegue automático/manual. El workflow puede ejecutarse manualmente y no despliega.
- Se diferencia el fallo del escáner de un informe válido con avisos sin publicar detalles sensibles.
- Dos pruebas de compatibilidad con cifrado y firma de datos sintéticos. Pendientes de ejecución.
- No se modifican ramas protegidas, credenciales ni VPS. No fusionar hasta completar la revisión y pruebas.

## MASTER — candidate
See docs/CYBER_SHIELD_MASTER.md for implemented controls and explicit release blockers.
