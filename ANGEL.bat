@echo off
setlocal
title A.N.G.E.L
cd /d "%~dp0"
if exist ".venv\installed.txt" fc /b requirements.txt ".venv\installed.txt" >nul 2>&1 && ".venv\Scripts\python.exe" -c "" >nul 2>&1 && goto run

echo Setting up Angel. This happens only once and takes a few minutes.
echo.
set "PY="
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY py -%%V -c "" >nul 2>&1 && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

rem A half-finished .venv, or one whose Python was removed, is made again.
".venv\Scripts\python.exe" -m pip --version >nul 2>&1 || %PY% -m venv --clear --system-site-packages .venv
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto failed
rem Optional: smoother audio.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --only-binary=:all: pygame || echo Using the Windows audio player instead.
if not exist .env copy .env.example .env >nul
copy /y requirements.txt ".venv\installed.txt" >nul

:run
if /i "%~1"=="window" goto start
if exist "overlay\node_modules\electron\dist\electron.exe" goto start
where npm >nul 2>&1 || goto nonode
echo Putting Angel on your desktop. This happens only once.
pushd overlay
call npm install --no-fund --no-audit
if not exist "node_modules\electron\dist\electron.exe" call node node_modules\electron\install.js
popd
goto start

:nonode
echo To have Angel walk around on your desktop, install Node.js from https://nodejs.org/
echo and open this file again. For now she opens in a window.

:start
if /i "%~1"=="setup" exit /b 0
".venv\Scripts\python.exe" angel.py %*
if errorlevel 1 pause
exit /b

:nopython
if /i "%~1"=="setup" echo Python was not found. & exit /b 1
echo Angel needs Python. Install it from https://www.python.org/downloads/
echo Tick "Add Python to PATH" while installing, then open this file again.
start "" https://www.python.org/downloads/
pause
exit /b 1

:failed
echo.
echo Setup did not finish. Check your internet, then open this file again.
if /i "%~1"=="setup" exit /b 1
pause
exit /b 1
