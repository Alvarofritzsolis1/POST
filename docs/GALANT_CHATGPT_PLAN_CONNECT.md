# GALANT · ChatGPT Plan Connect (diagnóstico experimental)

Base: main, frontend 20.9.54-rc1 al iniciar. No reserva de numeración; seguir AGENTS.md y coordinador. No fusionar ni desplegar este borrador.

## Bloqueo externo
GALANT es una aplicación remota; solicitar acceso mediante https://developers.openai.com/siwc/request-client-id y confirmar expresamente que el uso de inferencia para atención de terceros por Messenger está autorizado. No reutilizar tokens de sesiones web, cookies, credenciales de Codex ni contraseñas. La suscripción no garantiza acceso a Instant ni a conversaciones existentes. Confirmar ausencia de créditos de pago/recargas y límites en la cuenta antes de cualquier solicitud. No habilitar API de pago como fallback.

## Diagnóstico aislado
Node 20+, sin dependencias, sin conexión a la base ni a Messenger. Ejecutar pruebas: `node --test scripts/qa_chatgpt_plan_probe.test.mjs`. Tras aprobación y OAuth oficial, inyectar en entorno protegido el access token del usuario, scopes efectivamente otorgados y slug disponible: GALANT_SIWC_ACCESS_TOKEN, GALANT_SIWC_GRANTED_SCOPES, GALANT_SIWC_MODEL. GALANT_SIWC_APPROVED y GALANT_SIWC_NO_PAID_CREDITS deben ser true únicamente tras comprobación humana; no son evidencia de autorización por sí solos. Nunca introducir secretos en GitHub, terminal compartida, logs o navegador. Ejecutar `node scripts/qa_chatgpt_plan_probe.mjs`. La salida JSON no contiene tokens ni texto de contratistas. Prueba sintética con nonce, respuesta terminal completada, modelo devuelto, ID de respuesta, tiempo, fecha y fallback=false. Un fallo no se confunde con éxito ni con Qwen. No hay reintentos automáticos.

## Integración pendiente antes de activar
- Configuración IA existente: panel exclusivo ADMIN con estados: acceso pendiente, conectado sin permiso de inferencia, conectado sin verificar, verificado, cuota agotada, reconexión requerida, no disponible. Botón conectar/desconectar y prueba real; mostrar modelo, fecha, latencia y proveedor efectivo. Prueba separada sin fallback.
- OAuth aprobado: PKCE, state, callback permitido, validación ID token, scopes reales, almacenamiento cifrado servidor por cuenta/organización, refresh rotatorio y revocación; nunca exponer secretos. No implementar flujo comercial suponiendo que el flujo dinámico OSS está autorizado.
- Servicio aislado Node/TypeScript; integrar al proveedor de Galancito existente sin crear un flujo paralelo. Mantener Qwen actual y validar el uso permitido, minimización de datos, privacidad y roles antes de cualquier envío real. Feature flag desactivado por defecto; no modificar Javiera, INE, roles ni Messenger.
- Contabilidad: registrar origen real por mensaje, identificador, latencia, resultado; no simular límites ni declarar costo cero a partir de una respuesta. Detener solicitudes de ChatGPT al recibir límite/revocación; Qwen puede responder como respaldo identificado en panel interno. No publicar mensajes de prueba.
- Verificar CI, autorización real, prueba sintética real, prueba de degradación Qwen, roles, aislamiento, no cargos y prueba Messenger autorizada en QA. Solo después coordinador de publicación. No declarar producción al 100% por pasar pruebas simuladas.

Referencias: https://developers.openai.com/siwc/token-sharing-open-source ; https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference ; https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery .
