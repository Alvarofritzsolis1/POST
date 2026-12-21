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


## Revisión provisional de fuentes de noviembre (20-12-2026)

El usuario autorizó usar estas copias para desarrollo, **no para producción**.
No se incluyen binarios ni datos del libro en GitHub. Inventario offline:

| Referencia provisional | Hojas | Fórmulas en todo el libro | Fórmulas en las diez hojas de impresión | Imágenes en impresión |
|---|---:|---:|---:|---:|
| 06-11, copia de referencia del catálogo | 21 | 381 | 199 | 31 |
| 14-11, copia de revisión posterior | 35 | 457 | 198 | 31 |

La primera coincide con el SHA-256 de las referencias versionadas en el
repositorio (`2a6657a0f6c7d78731565ecbb59485542343629903aaf161aacfbea405da5edd`).
La segunda tiene SHA-256
`81efa702676d0f8e6cee2ab99e1a7ae84c59970efb90c8263298558688993708`.
Ninguna acredita por sí sola la revisión actualmente publicada en una organización.
En ambas la inducción tiene 42 fórmulas y 26 imágenes. El inventario de IRL
cambia de 74 a 73 fórmulas; no asumir equivalencia.

El comparador incluye una huella del conjunto de fórmulas y de las fórmulas por
documento, sin exportar expresiones, valores ni nombres de hojas privadas
adicionales. Tres pruebas locales de este comparador aprobadas. Los resultados
de inventario tienen `verified: false`; no sustituyen la evaluación independiente
de parejas de PDF, valores calculados y revisión preventiva.

En el HEAD anterior `9960b934` aprobaron 6/6 workflows, 11/11 jobs de CI,
2.196 pruebas de backend (3 omitidas, 68 subtests), QA sintética de diez PDF y
el navegador Studio con API simulada (invocado desde el QA del visor).
La nueva aceptación Chromium contra API y base de datos aisladas y la prueba
del comparador se agregan a CI y requieren resultado del nuevo commit.

Se mantiene el bloqueo de la inducción nativa, las fuentes privadas y la
validación documental profesional. No fusionar, no ejecutar migraciones del
VPS y no desplegar hasta obtener aprobación explícita y evidencia de todos los
requisitos definitivos.

La referencia versionada de respaldo combina las 338 filas de IRL para 25 cargos y los 106 registros relacionados, conservando el origen y los faltantes. Es referencia no aprobada. La fuente privada seleccionada mantiene precedencia en el borrador. Se fijó la revisión de previsualización y se añadieron pruebas de caducidad y aislamiento.

Comparación de fuente offline: los 444 registros (338 IRL y 106 relacionados) de la copia del 06-11 coinciden exactamente, por tipo, hoja, fila y texto, con los dos JSON combinados. La revisión 14-11 contiene 445 registros: 443 coinciden; una fila IRL fue modificada y una fila PUESTOS fue añadida. Esta equivalencia del contenido de matrices no acredita el cálculo de fórmulas ni la fidelidad PDF. En la prueba de impresión nativa por cargo, 23 de 25 IRL se generaron y 2 se rechazaron por el control de integridad; no se debe desactivar ese control.

### Seguimiento de impresión e HDS

La pérdida de cinco filas consecutivas de IRL en ALBAÑIL y CERAMISTA se reprodujo y corrigió mediante un único reintento de tablas en página nueva cuando falla la comparación textual. La guardia exige secuencia textual completa; no admite pérdida, duplicación o reordenamiento de caracteres. Las 50 pruebas de generación (25 IRL + 25 PTS) con contenido de referencia superaron el control, todas en A4 con marca de borrador. Se añadieron regresiones para los 25 cargos, la pérdida previa y orden textual. 27 pruebas locales de Studio aprobadas. La repetición de cabeceras de matrices por página aún requiere revisión.

Las filas de sustancias vinculadas por alias no verificado o marcadas para revisión HDS quedan fuera de los bloques documentales; se conserva su identidad/hash en evidencia `EXCLUDED_PENDING_HDS_REVIEW`. El ZIP de revisión conserva las filas como evidencia no aprobada. No se alteran las fuentes.

Se generaron dos referencias privadas de inducción mediante el motor original con idénticos datos sintéticos, usando ambas copias provisionales. Cada una produjo 12 páginas A4; la comparación de imagen a 144 ppp detectó diferencias en 12/12 páginas y la huella de texto difirió en 11/12. No inferir que la geometría de las dos revisiones sea intercambiable ni que alguna sea la publicada. Los PDF y libros permanecen fuera de GitHub; todavía no existe una reproducción nativa validada. La excepción de inducción se mantiene protegida; no fusionar ni desplegar.

### Prueba de reglas nativas de inducción, sin habilitar emisión

En ambas copias provisionales los 42 pares celda/fórmula de inducción son idénticos. Los 42 apuntan exclusivamente a 14 campos de Datos Contrato; 15 son referencias directas y 27 concatenaciones. El compilador aislado admite solo texto, referencias mapeadas y las seis funciones observadas (RIGHT, DAY, MONTH, YEAR, CHAR y REPT) con límites de tamaño y profundidad. No ejecuta Excel, eval, conexiones ni expresiones arbitrarias en el evaluador. La prueba offline compiló los 42 valores de cada copia y reprodujo 42/42 resultados exactos, incluidos espacios y saltos de línea, contra el recálculo independiente con datos sintéticos de la copia 06-11. Ocho pruebas nuevas locales aprobadas. Los árboles resultantes con textos privados y archivos recalculados no se guardan en GitHub.

Se agregaron al catálogo nativo de inducción RUT y correo de empresa (campos de fórmulas que faltaban). La prueba comprueba que los 14 campos de origen sean solicitados y que indiquen pendiente al faltar. Las 28 pruebas locales de Studio pasan. El evaluador es un componente aislado de prueba: no se conecta todavía a un formato de impresión aprobado, no habilita el PDF nativo ni sustituye a Calc en la ruta vigente.

La primera ejecución del QA real de Studio en CI descubrió un selector ambiguo de Configuración (botón global y botón de Studio; run 50705963205), antes de completar el recorrido. Se ajustan selectores al contenedor específico y cierre del diálogo; requiere reejecución. No se atribuye una aprobación funcional integral. Continúa el bloqueo de producción.
