@echo off
setlocal
cd /d "%~dp0"
set "CHILEBOT_NODE=%~dp0runtime\node.exe"
if not exist "%CHILEBOT_NODE%" (
  where node.exe >nul 2>&1
  if errorlevel 1 (
    echo Usa el ZIP de ChileBot para Windows con Node.js portatil incluido.
    pause
    exit /b 1
  )
  set "CHILEBOT_NODE=node.exe"
)
"%CHILEBOT_NODE%" -e "if(typeof WebSocket!=='function'||Number(process.versions.node.split('.')[0])<22)process.exit(1)"
if errorlevel 1 (
  echo No se pudo ejecutar Node.js 22 o superior.
  echo Si Windows muestra un bloqueo, comparte el mensaje exacto con soporte.
  pause
  exit /b 1
)
echo Abriendo ChileBot. Manten esta ventana abierta durante la prueba.
"%CHILEBOT_NODE%" "%~dp0app.mjs"
set "CHILEBOT_EXIT=%ERRORLEVEL%"
pause
exit /b %CHILEBOT_EXIT%
