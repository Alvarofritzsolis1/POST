# JAVIERA — migración a un centro de edición nativo

Rama funcional independiente. No cambia la versión de GALANT, no autoriza
publicar a VPS ni cambia la emisión vigente. El acceso piloto aparece en
JAVIERA para poder comparar los dos recorridos sin pérdida de datos.

## Primer corte funcional

1. Elegir uno o varios tipos documentales (los diez tipos del catálogo existente).
2. Elegir un expediente documental existente o crear uno con empresa/trabajador
   operativo o documental y alta exclusivamente documental; copiar sus datos específicos, los
   datos comunes de empresa/persona/obra y los antecedentes del documento.
3. Crear uno o varios borradores independientes, incluidos varios PTS por
   actividad del mismo cargo. El editor pide solo los campos del tipo elegido.
4. Corregir los datos pendientes en rojo, editar encabezado, título, apartados,
   tablas y pie del borrador. Se permite pegar varias filas y columnas de una vez.
5. Administrar formatos reutilizables por tipo, cargo y actividad, guardar revisiones
   independientes y añadir campos obligatorios u opcionales. Pegar datos por nombre
   de campo y tablas. Guardar en una tabla nueva aislada por organización, con revisión y auditoría,
   y solicitar una vista PDF A4 con PyMuPDF Story (sin LibreOffice ni planillas).
6. Si existe una plantilla textual publicada, preservar una copia exacta del texto
   como referencia editable. Para IRL/PTS puede recuperarse el catálogo de
   referencia por cargo del JSON ya versionado. No supone aprobación.

La inducción de contratistas es una excepción explícita: el formato debe ser fiel al
original. El diseño y PDF nativo quedan bloqueados para inducción hasta comparar
la plantilla privada y verificar su paginación, recursos y estructura exactos.
Solo se permite editar sus datos de borrador; el formato vigente sigue intacto.

La previsualización utiliza una ruta nativa exclusiva; lleva un aviso de
borrador en cada página. No crea emisiones, firmas, constancias ni aprobaciones.
La falta de campos se deriva del catálogo y de requisitos anteriores del formato;
no equivale a un veredicto de cumplimiento legal.

## Inventario y medidas de migración

| Fuente actual | Destino | Estado |
|---|---|---|
| javiera_local_companies/people/dossiers | Datos de borrador independientes | Copia al crear, sin modificar original |
| javiera_templates | Texto del borrador nativo | Se recupera texto de plantilla publicada cuando existe; no transforma HTML original a diseño final |
| JSON javiera_25_cargos_related_matrices | Apartados nativos por cargo | 106 registros de referencia: PTS, perfiles, puestos y sustancias; no aprobados |
| Workbook maestro y sus revisiones privadas | Formatos estructurados versionados | Pendiente: obtener copia autorizada y migrar fuera de producción |
| Imágenes, fórmulas, rangos de impresión, matrices aprobadas | Recursos nativos, reglas y párrafos/tablas | Pendiente de auditoría y comparación uno por uno |
| Historial y documentos emitidos | Archivo inmutable | No se modifica |
| Centro anterior y LibreOffice | Retirada tras la aceptación | Se conserva para evitar pérdida y permitir comparación |

## Bloqueos antes del cambio definitivo

- Migrar cada plantilla privada, variable, fórmula y recurso gráfico; conservar
  inventario/hash del original y verificación semántica y visual por formato.
- Completar la biblioteca maestra ya iniciada con campos condicionales, imágenes,
  reglas por condiciones reales y revisión de aplicabilidad.
- Ampliar el flujo nativo de alta con pegado masivo de personas y actividades;
  este corte permite expedientes nuevos/existentes y pegado de datos por campo y tablas.
- Añadir exploración/restauración de revisiones de diseño guardadas y publicación por
  revisión profesional independiente; la previsualización no se considera emisión.
- Verificar permisos por organización, concurrencia, migración DB, servidor,
  frontend, impresión con fuentes e imágenes, casos reales, formatos y cargas.
- Con paridad aprobada, cambiar la ruta normal a nativa, eliminar desde el módulo
  los endpoints/UI de importación y conversión Excel y retirar el servicio de
  cálculo de JAVIERA. No retirar dependencias Excel compartidas con otros módulos.
- No borrar originales ni emisiones históricas. Retenerlos conforme a política
  definida y validación previa de respaldo/restauración.

## Validación de este corte

`PYTHONPATH=apps/backend python -m unittest discover -s apps/backend/tests -p test_javiera_studio.py -v`
comprueba catálogo, pendientes, fuente por cargo, borradores distintos por
actividad, copia no destructiva, PDF multipágina A4 y límites de tablas.

CI completa pendiente de ejecución en la rama; ningún cambio en producción.
