# Guía pública de contratistas

La ruta `/contratista/` funciona sin sesión ni API. Nginx también sirve `/contratista`. El contenido adapta el manual de Álvaro Fritz de 23 de diciembre de 2026 y conserva los valores como ejemplos fechados. Los trámites se realizan en los sitios enlazados. La página no recibe documentos, claves ni números de RUT y no autoriza el ingreso.

## Recorrido

- Inicio ofrece una guía de tres preguntas y tres etapas de preparación. Las respuestas definen los pasos según el RUT, el personal y el domicilio. El ejemplo inicial usa RUT personal y trabajo individual.
- La preparación cubre claves y acuerdos. Los pasos del manual se presentan agrupados por objetivo y sin numeración repetida. La constitución de empresa se omite con RUT personal. Solo los empleadores ven contratos en su ruta.
- Seguridad e ingreso tienen casillas independientes. Los campos de obra, responsable y fecha quedan en blanco para completar sobre papel. Los mensajes sugeridos se copian al portapapeles a petición del usuario.
- La calculadora separa gastos iniciales y mensuales. Los montos vacíos quedan pendientes. Los ejemplos se aplican solo al pulsar el botón correspondiente.
- El navegador conserva el perfil, las tareas, los montos y la fecha de revisión con la clave anterior. El usuario puede guardar una copia JSON desde Ayuda, descargar la lista, imprimir la guía o añadir la revisión a su calendario mediante un archivo ICS.

## Videos

Los 12 MP4 locales de la versión anterior tienen cuatro escenas de cinco segundos, dibujos animados y texto incorporado, sin pista humana. Se conservan como activos heredados y no se ofrecen al usuario como vídeos nuevos. La ayuda escrita y la lectura opcional con voz del dispositivo siguen disponibles.

El procedimiento histórico para regenerar los MP4 animados era editar los guiones en `apps/frontend/public/contratista/videos.js`. Desde la raíz, con Node, `@napi-rs/canvas`, DejaVu Sans y FFmpeg con libx264 disponibles, ejecutar `node scripts/render_guia_contratista.cjs` y revisar los MP4 y las tres miniaturas. No se requieren esas herramientas para servir la guía.

## Validación

Ejecutar `node --test scripts/qa_guia_contratista.mjs` desde la raíz. Se cubren las 30 combinaciones, cambios de respuestas, persistencia validada, vínculos de la ruta, videos y guiones. Para revisar manualmente, abrir la guía desde un servidor que sirva `apps/frontend/public` como raíz. Probar lectura, navegación hacia atrás, restauración y cambio de perfil. Antes de habilitar nuevos MP4, probar su reproducción y subtítulos. Confirmar que solo las tareas marcadas avanzan el porcentaje.

La publicación sigue AGENTS.md y docs/COORDINACION_PUBLICACIONES.md. Tras la integración y el despliegue, verificar ambas rutas sin sesión, el inicio de GALANT en `/` y el SHA instalado en `/api/v1/health`.


## Evolución maestra (rama funcional)

La entrada principal muestra tres objetivos. La preparación conserva las tareas y el almacenamiento v1, pero cada etapa propone solo el primer trámite pendiente. El resto se abre a demanda. La lista de ingreso está agrupada por etapas y cerrada por defecto. Una visita directa sin perfil no se presenta como una guía personalizada.

La calculadora se limita al costo por trabajador, aportes de cargo del empleador, costo del equipo, otros gastos y dinero necesario para cubrirlos por día o por mes. No calcula márgenes ni utilidad. Se puede ingresar el aporte confirmado manualmente o calcular una referencia de diciembre de 2026 para trabajadores dependientes activos con AFP, según tipo de contrato y tasa adicional declarada por el usuario. No aplica automáticamente a otros períodos ni casos especiales. Los valores desconocidos no se tratan como cero. El estimador no sustituye PREVIRED ni la liquidación oficial. Los gastos de puesta en marcha siguen en una sección desplegable.

Los MP4 animados anteriores se conservan para compatibilidad de la ruta estática y controles existentes, pero ya no se muestran como los nuevos videos. El centro de ayuda ofrece explicaciones escritas y lectura opcional con voz del dispositivo. Las nuevas grabaciones requieren voz humana, capturas autorizadas y edición; los guiones están en [GUIA_MAESTRA_VOCES.md](GUIA_MAESTRA_VOCES.md).

Pruebas: ejecutar `node --test scripts/qa_guia_contratista.mjs` desde la raíz. La prueba de navegador se puede reproducir sirviendo la carpeta pública en el puerto 8765 e instalando Python Playwright y su Chromium: `python scripts/qa_guia_maestra_browser.py` (opcionalmente definir CHROMIUM_EXECUTABLE). La validación legal y editorial del contenido heredado y la revisión audiovisual quedan pendientes antes de la publicación.

La segunda iteración propone dos preguntas iniciales y desplaza la dirección al trámite pertinente. La calculadora admite períodos diarios o mensuales y se limita a costos de trabajadores y cobertura de gastos, sin margen ni ganancia. Se rechazan caracteres y decimales inválidos, en lugar de convertirlos en otros montos. La acción siguiente se abre directamente desde la etapa y los resúmenes explican qué se debe hacer. Véase [GUIA_MAESTRA_AUDITORIA.md](GUIA_MAESTRA_AUDITORIA.md).
