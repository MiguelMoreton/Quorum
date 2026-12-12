@echo off
setlocal
cd /d "%~dp0.."
set "PY=%CD%\.venv\Scripts\python.exe"
"%PY%" -X utf8 -u -m pruebas.prueba_plus
pause
