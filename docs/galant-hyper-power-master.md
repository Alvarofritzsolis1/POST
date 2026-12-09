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


## RC2 — comprensión chilena y evaluación por estrato (candidato)
- Qwen sigue siendo autor de intención, propuesta de ficha y respuesta. Se añade una guía compacta de modismos, negaciones, correcciones, preguntas y ambigüedad. No se corrige al usuario ni se reescribe el mensaje persistido.
- Normalización acotada de señales gramaticales para verificar evidencia literal en modo exclusivo; no se aplica similitud difusa a nombres, comunas, cifras u oficios. No se extrae una ficha si un fragmento quedó truncado. Las reglas no generan respuestas ni campos por sí solas.
- Doce conversaciones sintéticas nuevas (24 en total) con expectativas independientes y reporte por categoría. No son un corpus representativo ni prueba de calidad real hasta que CI ejecute Qwen. No usar este holdout como entrenamiento.
- No cambia el modelo, recursos del VPS, permisos, rutas de envío ni perfil por defecto. El límite de 512 tokens/75 s de Messenger se mantiene hasta medir calidad y latencia; no confundirlo con el presupuesto de chat interno.

### Matriz de alcance y gates pendientes
| Área | Candidato / siguiente gate |
|---|---|
| Lenguaje informal y errores | Guía y verificador RC2; ampliar con datos reales anonimizados y revisar falsos positivos/negativos. |
| Negación, terceros, incertidumbre, corrección | Casos de regresión; falta retractación explícita segura de campos, conflictos entre mensajes y recuperación histórica. |
| Memoria | Ficha e historial existentes; falta recuperación híbrida por tenant, procedencia y antigüedad de hechos, borrado/retención y prueba de no contaminación. |
| Razonamiento | Perfil RC1; medir adaptación por complejidad, 4096/8192 contexto y 512/1024/2048 tokens, con cálculo exacto autorizado. |
| Herramientas internas | Catálogo de navegación RC1; falta cobertura por módulo, consultas autorizadas y pruebas de aislamiento multiempresa. |
| Aprendizaje | No entrenar con holdout. Corpus versionado, revisión humana, comparación independiente; LoRA/QLoRA CPU solo si benchmark aislado demuestra viabilidad. No cambiar pesos en producción automáticamente. |
| Rendimiento | 4 CPU/hilos como candidato, 5 GiB límite y 15 min residencia; medir frío/caliente, cola, p95, RAM, throttling y carga concurrente. No aumentar costo. |
| Concurrencia y UI | Prioridad de admisión RC1; faltan preempción cooperativa de práctica, cancelación durable, streaming validado, medición navegador/CLS y DB. |
| Seguridad y despliegue | Cero filtraciones y envíos no autorizados en pruebas, autoría Qwen en toda entrega automática, CI exacta verde, backup/rollback y aprobación antes de merge. |

Metas de evaluación propuestas (no resultados): cero atribuciones de terceros/negaciones a ficha en casos críticos; 100% de autoría Qwen en entregas automáticas; cobertura de respuesta y exactitud por campo y estrato informadas por separado; >=95% de exactitud en corpus independiente suficientemente amplio, sin regresiones críticas; p95 caliente de consultas breves <=10 s como objetivo sujeto a VPS; cero OOM bajo concurrencia. No activar RC2 por defecto ni fusionar este borrador hasta cerrar todos los gates. La investigación profunda final no estuvo disponible al elaborar este incremento; contrastar su informe antes de cerrar el alcance.

## RC2.1 — recuperación limitada y contexto íntegro (incremento 1)
El informe profundo ya disponible recomienda escalado por truncamiento, separación Qwen/validadores, memoria con procedencia, herramientas autorizadas y aceptación del head exacto. Esta entrega implementa una parte concreta: Messenger exclusivo pasa de 512 tokens / 75 s a 1024 / 95 s únicamente en la reparación persistida (una sola), si la salida fue rechazada, su esquema inválido tras una inferencia verificada o el modelo real terminó por length. No activa thinking en Messenger, no amplía contexto RAM ni cambia proveedores. Se mantiene backoff y límite de admisión a reintentos de 180 s (no es un deadline total de entrega). Se explicita selección de timeout del chat interno. Se rechazan propuestas sin respaldo antes de enviar y se registran códigos de validación sin texto personal. Si un turno excede el máximo de mensajes o ventana de consulta, se marca incompleto y se bloquea persistencia; no se reutilizan los fragmentos omitidos como historial antiguo. Se evita ejecutar plantillas previas para trabajos pendientes en modo exclusivo y se añade filtro de organización al recuperar oficios. La palabra ahora sola deja de ser permiso general para sobrescribir. No es aún un historial append-only ni retractación completa; faltan pruebas de corrección por campo, memoria integral, herramientas, cancelación, streaming y aceptación en VPS. Pruebas unitarias/sintéticas agregadas; no confundir con resultados ejecutados.

## RC2.2 — memoria persistente acotada y catálogo (incremento)
HYPER conserva hasta 48 entradas (24 intercambios) por conversación interna opt-in, frente a 16, sin aumentar los 30 días de caducidad tras actividad ni habilitar memoria entre usuarios o chats. Recupera hasta dos preguntas antiguas relevantes y las cuatro recientes; nunca usa respuestas del asistente como hechos. Se conserva autorización por propietario/organización y eliminación. Catálogo de las 16 secciones principales de App.tsx, orientación por rol y contexto priorizado por consulta. Consulta de solo lectura nueva: trabajadores distintos con asignación activa actual, filtrada por organización/obra y administración. No equivale a asistencia, contrato vigente ni consulta histórica. Catálogo no implica herramientas completas por módulo. Pendientes: memoria histórica integral de Messenger, persistencia de hechos versionados, consulta autorizada específica de cada módulo, pruebas de aislamiento y carga real. Tests agregados, todavía no ejecutados.

