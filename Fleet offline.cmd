@echo off
setlocal
pushd "%~dp0"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
set "RUN=reports\coast-%RANDOM%-%RANDOM%"
"%PYTHON%" -B -m campaign scenarios\coast.json --variant scenarios\gradual.json --out "%RUN%"
if errorlevel 1 goto done
"%PYTHON%" -B -m campaign.replay "%RUN%\manifest.json"
:done
set "code=%errorlevel%"
if "%code%"=="0" echo Reproduced report saved in "%CD%\%RUN%"
popd
if "%~1"=="" pause
exit /b %code%
