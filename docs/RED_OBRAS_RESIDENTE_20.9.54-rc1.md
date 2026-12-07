# GALANT 20.9.54-rc1 — solicitud residente fiel al maestro

Referencia: GALANT_Maestro_Analisis_Resultados (1)(2).html y GALANT_Red_de_Obras_Confirmacion_Animada(1).html, aportados por el usuario. Se replica formulario compacto de pantalla completa, prioridad normal/urgente, fecha opcional, obra y destinatarios reales, confirmación animada con marca, confeti, sonido y salida a los cinco segundos o botón. No se copia la persistencia demo.

Se conserva POST /network/requirements, el mismo ID, catálogo, permisos, historial, bandeja y publicación posterior. El supervisor operativo en la configuración vigente es un residente con can_review_network y obras asignadas; no se elevan otros permisos. Avisos de gestión incluyen administradores y gestores habilitados de la obra; las solicitudes de gestión notifican solamente a gestores autorizados; se preserva la difusión colaborativa de los demás casos y las preferencias de notificación.

Criterios de liberación: CI completa, pruebas de red SQLite/PostgreSQL, navegador y evidencia visual escritorio/móvil, fallo de API sin falso éxito, reintento idempotente, ambos gestores reciben la misma solicitud, permisos negativos, sin publicación automática y sin regresiones. No se autoriza merge ni despliegue antes de evidencias del SHA exacto. No se declara aprobación de pruebas por el solo hecho de implementar.

Se elimina el encabezado duplicado GALANT del contenedor del residente y del encabezado global al entrar a Red de Obras; se conserva el título inferior y el menú de cuenta. La generación de resumen IA queda en Gestionar aviso, a petición del gestor y con revisión previa.

Numeración: 20.9.54-rc1 es objetivo provisional de publicación, no versión reservada. El PR funcional conserva la numeración actual de main. El coordinador central asignará la versión final en un PR separado después de la validación. No fusionar ni desplegar automáticamente.
