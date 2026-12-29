# Publicación central de GALANT

Los cambios funcionales no asignan versión, pero cada nuevo commit de main inicia el despliegue automático seguro después de CI completa. Si el commit cambia las opciones del workflow manual, se ejecuta la misma CI y la publicación espera a que un operador elija el alcance. No se requiere incrementar el número para instalar correcciones. La identidad inequívoca del despliegue es el SHA servido por /api/v1/health. Una publicación numerada sigue reservando exclusivamente los tres archivos de versión y el changelog.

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

El registro usa credenciales automáticas y temporales: escritura de paquetes solo en el trabajo de promoción, lectura solo en el job de despliegue; marcadores sin datos inicializan paquetes faltantes y la promoción exige comprobar que todos son privados. La comprobación usa las consultas individuales de los cuatro paquetes (el listado de la cuenta devolvió HTTP 400 con el token de Actions). Si los paquetes no son privados o no se puede verificar su privacidad tras el marcador, no se publican imágenes de la aplicación en GHCR: el workflow transfiere los cuatro archivos ya probados directamente por SSH con host conocido, comprueba su SHA-256 e ID/commit Docker en el VPS y usa etiquetas locales ligadas al SHA y verifica sus IDs con `pull_policy: never`. Un directorio temporal privado se limpia al terminar; no se reconstruyen candidatos ni se utiliza el token de registro en la transferencia SSH. El respaldo, rollback y la verificación de la revisión servida son obligatorios en ambas rutas. Se mantiene el entorno GALANT-VPS, las credenciales SSH y el SHA exacto. El cambio del procedimiento manual requiere seleccionar el alcance full una vez después de CI; los siguientes commits ordinarios se publican automáticamente.

## Publicación independiente de Javiera

En **GALANT - Desplegar VPS (un clic)**, ejecuta el workflow sobre `main` con `scope: javiera`. El workflow ejecuta la CI completa sobre ese commit y conserva la serialización, la comprobación del SHA de `main`, el respaldo verificado, la migración y el rollback del VPS.

El alcance comprueba las diferencias contra la revisión instalada y rechaza cambios ajenos a Javiera, salvo los archivos del procedimiento de publicación.

Confirma `JAVIERA_RELEASE_SCOPE=verified` y el SHA del workflow en `/api/v1/health`. Para comprobar el editor en producción, usa un expediente autorizado en vista previa. Confirma que el campo vacío aparece identificado y que el PDF queda bloqueado hasta completarlo. Con el expediente completo, registra el tiempo de cada una de las diez vistas previas y revisa páginas, contenido y formato frente al libro autorizado.


## Compatibilidad y recuperación del VPS

Los supervisores automáticos y perfiles manuales deben usar nombres de imagen distintos.
La identidad exacta de todos los servicios en ejecución se comprueba incluso en
mantenimiento local. El rollout de Actions usa las imágenes validadas de CI y nunca
reconstruye una candidata. No se puede tratar una etiqueta mutable como respaldo.

Para VPS con una imagen huérfana, el preflight intenta primero las referencias locales
verificables y el digest previo inmutable. También puede recuperar un archivo de
rollback previamente verificado y almacenado fuera de Docker, o recuperar únicamente
los blobs locales de una imagen (config, manifiesto y capas con digest y tamaño exactos)
en un archivo OCI/Docker; no exporta el filesystem de contenedores ni datos de usuarios.
La carga debe volver a demostrar la misma identidad antes de cambiar servicios.
Si faltan los blobs o no se puede probar su identidad, la publicación se detiene.

La transferencia SSH conserva las cuatro imágenes de CI en
`/var/lib/galant-rollback-images/<commit>`, directorio privado del operador y manifiesto
que liga revisión, ID y SHA-256 de cada archivo. La generación es atómica y se comprueba
antes de detener escritores. Si no hay espacio suficiente, se cancela sin tocar servicios.
Cuando el deployment verifica la revisión exacta y todas las pruebas de producción,
se retienen las generaciones nueva/anterior y las usadas realmente por los contenedores;
la retención afecta exclusivamente archivos de imágenes reconocidos en ese directorio,
jamás volúmenes, respaldos de base de datos, datos privados u otros archivos del VPS.
La ruta del registro sigue usando digest privado inmutable y credencial temporal.

La identidad de promoción es el digest SHA-256 de los bytes de configuración del
archivo probado, no el ID local de un índice de Docker. Si una importación OCI
asigna un índice distinto, se demuestra la misma configuración y revisión mediante
el manifiesto local o el flujo de `docker image save` de la imagen identificada;
no se exportan contenedores ni volúmenes. Un archivo ambiguo se rechaza.