### RC2.2 — retractación explícita de oficios y procedencia
Qwen puede proponer trade_remove únicamente en modo exclusivo. El servidor valida negación propia literal, oficio reconocido y ausencia de preguntas; descarta contradicciones, protege ediciones manuales y eventos posteriores, y utiliza el historial existente de oficios y trazas sin borrar filas. Si se retira el oficio principal automático, se actualiza con el oficio activo restante o se deja vacío. Las correcciones de otros campos conservan la política de RC2.1; todavía falta implementar retractación general de disponibilidad, comuna, experiencia y cuadrilla con reglas específicas. El contexto informa campos protegidos y fechas de declaración de algunos datos profesionales; no se incorporan teléfonos/correos ni IDs de mensajes al prompt. El histórico de Messenger completo, caducidad por dato y evaluación real siguen pendientes. Se añaden pruebas sintéticas de negación, tercero, pregunta y protección manual. No desplegar hasta CI exacta y pruebas VPS.

## RC2.3 — contexto sin presuposiciones
Modo exclusivo: mapa explícito de campos conocidos, desconocidos, ambiguos, antiguos, manuales y rechazados, priorizado antes de referencias. Prompt compacto que conserva las reglas esenciales sin depender de instrucciones truncadas. Qwen decide intención, pregunta o ausencia de pregunta; validación independiente rechaza referencias explícitas a la misma comuna/cuadrilla sin base, presuposiciones de empleo/servicios en frases cubiertas y afirmaciones de escritura ya realizada. No se reemplaza la respuesta por Python. Disponibilidad de siete días o relativa de fecha anterior se marca antigua como política conservadora candidata; no elimina datos. Se añaden 4 conversaciones sintéticas de regresión (28 acumuladas), tercer bloque de CI real, y pruebas unitarias. Las reglas son deliberadamente acotadas y no prueban cobertura semántica universal. Pendientes: retractaciones de todos los campos, recuperación histórica completa Messenger, herramientas de datos de todos los módulos, pruebas reales de calidad/latencia y gates. No fusionar ni desplegar hasta validar el head exacto.

## RC2.4 — recuperación histórica y herramientas adicionales
Se amplía la ventana de búsqueda de registros Messenger a 180 mensajes existentes, filtrados por organización y contacto; el turno nuevo mantiene su límite separado de 60 y controles de truncamiento. Hasta dos recuerdos pertinentes, únicamente mensajes anteriores del autor, redacción de contactos, sin reutilizar como evidencia nueva ni guardar una copia. La ficha actual tiene prioridad sobre recuerdos opcionales. No es memoria ilimitada ni entrenamiento. Herramientas de agregados verificables de asistencia, cotizaciones, filas INE, expedientes JAVIERA, tareas administrativas e importaciones (por organización, no por obra), exclusivamente administración, sin exponer filas personales ni ejecutar SQL generado por el modelo. Se explicitan límites de los conteos. No son todas las consultas de los 16 módulos. Se añaden pruebas; no se ejecutaron aún.

### RC2.4 — retractaciones profesionales y aprendizaje auditado
Se permite que Qwen proponga retirar nueve grupos de información profesional mediante pares campo/cita completa, con validación de expresiones explícitas acotadas, protección de datos manuales y posteriores, rechazo de conflictos y trazas. No se borra nombre, teléfonos, correo, documentos ni datos personales por este mecanismo. Se conserva la fila de contacto, no se entrena con mensajes. El plan de aprendizaje humano ahora informa rechazos técnicos del flujo exclusivo (hasta 1000 ejecuciones recientes por organización); no son calificaciones de inteligencia ni casos únicos. Se bloquea reproducir un caso exclusivo como ensayo libre de texto si la traza lo identifica como estructurado, pues no reproduce sus validadores. Las guías aprobadas no se recortan por mitad en modo exclusivo. Pendientes: ensayo estructurado A/B con ficha histórica verificable y holdout independiente, retractaciones naturales más amplias y privacidad, herramientas restantes y evaluación real. No se cambian pesos ni se promueve una política automáticamente.

Se agrega el caso exacto de cambio de pintura a carpintería sin coma ni puntuación. Dos nuevas conversaciones reservadas, 30 casos exclusivos acumulados; una comprueba retirar disponibilidad y otra cambiar realmente el oficio persistido, no solo evitar preguntas incorrectas. Se conserva el enrutamiento heredado cuando HYPER está deshabilitado. Las pruebas no se han ejecutado localmente.

## RC2.5 — búsqueda histórica y evaluación de coaching de extremo a extremo
Se añade búsqueda léxica de mensajes anteriores a los 180 recientes: sólo mismo contacto y organización, tras comprobar frontera de respuesta entregada, cuatro términos como máximo y 40 candidatos, dos recuerdos como máximo en el contexto. No incorpora hechos nuevos ni garantiza búsqueda exhaustiva o indexación óptima. Se preservan líneas completas del contexto en el prompt estructurado. Se incorpora ensayo A/B aislado con el mismo webhook, trabajador, validadores, persistencia sintética y Qwen real de la ruta exclusiva: seis casos reservados distintos del corpus principal, política controlada, comparación por comprobación, hash de política/corpus, cero regresiones y ninguna promoción automática. Se ejecuta en CI en un bloque dedicado. No reproduce exactamente chats reales ni autoriza entrenamiento de pesos; el A/B con casos reales revisados y snapshot histórico aún requiere diseño de privacidad y revisión. Las pruebas están añadidas, no se afirma que pasaron.
