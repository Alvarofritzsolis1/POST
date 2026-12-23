# Auditoría de usabilidad profesional y siguiente iteración

## Alcance y prioridad
- PR #295, rama feat/contratista-guia-maestra. Inspección del código y de la experiencia anterior pública; no equivale a ensayo con contratistas reales, revisión legal completa ni certificación de accesibilidad.
- El objetivo es que un maestro sin conocimientos administrativos pueda completar una acción sin formación previa, no añadir más pantallas.

| Hallazgo | Impacto | Corrección aplicada |
| --- | --- | --- |
| La configuración exigía domicilio aunque el usuario aún no sabe qué trámite hará | Abandono y pregunta prematura | Dos preguntas iniciales; domicilio en su propio trámite y opción de cambiarlo |
| La rentabilidad no forma parte del alcance inmediato | Distracción y confusión | Costo referencial mensual de un trabajador al mínimo y del equipo; sin campos de montos, margen, utilidad ni precio recomendado |
| Quitar todos los caracteres distintos de números convertía -500 en 500 y 1.5 en 15 | Cotizaciones incorrectas | Validación explícita de números y miles chilenos; no generar resultado cuando hay errores |
| Desglose solo mensual | No sirve bien para trabajos de pocos días | Se prioriza referencia mensual a sueldo mínimo; no se extrapola a jornal ni pago diario |
| Etapa, siguiente pendiente y trámite exigían clics sucesivos | Navegación repetitiva | Acción directa al siguiente pendiente, regreso explícito sin marcar, enlace siguiente tras completar |
| Primer párrafo original ocultaba la acción importante; títulos técnicos | El usuario podía marcar sin entender | Resúmenes de acción por trámite, instrucciones desplegables, etiquetas de verificación y explicación F30/F30-1 |
| La lista podía parecer un proceso oficial de aprobación | Falsa seguridad | Mensaje de que es una declaración personal y copiar consulta al encargado |
| Videos artificiales sin narración | Baja confianza | Guiones revisados; falta grabar, montar y probar material humano |
| Guardar en el dispositivo no acredita documentación ni sustituye asesoría | Riesgo operativo | No solicitar datos personales; mantener límites claros |

## Fuentes de contraste y revisión pendiente
- DT, F30-1: https://www.dt.gob.cl/portal/1627/w3-article-124815.html — certificado para empleadores referido a una obra, faena o servicio y un período.
- DT, registro de contratos: https://www.dt.gob.cl/portal/1626/w3-article-121013.html — verificar requisitos y distinguir firma del registro.
- SII, ciclo de inicio de actividades: https://www.sii.cl/destacados/educacion/ciclo_vida_contribuyente/paso_02.html — categoría tributaria según actividad, no por el mero tipo de RUT.
- Los textos y tasas heredados todavía requieren revisión integral con administración, prevención y tributación. No introducir tasas automáticas sin fuentes vigentes, ni suponer que una obligación de Galilea es una obligación general.

## Prompt maestro de mejora continua (control de calidad)

Actúa como especialista sénior de experiencia de usuario, administración de contratistas de construcción en Chile, accesibilidad y QA. Audita la rama actual del PR #295. No agregues características por cantidad: detecta y elimina fricción, ambigüedad y riesgos verificables.

