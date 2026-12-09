# GALANT HYPER INTELLIGENCE MASTER — candidato no desplegable

Base: 2513db32a6f0e804ed9b84b5795b72879d7b0c58. Sin cambio del número oficial: el coordinador de releases lo asignará después de las pruebas. No fusionar este borrador ni desplegar en producción.

## Evidencia del VPS
6 vCPU / 11 GiB. Qwen3.5 2B Q4_K_M confirmado. Dos rondas, modelo caliente: 2 hilos 8.26 t/s, 3 hilos 11.115 t/s, 4 hilos 13.08 t/s. Tiempo medio 14.54 s frente a 9.195 s. Una consulta corta tardó 19.24 s en frío (14.02 s de carga) y 3.88 s caliente. Problema de proporcionalidad: 256 tokens sin respuesta; 512 incompleta; 1024 completó 585 tokens y 20 días en 72.95 s con 2 CPU. No generalizar un único ejemplo.

## Perfil candidato (no activar antes del gate)
```ini
GALANCITO_LOCAL_MODEL=qwen3.5:2b-q4_K_M
GALANCITO_OLLAMA_CPUS=4
GALANCITO_OLLAMA_MEM_LIMIT=5g
GALANCITO_NUM_THREAD=4
GALANCITO_NUM_CTX=4096
GALANCITO_KEEP_ALIVE=15m
GALANCITO_HYPER_POWER=true
GALANCITO_GENERAL_TOKENS=256
GALANCITO_REASONING_TOKENS=1024
GALANCITO_REASONING_TIMEOUT_SECONDS=150
```
Mantener 140 tokens para Messenger. 8192 contexto y 2048–4096 generación son experimentales, no habilitar hasta validar memoria, calidad y latencia. Alinear env del VPS y recrear servicios afectados con el flujo de despliegue existente; nunca imprimir el .env. Rollback: recuperar versión/config previa mediante procedimiento existente; no borrar volúmenes. El perfil se mantiene desactivado por defecto.

## Gate de aceptación (todos obligatorios)
- [ ] CI completa y pruebas de seguridad, frontend, backend y Messenger.
- [ ] Medir configuración efectiva y modelo real, frío/caliente, p50/p95, tokens/s, errores, carga, memoria y throttling con 4 hilos; comparar 3 y 5 solo en QA.
- [ ] Evaluar corpus de contratistas anonimizados, campos, lenguaje chileno, cálculo y datos de GALANT; no aceptar pérdida de exactitud.
- [ ] Contexto 4096/8192 y memoria bajo concurrencia, cero OOM; mantener reserva del host.
- [ ] Implementar coordinación de recursos de entrenamiento con inferencia sin Docker socket en la API; validar reanudación.
- [ ] Implementar cola durable/cancelación para análisis profundos y progreso real; no bloquear transacciones ni Messenger; streaming solo de contenido validado, nunca pensamiento privado.
- [ ] Cálculo determinista y verificación de datos autorizados, memoria contextual y aprendizaje con corpus independiente.
- [ ] Auditoría de polling, consultas PostgreSQL y navegador; estabilidad del layout (CLS < 0.1), scroll y rutas a 60 FPS como objetivo, no resultado.
- [ ] Comprobar CI de despliegue, secretos SSH, backup restaurable, migraciones, rollback, versión sincronizada y verificación post-deploy exacta.
- [ ] Autorizar merge únicamente después de que todas las evidencias estén adjuntas.

Esta primera implementación añade presupuesto interno opt-in, control de truncamiento, telemetría, plazos alineados, y scroll del chat contenido; no afirma completar coordinación, streaming ni los gates restantes.

## Segunda implementación
Cálculo exacto local para la forma explícita de proporcionalidad usada en la medición (no es un calculador general); HYPER no usa proveedores externos de inferencia; etiqueta de fuente; polling del chat de Red de Obras sin sondeos solapados y sin repetir marcas de lectura en estado estable; eliminar transición geométrica del sidebar y reservar scrollbar. Pendientes: validar navegador real y ampliar cálculo/verificación a casos autorizados.

