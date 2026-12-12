@echo off
setlocal
cd /d "%~dp0"
set "PY=%CD%\.venv\Scripts\pythonw.exe"
if not exist "%PY%" (
 echo Revisa README.md y ejecuta Preparar.cmd.
 pause
 exit /b 1
)
start "" "%PY%" -X utf8 -m quorum.app
