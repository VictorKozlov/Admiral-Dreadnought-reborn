@echo off
setlocal
pushd "%~dp0"
if not defined ADMIRAL_GAME set "ADMIRAL_GAME=D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
set "RUN=reports\ai-budgets-%RANDOM%-%RANDOM%"
"%PYTHON%" -B -m campaign scenarios\installed.json --game "%ADMIRAL_GAME%" --variant scenarios\ai-budgets.json --out "%RUN%"
set "code=%errorlevel%"
if "%code%"=="0" echo Report saved in "%CD%\%RUN%"
popd
if "%~1"=="" pause
exit /b %code%
