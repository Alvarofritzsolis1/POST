# Continuidad de Messenger en chileno informal

## Fallo reproducido

En el commit `faf407eeac173b5610bc43a68c2cf4d0a70fa4b0`, con el modelo sin autorización para el contacto, `Hola amigo` no era un saludo reconocido. Al no obtener una respuesta local, el webhook activaba la pausa y la revisión humana sin crear una respuesta. La pregunta siguiente quedaba bloqueada. El test de conversación completa falla contra esa versión precisamente porque el contacto ya está pausado después del saludo.

La frase `Aun nesecitan contratista de pintura` tampoco se reconocía como consulta por una convocatoria. Además, el botón de reanudación anterior solo limpiaba las banderas: no retomaba un turno pendiente. La exportación no permitía comprobar el modo Qwen exclusivo ni el consentimiento del contacto.

Esto reproduce una causa compatible con el diagnóstico; el archivo original no conserva el momento ni el autor de cada cambio de pausa y no permite reconstruir toda la operación histórica.

## Comportamiento nuevo

- Reconocer saludos coloquiales y preguntas de convocatoria con errores de ortografía. Los alias de preguntas (`q`, `pa`, `aonde`, `kmo`) se usan para enrutar; no cambian el consentimiento ni las citas originales de la ficha.
- Guardar pintura como tema del aviso consultado. Confirmar que la persona ofrece ese oficio antes de incorporarlo como especialidad propia.
- En el flujo normal, una duda simple, un `no cacho` o un mensaje incompleto recibe una aclaración breve; no se deriva automáticamente por no coincidir con una regla.
- Si falla una generación en el flujo normal, enviar una aclaración acotada y conservar el error en la traza. No atribuir la respuesta de recuperación al modelo.
- Si falta información sobre un pago, decir que no está confirmado y pedir identificar la obra. Solo una referencia aprobada permite afirmar condiciones reales.
- Usar el mismo mecanismo en webhook, recuperación de inbox y worker. El modelo recibe además orientación explícita de tuteo chileno informal y respetuoso, sin caricaturizar modismos.
- Reanudar mediante un endpoint administrativo que recupera declaraciones antiguas respetando campos manuales, limpia ambas banderas y retoma una consulta pendiente una vez. No repite respuestas enviadas, en curso o inciertas; no reabre la ventana de 24 horas ni inventa consentimiento.
- Mostrar el bloqueo de autorización de Qwen exclusivo y exportar los indicadores de modo y consentimiento que faltaban.
- En Qwen exclusivo, orientar el reintento hacia una disponibilidad explícita y rechazar respuestas que omitan el retiro explícito de un dato conocido. El modelo sigue seleccionando las citas; se mantienen la evidencia literal, los campos manuales y las verificaciones previas al envío.

## Casos de regresión

`test_messenger_continuity.py` incluye 12 conversaciones de seis turnos (72 mensajes), el caso original con confirmación de oficio y comuna, reanudación repetida, respuestas humanas y entregas inciertas, ventana vencida, rechazo de IA, aislamiento por organización, recuperación de ficha, caída del modelo e importación de inbox. Ejemplos del corpus:

| Familia | Mensajes |
| --- | --- |
| Saludos | Hola amigo, wena compa, wenas jefe, wena cabros |
| Convocatorias | Aun nesecitan contratista de pintura, buscan electricistas |
| Consultas cortas | hay pega pa pintor, info porfa, me ayudas xfa |
| Aclaraciones | no cacho, no entendi, no cacho cuantos, ya te dije |
| Continuaciones | sipo, dale, oka, me tinca, 👍, 💪 |
| Pago y lugar | cuanto pagan el metro, y a trato, aonde queda la pega |
| Dificultad digital | no se usar facebook, no tengo enlace, no me acuerdo |

Las pruebas usan datos y envíos sintéticos. No prueban disponibilidad ni latencia de Ollama o permisos de Meta en el VPS real.

## Activación en el VPS

La corrección necesita desplegarse siguiendo `COORDINACION_PUBLICACIONES.md`. El cambio no edita `.env.preview` ni concede autorizaciones.

Para atender con modelo local y respuesta de continuidad, usar el flujo normal (`FACEBOOK_QWEN_ONLY=false` y `GALANCITO_HYPER_POWER=false`), con Messenger y Ollama habilitados. El procesamiento local para contactos nuevos requiere `FACEBOOK_LOCAL_PROCESSING_AUTHORIZED=true` en la configuración privada correspondiente; recrear API, worker y facebook-publisher para aplicar el entorno. El instalador existente `scripts/setup-galancito-local.py` administra esta configuración con respaldo.

El modo Qwen exclusivo conserva su contrato: solo envía texto validado de Qwen y no sustituye sus fallos por plantillas. Esta corrección informa su bloqueo en lugar de fingir que quedó reactivado. Para la continuidad aun si falla el modelo, corresponde el flujo normal.

Tras desplegar, verificar el SHA servido, probar desde una cuenta externa de Meta y reanudar el contacto. Si ya recibió una respuesta manual, Galancito esperará el siguiente mensaje; no repetirá esa respuesta.
