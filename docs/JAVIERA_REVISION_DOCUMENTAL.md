# Revisión documental de Javiera

La revisión abarca los diez tipos del catálogo, el centro de borradores, la vista previa A4 y los controles compartidos con la generación desde Excel. Las pruebas usan expedientes sintéticos. El libro maestro vigente, las revisiones publicadas, los expedientes reales y las condiciones de cada obra deben contrastarse dentro de la organización.

| Documento | Comprobación del sistema | Evidencia necesaria para revisar el contenido real |
| --- | --- | --- |
| Contrato de trabajo | Identidad, cargo en el editor, sueldo positivo, fechas y tope de jornada ordinaria por fecha | Estipulaciones del artículo 10 del Código del Trabajo, funciones, lugar, distribución de jornada, remuneración y forma de pago. Confirmar ingreso mínimo, proporcionalidad y régimen aplicable con antecedentes reales. |
| Anexo de traslado | Cargo y fecha efectiva con formato válido | Obra de destino, labores y acuerdo aplicable. Distinguir modificación convenida de los supuestos y límites del artículo 12. |
| Anexo de prórroga | El vencimiento propuesto debe ser posterior al actual | Contrato original, historial de renovaciones, circunstancias y límites del artículo 159 N.º 4. |
| Declaración jurada | Identidad del declarante, motivo y fecha | Facultades del representante y respaldo de los hechos, período y finalidad específicos. |
| Recepción de Reglamento Interno | Persona, fecha y versión del reglamento, incluida la versión guardada en fichas antiguas | Reglamento aplicable y vigente, entrega real y constancia. Revisar artículos 153 a 156 y normativa de higiene y seguridad según corresponda. |
| Entrega de EPP | Cargo, fecha y elementos y cantidades identificables | Selección según exposición y tarea, adecuación, capacitación y entrega efectiva. Revisar DS 594, artículos 53 y 54. |
| Información de Riesgos Laborales | Cargo y matriz aprobada para ese cargo en el flujo de vista previa | Riesgos reales del puesto y la obra, medidas, métodos, sustancias y oportunidad de información. Revisar DS 44, artículo 15. |
| Procedimiento de Trabajo Seguro | Matriz aprobada en la vista previa, cargo y actividad en el editor | Secuencia, controles y condiciones de detención para la tarea real. Validación por prevención de riesgos según el contexto de la obra. |
| Recepción de PTS | La versión se toma de la matriz aprobada del cargo en la vista previa | Procedimiento efectivamente entregado, revisión exacta y constancia del trabajador. |
| Inducción de prevención | Cargo, fecha y temario informado. El centro de edición conserva la protección del formato original. | Contenido y actividad efectivamente impartidos, asistentes y respaldo. Comparar su impresión con la plantilla autorizada. Revisar DS 44 según la actividad formativa. |

El validador de jornada comprueba el régimen ordinario general con los tramos de la Ley 21.561. Las excepciones, los sistemas especiales y el fondo de las cláusulas requieren revisión específica. Los borradores del centro de edición conservan su aviso de revisión y su condición de borrador.

Para completar fichas se pueden reutilizar datos de la empresa, persona, obra o una revisión aprobada cuando exista una correspondencia verificable. Las fechas de entrega, firmas, sueldos, declaraciones de hechos, riesgos y medidas de obra deben venir del responsable o de un registro autorizado. Una referencia por cargo se puede usar como material de revisión.

Referencias oficiales para el contraste final. La red de este entorno devolvió un bloqueo al consultar ambos organismos, por lo que esta matriz es una guía de revisión y queda pendiente confirmar texto consolidado, vigencia y aplicabilidad al expediente.

- [Código del Trabajo en LeyChile](https://www.bcn.cl/leychile/navegar?idNorma=207436)
- [Ley 21.561 en LeyChile](https://www.bcn.cl/leychile/navegar?idNorma=1191554)
- [DS 44 en LeyChile](https://www.bcn.cl/leychile/navegar?idNorma=1205298)
- [DS 594 en LeyChile](https://www.bcn.cl/leychile/navegar?idNorma=167766)
- [Dirección del Trabajo](https://www.dt.gob.cl/)

## Evidencia de ejecución

- Suite inicial `tests/test_javiera*.py` sobre la revisión de GitHub `e4d94e8`: 544 pruebas pasaron, 18 se omitieron y 154 subpruebas pasaron.
- Regresión después de los cambios: 91 pruebas pasaron. Incluye vistas previas nativas, editor HTML, Studio, reglas de jornada y la matriz sintética de los diez tipos documentales.
- Compilación de React/TypeScript y QA de Studio en Chromium aprobados con una base SQLite aislada. Se comprobó el PDF de PTS, la selección e identidad del expediente, el modo móvil y la protección de la inducción.
- Pendientes para aceptación documental: comparar el maestro autorizado, sus fórmulas y la impresión de cada página, validar expedientes por cargo y obra, y confirmar criterios laborales y preventivos vigentes.

## Verificación adicional de impresión y jornada

- En 140 pruebas de calidad, impresión, expediente y matrices sintéticas se verificaron la legibilidad de declaración y EPP, las medidas y firmas del IRL de varias páginas, los saltos de inducción y la correspondencia de IRL/PTS en los 25 cargos de prueba. El umbral de 7 puntos es un control de calidad de impresión del proyecto.
- En los diez ejemplos de la prueba de rendimiento coincidieron dimensiones, texto y representación visual de todas las páginas entre el cálculo completo y el limitado. Esta prueba comprueba que la optimización conserva el formato probado. La revisión con el maestro vigente y la prueba de impresión física siguen pendientes.
- Se reprodujo que una jornada de 44 horas pasaba si el contrato estaba fechado el 25 de abril de 2026 aunque el ingreso fuera el 27. La regla del régimen ordinario general usa ahora la fecha posterior entre ingreso y documento. La regresión comprueba que en ese caso 44 horas se rechazan y 42 se aceptan.
- La comprobación de sueldo en Javiera verifica un monto positivo, sin validar por sí sola el ingreso mínimo aplicable. Tampoco cuenta renovaciones previas para determinar si una prórroga corresponde ni certifica la entrega de documentos o la suficiencia del contenido preventivo. El contraste de fuentes oficiales volvió a quedar bloqueado por la red de Cloud.

## Diseño y usabilidad del editor

El flujo de edición muestra el contenido y sus pendientes. La cuadrícula de fórmulas se conserva en Administración avanzada. El diseñador de borradores abre en el documento seleccionado y muestra apartados obligatorios ausentes o vacíos. Las guías de revisión por documento dan contexto a la edición de texto sin cambiar cláusulas publicadas. Se aplicaron las pautas de W3C para [avisos junto al campo](https://www.w3.org/WAI/tutorials/forms/notifications/), [mensajes de estado](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) y [preferencia de movimiento reducido](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html).
