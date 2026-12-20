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

## Revisión del piloto y exportación para análisis

En el centro de edición, **Configuración → Descargar ZIP** permite analizar todos los
cargos o uno solo. En modo de revisión externa, examinar primero LEEME.txt,
inventario.json y ejemplos/. Cada IRL relaciona tareas, peligros, riesgos y medidas
con su fila de origen. Una referencia del catálogo no reemplaza al libro privado.
Revisar todo texto libre antes de compartirlo. La copia interna incluye información
personal, exige confirmación y debe permanecer en la organización. Ambos modos
excluyen firmas, binarios y secretos. La descarga es para análisis, no para restauración.

El editor conserva las revisiones del formato y ofrece deshacer y rehacer en sesión.
El autoguardado del borrador es opcional. Cambiar de cargo con referencias vinculadas
exige crear otro borrador. La comparación con el expediente usa la previsualización
vigente y conserva sus controles de acceso, selección y revisión. No incluye las
ediciones del piloto. La inducción continúa protegida.

La extracción lee las matrices privadas sin escribir en el libro. En ausencia de libro
se mantiene el catálogo de referencia y se señala la falta de la matriz de riesgos.
Conservar todas las filas de riesgo y sus números. Si el libro tiene una celda vacía,
corregir la fuente y regenerar el borrador. No inferir medidas preventivas.

Para comparar los diez formatos, seguir las instrucciones de scripts/javiera_verify_parity.py
con datos sintéticos idénticos y dos carpetas de PDF obtenidos de forma independiente.
Comparar por separado identidad visual y tamaño de página. El piloto no sustituye al
generador vigente mientras falten pares o existan diferencias. No subir libros privados
ni exportaciones a GitHub.

## Comparar un borrador guardado con su plantilla

- **PDF del editor** muestra los bloques editables del piloto en A4. En inducción se mantiene la protección.
- **PDF con formato del libro** aplica los datos vinculados de la revisión guardada al libro publicado de esa organización. Requiere que el documento esté seleccionado y el expediente habilitado. Si la fuente cambió o falta, muestra un aviso. No aplica el diseño libre, las tablas añadidas ni los campos sin correspondencia en el libro. La vista conserva el aviso de borrador.
- **Ver PDF del expediente** consulta los datos originales sin incorporar la edición local.

El ZIP detalla los campos faltantes por fila en cada ejemplo. Las equivalencias de
la hoja de puestos conservan la denominación original y no se trasladan a riesgos
ni sustancias. Comprobar por separado los nombres de productos y las HDS.
