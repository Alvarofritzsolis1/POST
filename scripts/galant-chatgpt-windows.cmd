@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0node.exe" (
  echo Falta el runtime portable. Extrae todos los archivos del ZIP oficial de GALANT.
  pause
  exit /b 1
)
"%~dp0node.exe" "%~dp0galant_chatgpt_local_signin.mjs"
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Conexion no verificada. No se habilito ninguna API de pago.
pause
exit /b %RESULT%
