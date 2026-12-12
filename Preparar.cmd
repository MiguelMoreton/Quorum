@echo off
setlocal
cd /d "%~dp0"
echo Opciones de mantenimiento
echo 1. Crear los accesos de escritorio e Inicio
echo 2. Restaurar dependencias de la version probada
echo 3. Restaurar los modelos locales configurados
echo 4. Verificar Whisper small
echo 5. Verificar SD-Turbo
echo 6. Iniciar sesion oficial en ChatGPT para Codex
echo 7. Salir
choice /c 1234567
if errorlevel 7 exit /b 0
if errorlevel 6 goto account
if errorlevel 5 goto image
if errorlevel 4 goto audio
if errorlevel 3 goto modelos
if errorlevel 2 goto deps
.venv\Scripts\python.exe -X utf8 -m quorum.ventana_windows
if errorlevel 1 goto fail
goto end
:deps
if not exist ".venv\Scripts\python.exe" (
    uv venv --relocatable --python 3.13 .venv
    if errorlevel 1 goto fail
)
uv pip install --python .venv\Scripts\python.exe --only-binary :all: -r requirements.lock
if errorlevel 1 goto fail
call npm.cmd ci --ignore-scripts --no-fund --no-audit
if errorlevel 1 goto fail
goto end
:modelos
.venv\Scripts\python.exe -X utf8 -m quorum.descargar --configurados
if errorlevel 1 goto fail
goto end
:audio
if not exist ".venv\Scripts\python.exe" (
echo Prepara primero las dependencias con la opcion 2.
 goto end
)
.venv\Scripts\python.exe -X utf8 -m quorum.multimedia audio
if errorlevel 1 goto fail
goto end
:image
.venv\Scripts\python.exe -X utf8 -m quorum.multimedia imagen
if errorlevel 1 goto fail
goto end
:account
call node_modules\.bin\codex.cmd login
if errorlevel 1 goto fail
goto end
:fail
echo La preparacion fallo. Consulta README.md.
pause
exit /b 1
:end
pause
exit /b 0
