# Guía pública de contratistas

La ruta `/contratista/` funciona sin sesión ni API. Nginx también sirve `/contratista`. El contenido adapta el manual de Álvaro Fritz de 23 de diciembre de 2026 y conserva los valores como ejemplos fechados. Los trámites se realizan en los sitios enlazados. La página no recibe documentos, claves ni números de RUT y no autoriza el ingreso.

## Recorrido

- Inicio ofrece un video introductorio, una guía de tres preguntas y acceso directo al índice. Las respuestas definen los pasos según el RUT, el personal y el domicilio. El ejemplo inicial usa RUT personal y trabajo individual.
- La preparación cubre claves y acuerdos. Se conserva la numeración del manual para empresa, domicilio, inicio de actividades y facturación, seguro y certificados. El paso 1 se omite con RUT personal. Solo los empleadores ven contratos en su ruta.
- Seguridad e ingreso tienen casillas independientes. Los campos de obra, responsable y fecha quedan en blanco para completar sobre papel. Los mensajes sugeridos se copian al portapapeles a petición del usuario.
- La calculadora separa gastos iniciales y mensuales. Los montos vacíos quedan pendientes. Los ejemplos se aplican solo al pulsar el botón correspondiente.
- El navegador conserva el perfil, las tareas, los montos y la fecha de revisión con la clave anterior. El usuario puede guardar una copia JSON desde Ayuda, descargar la lista, imprimir la guía o añadir la revisión a su calendario mediante un archivo ICS.

## Videos

Los 12 MP4 locales tienen cuatro escenas de cinco segundos, dibujos animados y texto incorporado. El reproductor carga solo el video elegido. Para teléfonos hay texto sincronizado ampliado. La transcripción está disponible sin reproducir. La lectura opcional en español usa la voz del navegador y pausa el video. No hay pista de audio incrustada. La disponibilidad de voces depende del dispositivo.

Para cambiar un video, editar los guiones en `apps/frontend/public/contratista/videos.js`. Desde la raíz, con Node, `@napi-rs/canvas`, DejaVu Sans y FFmpeg con libx264 disponibles, ejecutar `node scripts/render_guia_contratista.cjs` y revisar los MP4 y las tres miniaturas. No se requieren esas herramientas para servir la guía.

## Validación

Ejecutar `node --test scripts/qa_guia_contratista.mjs` desde la raíz. Se cubren las 30 combinaciones, cambios de respuestas, persistencia validada, vínculos de la ruta, videos y guiones. Para revisar manualmente, abrir la guía desde un servidor que sirva `apps/frontend/public` como raíz. Probar reproducción, repetición, lectura, navegación hacia atrás, restauración y cambio de perfil. Confirmar que solo las tareas marcadas avanzan el porcentaje.

La publicación sigue AGENTS.md y docs/COORDINACION_PUBLICACIONES.md. Tras la integración y el despliegue, verificar ambas rutas sin sesión, el inicio de GALANT en `/` y el SHA instalado en `/api/v1/health`.
