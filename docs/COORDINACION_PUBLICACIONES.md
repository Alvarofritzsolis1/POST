# Publicación central de GALANT

Los cambios funcionales no asignan versión, pero cada nuevo commit de main inicia el despliegue automático seguro después de CI completa. No se requiere incrementar el número para instalar correcciones. La identidad inequívoca del despliegue es el SHA servido por /api/v1/health. Una publicación numerada sigue reservando exclusivamente los tres archivos de versión y el changelog.

## Procedimiento

Con Git y GitHub CLI autenticados para este repositorio, desde un checkout de POST:

1. Consultar: `python3 scripts/release_coordinator.py`. Se obtiene el SHA exacto de main y el próximo número, sin escribir.
2. Preparar: `python3 scripts/release_coordinator.py --prepare --summary "INE, Galancito y mejoras aprobadas"`. El coordinador verifica ejecuciones activas, comprueba versiones sincronizadas y reserva una única rama release/<versión> mediante una condición de ref inexistente. Crea un PR en borrador. No fusiona ni despliega.
3. Si la rama está reservada, revisar el PR existente; si no se pudo crear el PR, abrirlo sobre esa misma rama. No borrar o forzar reservas automáticamente.
4. Verificar CI y el control de numeración. Antes de fusionar, confirmar que main sigue en el SHA base y que no hay despliegue activo. Si avanzó, reconciliar la misma reserva antes de continuar. No fusionar un PR desactualizado.
5. Una vez aprobado, fusionar el PR de publicación. Como ocurre con cualquier nuevo commit de main, el despliegue automático ejecuta CI completa, respaldo, actualización y verificación.
6. Confirmar el número y SHA en el VPS y guardar el enlace al run. No basta con un estado verde si el paso de despliegue se omitió.

## Protección y límites

El nuevo control de PR comprueba el siguiente número exacto, los archivos permitidos y la base de la publicación. Para impedir que un colaborador ignore el control, el administrador debe exigir en la protección de main el check **GALANT - Numeracion centralizada**, además de los controles CI existentes, y exigir PR actualizados. No se modifica automáticamente la configuración administrativa de GitHub.

La reserva remota es atómica entre clientes que usan el coordinador. El control de despliegue existente sigue serializando actualizaciones del VPS. No es un bloqueo global de todos los cambios en main: hasta configurar la protección y respetar la ventana de publicación, otro escritor puede avanzar main. En ese caso el mecanismo existente debe rechazar el SHA obsoleto; no se debe saltar esa protección.

La convención a partir de este cambio es aumentar el patch y usar rc1. No asignar números anteriores a nuevas publicaciones numeradas. Los cambios funcionales pueden conservar el número vigente y se identifican por su SHA. El coordinador no necesita secretos del VPS ni cambia workflows de despliegue.