1. Prueba con personas que trabajan en obra, incluyendo una persona independiente que nunca ha tramitado documentos, un empleador primerizo, una empresa existente y un contratista que necesita estimar el costo de trabajadores por días. No dar instrucciones de uso durante la prueba. Medir si identifican su acción siguiente, cómo llegan a ella, dónde se detienen y si comprenden el resultado. Probar teléfono con pantalla pequeña y conexión lenta.
2. Mostrar primero la acción útil: que el usuario pueda elegir iniciar su negocio, ingresar a obra o calcular el costo de su equipo sin recorrer contenido ajeno. Evitar que los clics adicionales sean requisito para obtener ayuda. Solo solicitar una respuesta en el momento en que cambia la solución. No eliminar requisitos legales para acortar el camino.
3. En cada trámite responder: qué debo hacer, dónde lo hago, qué tengo que conseguir y qué hago si no sé. Mostrar las acciones principales y dejar requisitos complejos bajo demanda; no ocultar condiciones críticas y no confundir marcado personal con obtención o aceptación oficial. Considerar estados de documento pendiente, conseguido, enviado y aceptado únicamente si son útiles y distinguibles sin afirmar validaciones inexistentes.
4. En cálculos, utilizar pesos chilenos; rechazar negativos y decimales inválidos sin reinterpretarlos. Verificar costo por trabajador, costo del equipo, valores cero y vacíos, distintos períodos y monto necesario para cubrir los gastos. No incorporar utilidad, márgenes, recomendaciones de precios ni rentabilidad sin nueva autorización. Mostrar qué no está incluido; permitir cotizar por unidad de obra cuando exista una necesidad verificada. No inventar aportes, salarios mínimos, tasas ni obligaciones. Si faltan datos, mostrar qué falta.
5. Revisar con fuentes oficiales cada requisito del SII, DT, mutualidad/ISL y municipalidad. Separar legislación, orientación, práctica recomendada y requisitos particulares de la mandante. Validar enlaces y fechas. No pedir contraseñas ni RUT en esta guía pública.
6. Videos: filmar los portales reales sin datos privados, obtener voces chilenas humanas conforme a los guiones, subtitular y verificar que las imágenes muestren justamente la instrucción narrada. No habilitar MP4 sin revisar. Medir legibilidad móvil y comprensión; si faltan audios, pedir archivos concretos al usuario y seguir con los demás trabajos.
7. Verificar foco, navegación, teclado, lector de pantalla, contraste, mensajes de error, restauración del avance y fallos de almacenamiento. Probar los 30 perfiles y especialmente cambios de perfil, regreso, rutas directas y cálculo de trabajadores diario y mensual. Usar navegador real; automatización sin navegador no sustituye esas pruebas.
8. Entregar evidencia reproducible, fallas restantes y correcciones efectuadas. Ejecutar CI y no generar publicación hasta superar pruebas bloqueantes, terminar revisión normativa y audiovisual, y seguir AGENTS.md y coordinación de publicaciones.

## Criterios de aceptación
- Dos respuestas iniciales; condiciones adicionales a demanda. Ninguna obligación se elimina por simplificación.
- Una persona obtiene una referencia mensual para uno o cuatro trabajadores con solo tocar un botón, sin escribir sueldo o cotizaciones.
- Un error numérico no produce un monto alternativo silencioso.
- El siguiente pendiente puede abrirse directamente; el usuario no tiene que fingir cumplimiento para volver.
- La guía nunca declara a alguien habilitado por marcar una lista.
- Controles probados con navegador real y usuarios representativos; no declarar cumplimiento sin resultados.

## Estimación automática sin formularios (último alcance solicitado)
- Un botón por cantidad de trabajadores, más controles de sumar/restar. La pantalla entrega directamente costo por persona y por equipo. Eliminar campos de sueldo, cotizaciones, tipo de contrato y gastos.
- Referencia exclusivamente diciembre 2026. Sueldo mínimo $553.553 para el grupo general de 18 a 65 años, según DT y Ley 21.830. Reserva de gratificación ilustrativa de 25% con tope anual equivalente mensual, solo si aplica (art. 50); no afirmar que todo empleador está obligado a anticiparla mensualmente.
- Supuesto de trabajador afiliado activo AFP, jornada completa, contrato plazo fijo/obra. Aporte previsional del empleador 3,5%; AFC 3%; accidentes 0,90% más 2,55% de tasa adicional de referencia de empresa nueva de construcción residencial; SANNA 0,03%. Topes AFP y AFC según PREVIRED diciembre 2026.
- Con esos supuestos: $760.997 por trabajador y $3.043.988 por cuatro. La tasa real y gratificación pueden diferir. No incluye otros gastos de obra, horas extra, provisiones de vacaciones ni término de contrato. No es una liquidación y no extrapolar a otros períodos. Revisión obligatoria del período antes de publicar una nueva referencia.
- Fuentes: https://www.dt.gob.cl/portal/1628/w3-article-60141.html
- https://dt.gob.cl/portal/1626/w3-article-99034.html
- https://www.spensiones.cl/portal/institucional/594/w3-propertyvalue-10906.html
- https://www.afc.cl/empleadores/pagos-y-dudas-sobre-cotizaciones/cotizaciones-cuanto-y-como-se-paga/
- https://www.suseso.cl/619/articles-619435_archivo_01.pdf
- https://www.isl.gob.cl/cotizaciones/
- https://www.previred.com/wp-content/uploads/2026/12/Indicadores-Previsionales-Previred-Diciembre-2026.pdf

## Revisión prepublicación

