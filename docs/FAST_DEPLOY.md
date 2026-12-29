# GALANT Fast Deploy

La rama es funcional. No reserva versión. No integrar sin completar la revisión de credenciales, pruebas, costos y recuperación. Se mantiene el procedimiento de COORDINACION_PUBLICACIONES.md. Al cambiar el flujo manual, la primera integración exige escoger el alcance de la publicación.

## Línea base de GitHub Actions

Tiempos en segundos, desde la creación del run hasta su última actualización. El backend y QA son trabajos simultáneos, por lo que sus tiempos no se suman. El paso VPS incluye la preparación de SSH y las verificaciones finales. El último caso se presenta aparte para no mezclar la demora entre intentos con el tiempo de trabajo.

| Run de publicación | Total | Backend | QA aislada | VPS |
|---|---:|---:|---:|---:|
| [51636681102](https://github.com/Alvarofritzsolis1/POST/actions/runs/51636681102) | 2013 | 1773 | 371 | 214 |
| [51430674434](https://github.com/Alvarofritzsolis1/POST/actions/runs/51430674434) | 2347 | 1966 | 349 | 331 |
| [51411281846](https://github.com/Alvarofritzsolis1/POST/actions/runs/51411281846) | 1924 | 1713 | 405 | 185 |
| [51373219317](https://github.com/Alvarofritzsolis1/POST/actions/runs/51373219317) | 2239 | 2042 | 362 | 175 |
| [51342799622](https://github.com/Alvarofritzsolis1/POST/actions/runs/51342799622) | 2071 | 1851 | 400 | 196 |
| Mediana al primer intento | 2071 | 1851 | 371 | 196 |
| [52344432513, dos intentos](https://github.com/Alvarofritzsolis1/POST/actions/runs/52344432513) | 5968 | 1754 | 427 | 380 |

El primer backend del último run quedó cancelado a los 2417 s. Sobre el mismo SHA, la [CI directa](https://github.com/Alvarofritzsolis1/POST/actions/runs/52344432494) terminó en 1981 s. Los dos pytest completos exitosos registraron 2311 aprobados, 3 omitidos y 160 subpruebas. No había un informe histórico de cobertura de líneas.

## Validación y medición

- En main, el flujo automático llama una sola vez a la CI completa. El botón manual exige CI sobre su propio SHA. Se mantienen los controles de seguridad y las comprobaciones especializadas independientes. Solo se cancela una validación sustituida dentro del mismo PR.
- Cada grupo de pytest tiene su propio ejecutor y PostgreSQL. Cada módulo queda íntegro. Se asigna primero el más lento al grupo con menos tiempo acumulado. Para módulos nuevos se usa la cantidad de casos como peso inicial.
- El informe backend-report incluye la lista de pruebas, resultados, cobertura de líneas, tiempos por grupo y ci_durations.json. Para recalibrar, revisar el archivo de una ejecución válida, copiarlo a scripts/ci_durations.json mediante PR y comparar el grupo más lento con la mediana. No se ejecuta código descargado de otro PR.
- El inventario independiente usa collect-only. Se rechazan grupos incompletos, casos duplicados, SHA distintos, omisiones nuevas y pruebas fallidas. Las únicas omisiones previstas son dos variantes SQLite que exigen bloqueo PostgreSQL y una prueba opcional con Excel privado. La QA usa datos sintéticos.
- ci-metrics registra tiempo de pared, duración del intento, pasos y minutos de ejecutor redondeados. La estimación de cómputo para ejecutores estándar en repositorios públicos es cero. Para otras condiciones configurar GALANT_LINUX_USD_PER_MINUTE. No incluye almacenamiento, red, infraestructura ni facturación contractual.
- Comparar varios runs del mismo tipo con el mismo código de aplicación. Revisar los pasos CACHED de BuildKit y los aciertos de setup-python y setup-node. No eliminar cachés compartidas para inducir una prueba fría. El tiempo de PR no equivale al de publicación.
- El actualizador registra tiempos de respaldo, restauración, migración, imágenes, despliegue y recuperación. GALANT_HEALTH muestrea el proxy local cada 0,5 s con timeout de 1 s. No mide DNS ni conectividad externa. GALANT_RESOURCES toma dos muestras del host. Las cifras del ejecutor de pruebas se guardan por grupo.

## Promoción y recuperación

Las imágenes se compilan desde el checkout sin credenciales persistentes. El intercambio entre trabajos utiliza archivos temporales comprimidos con suma SHA-256, ID de imagen, etiqueta de revisión y retención de un día. No incluir secretos ni datos privados en esos artefactos. Los cuatro paquetes de GHCR son privados bajo Alvarofritzsolis1 con los nombres galant-backend, galant-frontend, galant-cpu-lora y galant-cpu-2b.

El trabajo de promoción, protegido por GALANT-VPS y autorizado solo después de la CI completa de main, solicita el GITHUB_TOKEN temporal con contents:read y packages:write. Si falta un paquete, publica primero exclusivamente un marcador FROM scratch sin datos ni código de aplicación; GitHub crea paquetes nuevos como privados. Se exige que los cuatro paquetes sean privados y del propietario correcto antes de cargar cualquier candidato real y se verifica nuevamente la privacidad antes y después de cada promoción. Si el API no permite comprobarlo, se detiene sin usar una ruta alternativa. El token no se copia al VPS ni se almacena.

El trabajo posterior de despliegue solicita su propio GITHUB_TOKEN con contents:read y packages:read. Lo transmite exclusivamente por la entrada estándar del SSH verificado al host, autentica Docker en un directorio temporal de permisos restrictivos y elimina este directorio tanto al terminar como al fallar. Los pulls de otros registros conservan su configuración original. Las credenciales SSH y la huella conocida siguen siendo obligatorias. No es necesario configurar GALANT_REGISTRY_TOKEN ni un PAT duradero; los tokens de los trabajos expiran automáticamente. No se modifica la visibilidad de paquetes preexistentes ni se eliminan paquetes.

Revisar la política de costes vigente de GitHub antes de cambiar el mecanismo de almacenamiento. Al implementar esta ruta, GitHub documenta que el almacenamiento y ancho de banda del Container Registry son gratuitos (https://docs.github.com/en/billing/concepts/product-billing/github-packages). No hay reconstrucción alternativa en despliegues de GitHub.

Tras aprobar CI se confirma main, se promueven los binarios y se verifica que el manifiesto del registro identifica la configuración probada. El VPS recibe los digests mediante SSH, comprueba el SHA y descarga antes de detener escritores. Compose usa las imágenes locales fijadas por digest. Los servicios de aplicación que comparten imagen se actualizan juntos. La API y el trabajador de entrenamiento requieren el SHA nuevo aunque el cambio sea documental. El respaldo exige inmovilizar escritores. La base, el proxy y los volúmenes se conservan en una actualización normal sin cambios de configuración.

El rollback fija etiquetas locales a partir de los contenedores estables antes de cambiar el checkout. Usa el Compose anterior sin pull ni build y verifica la salud del SHA anterior. Las migraciones deben ser aditivas y retrocompatibles. La recuperación automática no restaura una copia sobre la base activa. Si falla la salud después de recuperar el código, detener la publicación y escalar para revisar el respaldo y la migración sin sobrescribir datos.

El ensayo QA valida el rechazo de una huella de respaldo inválida, un arranque con salida 42 y la recuperación de la imagen local con datos sintéticos. No demuestra recuperación entre dos versiones reales en el VPS. Las pruebas unitarias del trap comprueban la secuencia con comandos simulados.

El documento galancito-local-qwen17.md describe 6 CPU y 11 GiB. Los límites de los dos supervisores CPU suman 10 GiB y Ollama tiene sus propias reservas. No se ha medido la capacidad libre actual en carga. No duplicar el stack ni ejecutar dos escritores a la vez. Evaluar dos instancias de solo lectura detrás del proxy únicamente después de medir RAM, CPU, disco, conexiones y compatibilidad de esquema.

## Primera calibración

El [run 52381307834](https://github.com/Alvarofritzsolis1/POST/actions/runs/52381307834) terminó en 767 s con fallo de identidad al cargar el backend en la QA de Ubuntu 26.04. El mismo archivo superó las comprobaciones en los siete ejecutores Ubuntu 24.04. El backend consolidado fue satisfactorio con 2311 aprobados, 160 subpruebas y las tres omisiones previstas. Se registraron 33000 de 39840 líneas ejecutables (82,8313 %). Esta es la primera referencia de cobertura, posterior a la partición. El siguiente ensayo unifica los ejecutores, exige ese mínimo, usa los tiempos medidos de los 161 módulos y distribuye la carga en ocho grupos.

## Ensayo con ocho grupos

El [run 52383624883](https://github.com/Alvarofritzsolis1/POST/actions/runs/52383624883) aprobó los 24 trabajos del candidato de integración `cac813f0cfe84ba90aec3f684655b5bdd6c9397f` con JAVIERA #297. Tardó 785 s, incluidas las colas. La mediana de las cinco CI de PR aprobadas al primer intento inmediatamente anteriores a esta rama fue 1522 s. El ahorro observado de 737 s equivale al 48,4 %. Las revisiones de aplicación difieren entre muestras.

| CI histórica de PR | Segundos | Minutos de ejecutor redondeados por trabajo |
|---|---:|---:|
| [52378814136](https://github.com/Alvarofritzsolis1/POST/actions/runs/52378814136) | 1522 | 50 |
| [52368976148](https://github.com/Alvarofritzsolis1/POST/actions/runs/52368976148) | 1485 | 49 |
| [52367497625](https://github.com/Alvarofritzsolis1/POST/actions/runs/52367497625) | 1480 | 54 |
| [52333101497](https://github.com/Alvarofritzsolis1/POST/actions/runs/52333101497) | 2272 | 65 |
| [51647688902](https://github.com/Alvarofritzsolis1/POST/actions/runs/51647688902) | 2237 | 63 |

- La ejecución sumó 86 minutos redondeados por trabajo, frente a una mediana anterior de 54. Las cuatro imágenes comprimidas ocuparon 960291123 bytes. Revaluar el volumen de caché y almacenamiento antes de activar el registro privado.
- Backend y frontend pasaron de 141 y 79 s en la calibración a 71 y 64 s con reutilización de capas. El último grupo esperó 287 s después de completar las imágenes. El grupo de mayor duración ocupó 374 s con preparación incluida.
- El inventario reconcilió 2315 casos, con 2312 aprobados, tres omisiones previstas, cero fallos y 160 subpruebas. La cobertura fue de 33106 sobre 39957 líneas (82,85 %). La memoria máxima de los procesos pytest varió entre 297484 y 613192 KiB. La suma de tiempo de CPU de esos procesos fue 2688 s.
- La [QA de navegador](https://github.com/Alvarofritzsolis1/POST/actions/runs/52383624883/job/162031434871) terminó en 339 s. Recuperar la API local y comprobar la persistencia tomó 5 s. El paso completo, con migración rechazada y comprobación posterior en Chromium, tomó 14 s. La prueba usa la misma imagen estable con un comando de inicio deliberadamente defectuoso. No se ha ejercitado la promoción real a GHCR ni el rollback entre versiones del VPS.
