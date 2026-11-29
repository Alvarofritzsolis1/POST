# Proyecto Javiera — candidata funcional de calidad documental y UX

Base: 74e9d6b33999056f014befe3c63e0ea7636ceec0. El coordinador de publicaciones reserva la numeración exclusivamente
después de integrar los cambios funcionales; no editar los archivos de versión en este PR.

## Cambios
- Galancito no se monta en Javiera ni su configuración. La portada de dos opciones se conserva.
- Encabezado compacto después de seleccionar el modo, panel de generación legible y diagnóstico desplegable sin duplicados.
- C36 corresponde a inicio de contrato y C40 a fecha del evento. Se corrige un falso positivo reproducible: la búsqueda anterior por subcadena podía leer 1/11 dentro de 11/11. Se detectan fechas completas con separadores habituales. No se ignoran fechas de muestra reales.
- Control de PDF real por página: dimensiones, límites de bloques, renderizado, páginas visualmente vacías y advertencia por texto pequeño. La caché cambia de revisión para no reutilizar validaciones antiguas. El flujo documental presenta las comprobaciones realizadas.
- No se altera el original Excel, textos preventivos, firmas, permisos ni histórico.

## Bloqueos de aceptación
- No se ha accedido al Excel maestro privado vigente; la causa particular del incidente ALFOMBRERO requiere reproducirlo con una copia autorizada y datos sintéticos. El código confirma un defecto de coincidencia, no que sea la única causa de C36/C40.
- Generar y comparar todas las páginas de los 10 documentos, perfiles de impresión, fórmulas y campos con el original autorizado. Geometría y renderizado no demuestran ausencia de superposición, clipping interno de celdas, pérdida de contenido o fidelidad del diseño. La advertencia de fuente requiere inspección visual.
- Ejecutar CI completa, navegador real y PDF/Calc real; examinar capturas a escritorio y móvil y comparar impresiones. Registrar métricas y resultados por documento.
- No certificar 100/100 ni desplegar antes de cumplir las comprobaciones y revisión laboral/preventiva que correspondan. Esta candidata no implementa todavía centro administrativo completo de calidad, reparación automática universal, paridad visual por plantilla ni visor multipágina nuevo.

## Pruebas añadidas
Fechas de muestra reales vs coincidencia parcial, ISO y separadores; PDF sintético real
con página vacía, texto pequeño, dimensiones y rotación. CI debe ejecutar los tests
y las suites existentes; no se declaran aprobados por haberlos escrito.

## Refinamiento UX solicitado
- Barra compacta, tres pasos con estado real de selección/identidad/validación, indicadores de avance según documentos listos (sin temporizador artificial).
- Tarjetas laborales en azul y preventivas en verde; estados diferenciados con texto, foco visible y transiciones de 160–180 ms desactivadas por prefers-reduced-motion.
- Pruebas de navegador: ausencia del widget, altura de cabecera, selección preventiva, movimiento reducido y capturas.
- Referencias: https://www.nngroup.com/articles/4-principles-reduce-cognitive-load/ ; https://www.nngroup.com/articles/complex-application-design/ ; https://atlassian.design/foundations/motion ; https://www.w3.org/TR/WCAG22/ . No certificación WCAG ni puntuación UX sin pruebas.
