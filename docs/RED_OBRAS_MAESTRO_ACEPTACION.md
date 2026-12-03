# Red de Obras Maestro — criterios de aceptación de PR #229

Esta matriz describe comprobaciones requeridas, no resultados aprobados. La evidencia debe corresponder al SHA que se pretende publicar. No se usan datos ficticios en producción.

| Área | Comprobación obligatoria |
|---|---|
| Residente | Alta, borrador, devolución, reenvío, seis hitos, filtros, paginación, cierre con/sin acuerdo y actualización de otro usuario. |
| Supervisor | Publicación, tablero, ficha esencial, oficio vigente, evidencia y notas, interés, entrega aprobada, chat amplio, borradores. |
| Permisos | Obras asignadas, acceso directo por ID, permisos revocados, administrador, concurrencia y reintentos. |
| Responsabilidad | Asignación explícita, usuario deshabilitado o sin permiso, revisión de metas, notificación y cambio de responsable. |
| Documentación | Solo ganador confirmado; enlace autorizado, correo preparado/no enviado, confirmación manual de envío, recepción, revisión, eliminación de datos personales. |
| Análisis | Resultados por obra/zona, intervalos entre hitos, metas configurables, responsables vigentes, exportación, datos ausentes no imputados. |
| Uso | Consentimiento de sesión, pestaña visible y enfocada, inactividad, deduplicación por minuto, sin contenido, retención y alcance de filtros. No equivale a productividad. |
| Visual | Comparar las pantallas finales del maestro con capturas de escritorio y móvil del stack real; comprobar acciones, chat, desbordamientos, regreso y estados vacíos. |
| Meta | Página y destinatario autorizados, publicación real, webhook, comentarios, recepción y respuesta, ventana de mensajería, errores y reintentos; no acreditar un envío por un mock. |
| Regresión | CI completa, SQLite/PostgreSQL, Chromium, reinicio y persistencia; Javiera, INE, Galancito y MAX POWER. |
| Publicación | Coordinador asigna versión; todos los controles del SHA final pasan antes de fusionar; comprobar instalación y funcionamiento mediante acceso autorizado a producción. |

## Evidencia y límites
- La medición de tiempo de actividad es aproximada, voluntaria y no mide tiempo laboral efectivo.
- Los plazos de etapa son horas corridas configurables, inicialmente 48 h gestión / 24 h obra. Si no existe un hito fiable se muestra sin medición.
- El correo documental no se envía automáticamente: requiere confirmación humana.
- No se debe cambiar el estado de un criterio a aprobado sin evidencia de la ejecución correspondiente.
- El acceso real a Meta y a producción es una puerta de aceptación externa, no se reemplaza por pruebas sintéticas.
