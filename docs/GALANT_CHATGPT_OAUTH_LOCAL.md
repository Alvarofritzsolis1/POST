# GALANT Personal Lab — prueba OAuth local

Este cliente de diagnóstico es experimental, separado del servidor compartido y de Messenger. Utilizar exclusivamente en el equipo personal del titular, si el uso OSS/local es elegible conforme a los términos oficiales. No copiar ni transferir tokens a GALANT ni usar cookies del navegador. No permite atender solicitudes ajenas ni alimentar entrenamiento de modelos competidores.

## Windows: cliente portátil, sin instalación
Desde [GitHub Actions](https://github.com/Alvarofritzsolis1/POST/actions/workflows/chatgpt-personal-lab.yml), elegir la ejecución aprobada del SHA revisado del PR #243 y descargar el artefacto GALANT-ChatGPT-Personal-Lab-Windows-x64. Extraer el ZIP completo en tu PC personal. Abrir galant-chatgpt-windows.cmd con doble clic; incluye el runtime Node.js 22 x64 y su licencia. El archivo BUILD-SHA.txt permite contrastar la compilación. El navegador abre automáticamente la autorización; no se requiere copiar el enlace salvo error del sistema. El titular debe confirmar uso exclusivo, autorizar la cuenta y comprobar que no se utilizarán créditos pagados antes de la única inferencia de diagnóstico. No conceder permisos de administrador. No ejecutar en Contabo o en un PC compartido. El paquete es experimental y no integra todavía una sesión en el panel web.

## Prueba desde código fuente (alternativa)
En el checkout de la rama del PR #243, con Node.js 22:
```
node --test scripts/galant_chatgpt_local_signin.test.mjs scripts/qa_chatgpt_plan_probe.test.mjs
node scripts/galant_chatgpt_local_signin.mjs
```
Abrir en el navegador del mismo PC la dirección oficial indicada, iniciar sesión y consentir. El script verifica el callback loopback, PKCE, state, nonce, firma RS256 y claims del ID token, identidad de la cuenta y scopes otorgados. No persiste access/refresh/ID tokens. Conserva únicamente identificadores de registro y hash del sujeto en ~/.galant-personal-lab/registration.json; mantener esa carpeta privada en el perfil del titular. No se implementa sesión persistente ni refresh. No compartir el enlace de autorización ni copiar resultados que contengan datos personales.

Tras autenticar, el script no ejecuta inferencia hasta confirmación explícita del titular de que no se usarán créditos de pago ni recarga. Esa confirmación no es evidencia técnica de costo cero. Se consulta el catálogo real, se elige el modelo y se ejecuta una sola prueba sintética sin fallback. Un response.completed y coincidencia del caso demuestran inferencia, no costo ni acceso a Instant. Para revocar, gestionar la autorización desde la cuenta ChatGPT.

## Pendientes
Pruebas CI del último SHA, autenticación real del titular, comprobación efectiva de costos, elegibilidad de la aplicación web remota, e integración de la interfaz con un runtime exclusivamente local. El cliente no se conecta todavía al panel web. No fusionar/desplegar como integración completa. Mantener Qwen y Messenger sin cambios.

Fuentes: https://developers.openai.com/siwc/token-sharing-open-source/sign-in ; https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference ; https://openai.com/policies/sign-in-with-chatgpt-terms/ ; formulario de interés remoto: https://openai.com/form/sign-in-with-chatgpt-interest/ .
