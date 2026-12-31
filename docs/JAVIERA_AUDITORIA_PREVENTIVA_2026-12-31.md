# Auditoría preventiva Javiera — candidato, NO PUBLICAR

## Alcance
Partimos del catálogo exportado de usuario (27 denominaciones, 25 cargos,
135 celdas, 338 filas de IRL; 288 repeticiones exactas adicionales; 8 celdas
vacías, varias de fuentes históricas). No se incorpora a Git el export
privado ni sus tokens. El catálogo de origen y PDFs emitidos se conservan.

- Propuestas diferenciadas para 25 perfiles y 25 puestos (100 campos).
- 126 filas IRL específicas y 75 de revisión común justificadas (201 en total).
- 25 matrices PTS de 17 apartados, sin reemplazar automáticamente la
  biblioteca existente de 53 actividades PTS (cada una requiere nueva auditoría).
- 100 propuestas editables de IRL, PTS, perfiles y puestos; siempre borrador.
- Los alias históricos se separan de los cargos seleccionables en el editor;
  se conserva su identidad de origen, en especial PAISAJISMO (REVISAR HDS)
  y HOJALATERIA (ALIAS). ELETRICO se muestra con nombre normalizado sin
  reescribir IDs y revisiones existentes.
- Detección de plantillas clonadas, filas repetidas, contenido incompatible,
  fajas obligatorias, texto de relleno químico, clasificación agrupada H280,
  PTS con tareas/lugares duplicados y referencias HDS no acreditadas.
- Las comprobaciones automáticas son heurísticas: la ausencia de alertas no
  equivale a una evaluación de riesgos ni una aprobación técnica.
- Se añade el bloqueo de emisión IRL de patrones conocidos y referencias
  químicas iniciales/generales; revisar flujos antiguos en CI y en navegador.
  No borrar ni retocar PDF históricos.
- No se ha añadido el inventario real, HDS, contenido de emergencia,
  instalaciones o controles de una obra porque no se suministraron evidencias.

## Referencias consultadas
- DS 44 arts. 7 y 15: https://www.bcn.cl/leychile/navegar?idNorma=1205298
- DS 594: https://www.bcn.cl/leychile/navegar?idNorma=167766
- DS 57, arts. 270–273, 277–278: https://www.bcn.cl/leychile/navegar?idNorma=1155752
- DT, manipulación manual de cargas: https://www.dt.gob.cl/portal/1628/w3-article-99188.html
- ISP, uso de faja lumbar: https://www.ispch.cl/sites/default/files/NotaTecnicaFajaLumbar.pdf

## Bloqueos de liberación (todos obligatorios)
- [ ] Verificar los productos por frente, fabricante, fecha/versión y documento HDS real;
      o evidencia de ausencia de sustancias aplicables. No aprobar por confirmación genérica.
- [ ] Contrastar las 25 matrices con MIPER real, tareas, equipos, exposiciones, entorno,
      controles críticos, medidas de emergencia, riesgos ergonómicos y psicosociales
      de la empresa. Separar condiciones especiales; no fabricar datos.
- [ ] Confirmar alias y alcance de cada cargo y comprobar DB privada: las revisiones
      aprobadas anteriores pueden contener fallas; generar borradores sin alterar históricos.
- [ ] Revisar en profundidad cada uno de los 53 PTS independientes frente a MIPER,
      verificar referencias cruzadas con IRL propuesta y selección real de actividad.
- [ ] Confirmar HDS, medidas profesionales y campos normativos DS 44/594/57.
- [ ] Resolver trazabilidad estructurada de HDS y prueba de evidencia por producto
      (la mera presencia de una referencia textual no acredita una ficha).
- [ ] Probar endpoints de edición, publicación/piloto, aislamiento org, IRL emisión,
      previas, contratos, lotes, impresión real en Chromium y PDF de todos los cargos;
      revisar cada página visualmente, verificar 11 formatos y regresiones.
- [ ] Confirmar toda CI en verde, cero hallazgos críticos/altos y ningún marcador pendiente.
- [ ] Aprobación de liberación sobre commit específico. Sin lo anterior: NO MERGE,
      NO cambio de versión, NO despliegue, NO afirmación de cumplimiento 100%.

La revisión técnica no sustituye obligaciones de la empleadora ni la
evaluación y autorización de actividades de riesgo. La decisión de liberar
requiere evidencia real, no solo estructura o palabras más extensas.

