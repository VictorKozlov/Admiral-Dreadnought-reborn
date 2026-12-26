@echo off
setlocal
pushd "%~dp0"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
set "RUN=reports\campaign-%RANDOM%-%RANDOM%"
"%PYTHON%" -B -m campaign scenarios\strait.json --variant scenarios\buffer.json --out "%RUN%"
set "code=%errorlevel%"
if "%code%"=="0" echo Report saved in "%CD%\%RUN%"
popd
if "%~1"=="" pause
exit /b %code%
