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
