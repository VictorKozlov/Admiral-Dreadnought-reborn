@echo off
setlocal
pushd "%~dp0"
if not defined ADMIRAL_GAME set "ADMIRAL_GAME=D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
set "RUN=reports\campaign-grid"
"%PYTHON%" -B -m campaign.sweep --game "%ADMIRAL_GAME%" --out "%RUN%"
if errorlevel 1 goto done
"%PYTHON%" -B -m campaign.study "%RUN%" --game "%ADMIRAL_GAME%"
:done
set "code=%errorlevel%"
if "%code%"=="0" echo Results and data checks saved in "%CD%\%RUN%"
popd
if "%~1"=="" pause
exit /b %code%
