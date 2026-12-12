# GALANT · Vercel–Contabo: diagnóstico aislado

Rama funcional independiente. No fusionar ni publicar en producción. El frontend del despliegue Vercel en esta rama usa el modo vercel-diagnostic: no monta la aplicación operativa y no pide credenciales. La función solo habilita GET en VERCEL_ENV=preview, consulta el endpoint público de salud de Contabo y devuelve un resultado mínimo; no reenvía cabeceras del cliente, cookies, parámetros, credenciales ni datos de expedientes. Sin caché, sin redirecciones y con timeout de 5 s. No crea ni modifica información del VPS. La función rechaza producción.

## Validación
- `node --test scripts/qa_vercel_diagnostic.mjs`
- `cd apps/frontend && npm ci && npm run build -- --mode vercel-diagnostic`
- En Vercel, verificar que el deployment de esta rama tenga target Preview y protección activada. Abrirlo con una cuenta autorizada y pulsar Comprobar conexión. Verificar GET 200/502, POST 405 y ausencia de endpoints operativos. No usar enlaces de acceso compartidos ni credenciales reales.

## Siguiente fase (no activada)
El backend usa cookies HttpOnly/Secure/SameSite=Strict, CSRF y PUBLIC_URL de origen único para mutaciones. No desactivar estos controles ni usar comodines para CORS. Crear QA independiente con base y documentos sintéticos, secretos propios, hostname HTTPS y PUBLIC_URL exacta del frontend QA; validar que las integraciones externas estén desactivadas. Solo después, configurar un rewrite de /api/:path* al hostname QA y comprobar cookies, revocación, permisos, CSRF, no-cache, subidas hasta 20 MB, descargas y tiempos de IA. No usar un proxy genérico de funciones para documentos por los límites de payload; validar el rewrite y sus límites reales. Messenger/BNE/correos nunca se activan en esta fase. No modificar DNS, main, versiones, VPS ni proyecto de producción. Vercel Hobby es exclusivamente evaluación personal no comercial; uso empresarial requiere plan autorizado.
