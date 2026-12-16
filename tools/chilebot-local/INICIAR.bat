@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>&1
if errorlevel 1 (
  echo Instala Node.js 22 o superior desde https://nodejs.org y vuelve a ejecutar este archivo.
  pause
  exit /b 1
)
node -e "if(typeof WebSocket!=='function'||Number(process.versions.node.split('.')[0])<22)process.exit(1)"
if errorlevel 1 (
  echo Actualiza Node.js a la version 22 o superior.
  pause
  exit /b 1
)
echo Cuando veas "Listo" en el panel, abre Chiletrabajos desde ahi.
node app.mjs
pause