## Segunda revisión — PR #311 (sin liberación)

- Identidad centralizada: equivalencias por nomenclatura explícita, sin similitud difusa.
  Se conservan los 25 cargos activos; se excluyen dos etiquetas históricas del
  catálogo activo. No se elimina historial ni se heredan HDS de esos alias.
  Si existen distintas grafías en revisiones privadas, el editor muestra el
  conflicto para revisión. No se ha ejecutado migración de datos en producción.
- 25 perfiles con ámbito y límites profesionales diferenciados; 25 puestos con
  condiciones y equipos específicos. Se ofrecen también borradores cuando falta
  una referencia, sin sobrescribir revisiones vigentes.
- IRL: 273 filas propuestas, 181 firmas de contenido distintas. Las 92
  repeticiones corresponden al conjunto común de revisión (75 instancias) y UV
  solar condicional (21 instancias); no son los 288 duplicados de la fuente.
  Los bloques comunes se definen una sola vez y se aplican en la documentación
  solo cuando corresponda. Se agregaron filas específicas de exposición y
  verificación; todavía hay riesgos agrupados que requieren evaluación de obra.
  El flujo guiado usa la propuesta por oficio cuando no existe revisión privada
  superpuesta, conservando referencias de origen.
- 25 PTS de matriz: tareas y subespecialidades diferenciadas; secuencia,
  criterios de liberación, suspensión y cierre. 53 PTS nativos: cada actividad
  contiene sus propios criterios de aceptación, bloqueo y evidencia de cierre.
  La actividad seleccionada no queda sustituida por la mera matriz general.
- HDS: exige metadatos de evidencia por producto (producto, fabricante,
  revisión, identificador/referencia de la ficha) o acta documentada de no
  utilización, con fecha, responsable y frente. Se rechaza texto genérico.
  La validación de formato no acredita autenticidad, totalidad del inventario
  ni pertinencia de la ficha. No hay inventario real ni HDS aportadas.
- Pruebas locales de la biblioteca de propuestas: 10/10, incluidas las 100
  matrices propuestas y los 53 perfiles nativos con checks únicos, sintaxis
  compilada. La CI del commit anterior mostró pruebas que esperaban emisión
  con IRL/HDS de referencia; se mantiene el bloqueo preventivo (no se relaja
  para aprobar la CI). Se requiere adaptar los escenarios de integración a
  evidencia sintética explícita y comprobar la emisión legítima.
- Falta validar CI del nuevo commit y probar la ruta completa con navegador,
  PDFs A4, impresión masiva, firmas, permisos y aislamiento. No emitir ni
  fusionar hasta que los bloqueos estén cerrados.

**Estado de salida:** propuesta técnica, sin aprobación final, sin versión
nueva, sin despliegue. No declarar 100% por cobertura de catálogo.

### Pruebas de PDF y corrección de segunda revisión

- Renderizado local, datos exclusivamente sintéticos y marca de borrador:
  25/25 IRL (251 páginas A4) y 53/53 PTS (108 páginas A4). Los verificadores
  internos de paridad del motor de texto se mantienen activos, más comprobación
  de dimensiones, páginas no vacías y coordenadas de texto dentro de página.
  No se encontraron spans largos de menos de 7 puntos en este conjunto.
- Hallazgo real en el PTS de preparación y corte de cerámica: el motor Story
  perdía todas las etapas posteriores a un salto de página; el verificador lo
  detectaba. Se añadió reintento con etapas y controles en flujo de texto
  (sin tabla decorativa) cuando falle paridad. Se comprobó el PTS corregido
  completo de dos páginas y se incorporan regresiones de los 53 PTS y 25 IRL.
- Formulario HDS visible en IRL; metadatos de una ficha por cada producto
  declarado, sin duplicación, o acta del mismo frente. La reutilización del
  contexto químico requiere metadatos válidos y no hace pasar una referencia
  inicial como prueba de la faena. Los escenarios antiguos de emisión
  individual y masiva usan evidencia sintética explícita o esperan bloqueo.
- La prueba local no equivale a una sesión de navegador, impresión física,
  revisión profesional de HDS reales o aprobación de cada página a escala
  natural. La CI completa y la auditoría operativa siguen siendo condiciones
  de liberación. Sin fusión ni despliegue.