- Verificado localmente: 12 pruebas, 30 combinaciones de perfil, cálculo y topes, fecha de referencia, ausencia de formularios en costos, sintaxis JS/Python.
- Corregida la presentación del período histórico: si el mes no es diciembre de 2026, el cálculo se identifica como referencia histórica de vigencia no confirmada.
- Consultadas fuentes oficiales de DT para F30-1 (requisitos de antigüedad para persona jurídica nueva, períodos, ruta oficial), reglamentos internos (distinción por número de trabajadores y registro ante DT) y plazo de escrituración/registro de contratos. No se confunde una confirmación personal con autorización de obra.
- Incorporada la prueba independiente de navegador para recorrer los 30 perfiles, verificar tres tamaños de pantalla, descarga, persistencia, navegación y cantidad de trabajadores. Preserva las capturas como artefacto. No equivale a una prueba con usuarios reales.
- El entorno local no cuenta con Chromium; la descarga oficial de Playwright fue rechazada con HTTP 403. No afirmar prueba visual aprobada hasta contar con evidencias de CI.
- Pendientes antes de integración y producción: CI del SHA final, capturas y accesibilidad, prueba de comprensión de usuarios representativos, revisión de la totalidad de enlaces y contenido por responsables de administración/prevención, producción y validación de videos humanos. Los videos anteriores no se anuncian como nuevos; la ayuda escrita está disponible.

## Segunda revisión del 23 de diciembre de 2026

- La ejecución de Chromium del SHA `92b3b788c5389374d98eca28bcb7d708ca36fe83` terminó correctamente: [QA #51445335240](https://github.com/Alvarofritzsolis1/POST/actions/runs/51445335240). Evidencia de 12 capturas en 320, 390 y 1440 px. Se comprobaron 30 combinaciones, navegación, persistencia y descarga.
- La inspección visual detectó que el resultado decía «Reserva laboral mensual de referencia», que las transiciones podían hacer aparecer dos selecciones simultáneamente en una captura y que la calculadora mostraba herramientas de lista ajenas al cálculo. Se cambió a «Cuánto necesitas cubrir al mes por tu equipo», se muestra sueldo base por persona, se eliminan esas herramientas de Costos, y los botones de cantidad no tienen transición de color. Capturas con animaciones desactivadas.
- Acceso directo a pendiente desde Mi avance, salto de teclado al contenido sin alterar la ruta y copia de avance conserva el estado de configuración. La guía no impide calcular si el navegador bloquea la escritura local.
- Se incorporó una revisión automática de accesibilidad WCAG 2.0/2.1 A/AA con axe-core fijado a 4.10.3, controles de enfoque por teclado y escenario sin almacenamiento. Requiere resultado exitoso del SHA de cambios; no equivale a certificación de accesibilidad ni reemplaza una prueba manual con lector de pantalla.
- Se retiran cifras comerciales de trámites no confirmadas (precios de firma, dominio, certificado digital, atención presencial). Se mantiene el arancel oficial en UF de firma por notaría. La guía de seguro remite a tasa real en vez de presentar otro porcentaje de ejemplo. Se aclaran obligaciones mensuales y respaldos exigidos por la obra.
- Contrastadas las fuentes: [DT sueldo mínimo](https://www.dt.gob.cl/portal/1628/w3-article-60141.html), [DT reajuste a enero 2027](https://dt.gob.cl/legislacion/1624/w3-article-129410.html), [SII inicio de actividades](https://www.sii.cl/destacados/educacion/ciclo_vida_contribuyente/paso_02.html), [SII F29 sin movimiento](https://www.sii.cl/preguntas_frecuentes/impuestos_mensuales/001_130_1053.htm), [RES arancel notarial](https://www.registrodeempresasysociedades.cl/AyudaRegistro.aspx), [DT firma de contrato](https://www.dt.gob.cl/portal/1628/w3-article-60780.html), [DT registro de contrato](https://dt.gob.cl/portal/1626/w3-article-121013.html) y [DT F30-1](https://dt.gob.cl/portal/1626/w3-article-100359.html). El sueldo mínimo de enero 2027 se reajusta por IPC; no inventar la cifra ni presentar diciembre como vigente al cambiar el período. 
- El usuario confirmó que entregará sus voces para los guiones. Pendientes las grabaciones, edición audiovisual y verificación por parte de usuarios representativos y responsables normativos. No publicar un video no grabado o validar la comprensión sin prueba real.
