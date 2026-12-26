@echo off
setlocal
pushd "%~dp0"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
"%PYTHON%" -B scripts\kanban.py serve --open
set "code=%errorlevel%"
if not "%code%"=="0" pause
popd
exit /b %code%