## Messenger: Qwen exclusivo (requisito obligatorio)
Al habilitar HYPER o FACEBOOK_QWEN_ONLY, el worker convierte toda salida automática pendiente en un trabajo Qwen, bloquea proveedores externos y valida la autoría exacta del texto final (modelo real, tokens, fin stop, sin transformación a una plantilla). Las reglas Python solo orientan, validan y guardan datos; nunca sustituyen una salida automática. Si Qwen falla o no está autorizado, no se envía texto automático, se registra revisión humana. Las respuestas manuales y la negativa de consentimiento se respetan. El modo sigue desactivado en la versión antigua. Gate adicional: comprobar todos los puntos de envío (webhook, recuperación inbox, contacto, saludo, oficio, ubicación, pago, seguimiento, pausa y manual), 100% de respuestas automáticas entregadas con qwen_only_verified=true, medir por separado cobertura de respuesta, fallas y transferencias; no confundir proporción de autoría con cobertura. Validar latencia y no enviar una plantilla si falla el modelo.

El webhook y la recuperación de bandeja en modo exclusivo enrutan turnos elegibles a ai_pending antes de elegir una respuesta local. Se mantiene el límite de 30 respuestas/día, ventana Meta, autorización local y privacidad. Se añade prueba integrada sintética de saludo con Qwen disponible/no disponible. La prueba real del VPS y la cobertura integral de conversación siguen pendientes.

## Semántica principal en Qwen (modo exclusivo)
El webhook y la sincronización ya no extraen automáticamente campos profesionales con apply_messenger_message en modo exclusivo; la recuperación manual antigua no reinterpreta datos profesionales en ese modo. Se conserva captura de contacto voluntario y privacidad. El worker usa una decisión JSON de Qwen por turno: declaraciones con citas, intención, tema de pregunta y respuesta. No ejecuta la ruta de preguntas locales ni sustituye el borrador. Python conserva verificadores de evidencia/atribución, límites, permisos, deduplicación, almacenamiento y auditoría. Presupuesto estructurado experimental 512 tokens/75s. Las referencias existentes y guías aprobadas se entregan con alcance de tenant. Prueba sintética de ficha antes/después e inferencia única. Pendientes: corpus real amplio, campos no cubiertos por el esquema actual, casos de corrección/rechazo, recuperación histórica semántica, conocimientos completos por módulo con permisos, pruebas de calidad y latencia VPS. No declarar comprensión 100%.

Se elimina la ejecución de plantillas del webhook antes de encolar, incluso la selección de pregunta de contacto. Se recuperan borradores con el modo exclusivo aunque el flag contextual heredado esté apagado. Contexto profesional incluye si el nombre ya es conocido/rechazado, sin exportar el nombre guardado. Recuperación de referencias usa mensajes nuevos y pregunta previa cuando procede. Chat interno HYPER recibe rutas de navegación verificadas y filtradas por rol, sin ampliar permisos. Este catálogo no equivale a acceso a todo GALANT ni conocimiento completo; faltan herramientas y pruebas por módulo.

## Concurrencia: prioridad y recuperación acotada
Cuando Qwen está ocupado, Messenger conserva el trabajo en cola, con espera mínima de 3 segundos y límite de 180 segundos desde creación; un borrador rechazado tiene una reparación semántica adicional por Qwen, nunca Python. El chat interno HYPER cede ante mensajes automáticos recientes pendientes; no interrumpe una inferencia ya en curso. MAX POWER ya tiene admisión conservadora por tráfico Messenger; no se afirma preempción de entrenamiento activo. Pruebas sintéticas agregadas para la cola ocupada y el retraso de agrupación de mensajes. Se debe medir saturación real y tasas de recuperación antes de activar HYPER.

## Evaluación real del modo exclusivo
Se añade un corpus sintético independiente de 12 conversaciones y una ejecución real del perfil exclusivo en la evaluación contextual de GitHub, con Meta simulado y modelo verificado. El evaluador exige que todas las entregas correspondan a una inferencia Qwen validada, cero proveedores externos, cobertura de respuestas y exactitud de campos esperados. Casos de atención humana no requieren enviar una respuesta automatizada. La CI focalizada incluye los tres tests nuevos. El gate todavía no cubre VPS real, historial antiguo, todos los módulos, preempción ni corpus amplio del modo exclusivo. No confundir el holdout de la ruta heredada con validación HYPER.
