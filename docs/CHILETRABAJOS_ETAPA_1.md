# GALANT y Chiletrabajos — diagnóstico de publicación

La etapa 1 está bloqueada. La comprobación pública confirmó el canal de empleadores y la existencia de una API anunciada por Chiletrabajos. La empresa indicó que dispone de una cuenta de empleador. El escritorio compartido falló antes de que se pudiera abrir una sesión. El formulario autenticado y el envío real siguen pendientes de verificación.

## Fuentes verificadas

| Comprobación | Resultado | Fuente |
| --- | --- | --- |
| Portal oficial de empleadores | HTTP 200. La sección Integración anuncia una API para publicar ofertas, listar postulantes y exportarlos. Deriva las consultas sobre acceso a `info@chiletrabajos.cl`. | [Portal de empleadores](https://www.chiletrabajos.cl/empleadores/#service) |
| Inicio de sesión de empleadores | HTTP 200. El formulario pide usuario y contraseña e incluye reCAPTCHA Enterprise. La publicación queda detrás de la sesión de empresa. | [Inicio de sesión](https://www.chiletrabajos.cl/empleadores/welcome) |
| Formulario de publicación | Sin sesión, la consulta redirige al inicio de sesión de empleadores. | [Ruta de publicación](https://www.chiletrabajos.cl/empleadores/publicar) |
| Planes de empresa | HTTP 200. La página informa límites de publicación según el plan. La habilitación de la API para la cuenta sigue por confirmar. | [Planes de empresa](https://www.chiletrabajos.cl/empleadores/planes/landing) |

## Auditoría del ZIP de ChileBot

El ZIP contiene cinco archivos. `INICIAR.bat` comprueba Node.js 22 y ejecuta `app.mjs`. El servidor local usa solo el puerto 8766 de loopback y exige origen y token local para las acciones. Lanza Chrome o Edge con un perfil persistente separado, detecta el puerto de depuración y usa WebSocket y Chrome DevTools Protocol (CDP). La autenticación se hace en el navegador.

`portal.js` busca controles por etiquetas, texto accesible o marcador, admite radios y listas nativas y verifica los valores inmediatamente después de escribirlos. La versión del ZIP comprueba la validez del formulario, selecciona un plan gratuito si el texto coincide y pulsa el botón final por coordenadas calculadas. Los cambios de interfaz, campos dinámicos y controles ambiguos pueden detener el flujo o cambiar valores después de que el código los comprobó.

El original guarda una huella local antes de intentar el clic. El registro carece de un ID de oferta, URL, fecha y conciliación con el proveedor. Una modificación del borrador cambia la huella y un fallo antes del clic puede dejar registrado un envío que nunca ocurrió. El mensaje de éxito se deduce de una frase de la página y requiere que el usuario consulte «Ofertas creadas» para confirmarlo. El ZIP no incluye su prueba controlada ni evidencia de publicación real.

La revisión de `tools/chilebot-local/` habilita la vista previa. Revisa que los campos correspondan al mismo formulario, vuelve a leer los valores tras elegir el plan y detecta campos adicionales obligatorios. La vista previa termina con el formulario abierto y el envío pendiente. Las pruebas de Chromium reproducen el rellenado por CDP, las validaciones y la ausencia de envíos en un formulario controlado. Se conserva el arranque Windows. La ejecución en Windows y los selectores del portal autenticado requieren verificación.

## Ensayo con el formulario aportado por el usuario

El PDF impreso muestra el formulario autenticado. El HTML guardado confirma que el formulario `detalle_oferta` publica en `/empleadores/publicar` y que «Finalizar y Publicar Oferta» es un botón gestionado por JavaScript. Se ajustó el rellenado a los nombres reales de los campos, se conservan las preferencias opcionales sin selección y se comprueban la opción gratuita y el total visible de $0. El catálogo recibido repite opciones de ciudad como Santiago con el mismo valor interno. La vista previa acepta esas repeticiones y detiene el rellenado cuando el mismo texto identifica valores distintos.

El usuario indicó que la vacante de carpintero es ficticia y se usa para probar. Se ensayó el rellenado por CDP con el HTML aportado, retirando los scripts, los valores previos del formulario y los recursos externos. Chromium completó el aviso ficticio, seleccionó «Publicación Gratuita» y verificó $0 sin enviar una solicitud al portal. También aprobaron ocho pruebas automatizadas en Chromium. El código de envío del portal, su respuesta y el estado en «Ofertas creadas» quedan pendientes de una prueba con una vacante real.

La revisión del panel local muestra arriba el estado de conexión. Lo comprueba en el navegador de ChileBot por el formulario de ingreso o el control «Cerrar Sesión». Chrome o Edge administra el guardado de credenciales en su perfil. Una prueba adicional de integración comprobó los cambios de estado y el reconocimiento de la sesión simulada tras reiniciar el panel local. La autenticación y el guardado de credenciales en un equipo Windows siguen pendientes de prueba real.

El paquete para Windows incorpora «Probar con un ejemplo de carpintero». El botón abre una pestaña local y comprueba el rellenado con el mismo código de Chrome DevTools Protocol usado para la vista previa de Chiletrabajos. La prueba completa en Chromium confirmó que selecciona el plan gratuito, muestra un total de $0 y no genera solicitudes al portal. En total aprobaron diez pruebas locales. El ZIP portátil para Windows x64 incluye el binario oficial de Node.js 22 y su licencia, y funciona con Chrome o Edge. El arranque mediante `INICIAR.bat` en Windows queda pendiente de prueba en el equipo de destino.

## Referencias de GALANT

El diagnóstico se basa en `faf407e` de GALANT POST, que incluye la revisión BNE RC12. Red de Obras ya dispone de solicitudes, borradores de avisos y revisión. BNE aporta un precedente de validación del cuerpo final, registro del intento antes del envío y conciliación de resultados inciertos antes de permitir otra publicación. Los campos, catálogos y estados de Chiletrabajos se definirán con evidencia del proveedor. [Revisión de Red de Obras](https://github.com/Alvarofritzsolis1/POST/commit/9148b69) · [Base de GALANT POST](https://github.com/Alvarofritzsolis1/POST/commit/faf407eeac173b5610bc43a68c2cf4d0a70fa4b0)

## Prueba de publicación

1. Confirmar si la cuenta de empresa tiene API habilitada. Obtener del proveedor el contrato de publicación, autenticación, campos obligatorios, catálogos y consulta de estado. Si se autoriza el flujo de navegador, revisar el formulario desde una sesión abierta por el titular y pasar cualquier desafío de acceso al titular.
2. Auditar el ZIP y contrastar su flujo con el canal habilitado. Para navegador, comprobar etiquetas, roles y valores seleccionados en el formulario autenticado antes de automatizar el rellenado.
3. Preparar la vacante real aprobada, validar el cuerpo final y mostrar una vista previa. Registrar la autorización explícita asociada a esa oferta y cuenta antes del envío.
4. Enviar una vez y comprobar el aviso mediante una consulta oficial o en el panel. Contrastar el ID, el título, la empresa y el estado. Si está en moderación, conservar el estado pendiente y volver a consultar.
5. Registrar fecha y hora con zona horaria, estado, ID, URL si existe y referencia a la evidencia. Si el envío devuelve un error ambiguo o se pierde la conexión, consultar el estado en el proveedor antes de cualquier reintento.

## Demostración desde GALANT

El flujo está disponible en la rama funcional, en **Red de Obras → Chiletrabajos**, para cuentas con acceso a la revisión de publicaciones. Carga solicitudes abiertas mediante el alcance de acceso existente y descarga un aviso con los datos públicos revisados. ChileBot lo importa sin credenciales y prepara la vista previa en el navegador de empleador. Para activar el botón final, el operador tiene que confirmar el envío de la vacante real. El bot comprueba otra vez la pestaña, la sesión, el formulario, los valores y el plan gratuito con total de $0. El registro local por solicitud impide que el mismo perfil envíe el aviso otra vez.

La prueba automatizada comprueba por CDP que importar y preparar el aviso deja el envío en cero, que la confirmación activa el botón final una vez y que el registro local bloquea un intento posterior de la misma solicitud. Aprobaron la compilación de GALANT y una prueba de navegador que verificó la descarga del aviso sin exportar el detalle interno de la solicitud. La operación contra el portal real sigue pendiente de una vacante real y de confirmar el resultado en **Ofertas creadas**. El flujo se preparó en la rama funcional y requiere un despliegue autorizado para aparecer en el GALANT en uso.

## Borrador de aviso

**Carpintero/a de obra**

Buscamos carpintero/a para trabajos en obra. Las funciones propuestas incluyen interpretar medidas y planos de trabajo, dimensionar y montar elementos de madera, verificar niveles y terminaciones, y usar herramientas de carpintería siguiendo los procedimientos de seguridad de la obra.

Se propone solicitar experiencia en carpintería de obra y manejo de herramientas manuales y eléctricas. Antes de publicar, confirmar que las funciones y requisitos correspondan a la vacante, junto con la empresa, comuna, cupos, jornada, modalidad de contrato, fecha de incorporación y datos de contacto. El borrador está pendiente de aprobación.

## Estado

| Indicador | Resultado |
| --- | --- |
| Función de publicación implementada | Preparación del aviso en GALANT, importación en ChileBot y activación del botón final tras la confirmación del operador. |
| Pruebas técnicas | Once pruebas locales y compilación de GALANT aprobadas. El envío probado usa una página interceptada. |
| Prueba real | Pendiente |
| Errores críticos observados | 0 en las consultas públicas. Rellenado y envío sin evaluar. |
| Evidencia de la oferta | Pendiente de ID, estado confirmado y URL si está disponible. |
| Estado de la etapa 1 | Pendiente de una vacante real autorizada y de una sesión de empleador activa para comprobar el envío. |

Las etapas de recepción de postulantes e integración con GALANT quedan pendientes de la verificación real de la publicación.

## Publicación desde el navegador del servidor de GALANT

Esta revisión reemplaza la exportación como flujo de usuario. El administrador abre **Red de Obras → Chiletrabajos → Conectar cuenta**. GALANT muestra la pantalla del navegador de empleador del VPS. La persona titular entra y completa cualquier verificación que solicite el portal. El perfil persistente se guarda en el servidor. GALANT no guarda una copia de la contraseña.

Con la cuenta conectada, un revisor selecciona una solicitud abierta, confirma los datos de una vacante real y pulsa **Publicar en Chiletrabajos**. GALANT valida la versión y el alcance de la solicitud. El worker reutiliza el llenado de ChileBot, valida el costo de $0, lee «Ofertas creadas» y guarda un intento exclusivo por solicitud antes de activar el botón final. Tras el envío compara la lista con la lectura anterior y usa el ID del comprobante del portal cuando está disponible. GALANT muestra el ID, el enlace público y el estado que figura en la fila identificada. Si la lista previa no se puede leer, el worker detiene el envío. Si el resultado queda incierto tras el clic, se puede consultar de nuevo desde GALANT.

### Puesta en servicio controlada en el VPS

1. Esperar la publicación de `main` y verificar el commit de `/api/v1/health`. En GitHub Actions, ejecutar **GALANT - Habilitar Chiletrabajos** en esa misma revisión. Si hay varias organizaciones, usar únicamente el campo `org_id` del perfil administrador de la empresa autorizada. No enviar contraseñas ni el perfil completo.
2. El instalador prepara Node, Chrome con sandbox y Xvfb. El usuario técnico mantiene el perfil y los intentos en `/var/lib/galant-chiletrabajos`. Conservar ese directorio en los respaldos privados. El servicio escucha en un socket Unix dentro de `/opt/galant-chiletrabajos/ipc`. Solo la API de producción monta ese directorio en `/run/chiletrabajos`, en modo de solo lectura. La API mantiene la validación del token y de la organización. No abrir puertos del VPS.
3. El instalador consulta el estado y abre la pantalla de ingreso desde el contenedor de la API antes y después de la reconfiguración. El resultado `CHILETRABAJOS_CONNECTION=login` indica que falta iniciar sesión. El estado `connected` confirma una sesión activa. La activación no publica ofertas.
4. En **Red de Obras → Chiletrabajos**, conectar la cuenta de empleador y usar una solicitud real autorizada. Si queda un intento pendiente, consultar su estado antes de considerar otro envío.

Pruebas del worker: `python tools/chiletrabajos-server/test_worker.py -v` con Playwright, Chromium y Node.js 22. Se comprueban la pantalla de conexión, un envío en un portal interceptado, la identificación de una única oferta nueva y el bloqueo de repetición, incluso si el resultado es incierto.

## Comprobación de publicación en el servidor

Esta sección describe el flujo que sustituye la confirmación por título. La API compara su revisión con la del proceso que atiende el socket. Ante una discrepancia, bloquea el envío y la verificación hasta que el servicio esté sincronizado.

El navegador observa el POST del formulario de empleadores durante un único intento confirmado. Guarda el resultado de transporte, el código HTTP cuando existe, el diagnóstico, el identificador del comprobante y la hora de consulta junto al título y a los identificadores previos. No guarda el cuerpo HTTP, cookies, cabeceras ni texto libre de los errores. El título permanece en el directorio privado de intentos.

| Situación | Acción |
| --- | --- |
| El formulario se detuvo antes del clic | Corregir los datos y volver a confirmar. |
| HTTP 422 con validación visible, sin comprobante ni fila nueva | Corregir y confirmar explícitamente. El servicio vuelve a comprobar la lista y exige la referencia del intento rechazado. |
| Se perdió la respuesta, falta el comprobante o solo coincide el título | Mantener el bloqueo. Consultar el estado y contrastar con Ofertas creadas. |
| Hay comprobante y coincide el ID nuevo con el título y estado del listado | Mostrar el estado del portal. Solo un estado activo reconocido habilita el enlace público. |
| Aviso en revisión, rechazado, inactivo o de estado desconocido | Consultar de nuevo por el ID registrado. No se envía otra oferta. |
| Registro histórico confirmado solo por título | Mantener la reserva y pedir comprobación manual. No reutilizar un enlace sin verificar. |

La comprobación de un recibo tardío requiere que siga abierta la pestaña original del intento y que el servicio no se haya reiniciado. Las consultas de ofertas con comprobante guardado sobreviven al reinicio. Si el portal cambia su ruta de envío, usa una pantalla de verificación o devuelve un estado desconocido, conservar el registro y revisar la cuenta de empleador. No eliminar los intentos para forzar un envío.

### Despliegue y evidencias

El despliegue de GALANT actualiza al final el servicio privado ya configurado y activo, bajo el mismo bloqueo del VPS. Conserva el perfil y la organización. Antes del cambio archiva los intentos en el directorio privado de respaldos de Chiletrabajos. Ante un fallo, el instalador restaura la unidad anterior y la actualización de GALANT aplica su procedimiento de reversión.

Comprobar que el registro del despliegue contiene `CHILETRABAJOS_WORKER_COMMIT`, `CHILETRABAJOS_SYNC=ok COMMIT` y la salud de GALANT con el mismo SHA. `CHILETRABAJOS_SYNC=not_active` indica que se omitió la sincronización. La activación inicial conserva el procedimiento manual. Una comprobación de solo lectura del portal verifica pantallas y sesión, sin demostrar que se haya creado una oferta.

Las pruebas de CI usan Chromium y respuestas interceptadas. Ejecutar desde la raíz con Node 22, Playwright, Chromium y las dependencias del frontend instaladas.

```sh
node --test tools/chiletrabajos-server/submission.test.mjs
python tools/chiletrabajos-server/test_worker.py -v
python tools/chiletrabajos-server/qa_submission.py
python scripts/qa_chiletrabajos_ui.py
(cd apps/backend && python -m pytest -q tests/test_network_chiletrabajos.py)
```
