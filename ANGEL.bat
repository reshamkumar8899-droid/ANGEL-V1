@echo off
setlocal DisableDelayedExpansion
title A.N.G.E.L
cd /d "%~dp0"
rem Opens Angel with a console that shows what she does. The Angel shortcut opens her without one.
rem An update that was cut off by a power failure: the old version first.
if exist ".update\backup" if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" update.py mend
if exist ".venv\installed.txt" fc /b requirements.txt ".venv\installed.txt" >nul 2>&1 && ".venv\Scripts\python.exe" -c "" >nul 2>&1 && goto window

echo Setting up Angel. This happens only once and takes a few minutes.
rem 64-bit, a version all her parts exist for, and not the one from the Store: that one can't put files here.
set "GOOD=import sys; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13) and sys.maxsize > 2**32 and 'WindowsApps' not in sys.base_prefix))"
set "PY="
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY py -%%V -c "%GOOD%" >nul 2>&1 && set "PY=py -%%V"
if not defined PY python -c "%GOOD%" >nul 2>&1 && set "PY=python"
for %%V in (312 313 311 310) do if not defined PY "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" -c "%GOOD%" >nul 2>&1 && set PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if defined ANGEL_PYTHON set PY="%ANGEL_PYTHON%"
if not defined PY goto nopython

rem A half-finished .venv, or one whose Python was removed, is made again.
".venv\Scripts\python.exe" -m pip --version >nul 2>&1 || ".venv\Scripts\python.exe" -m ensurepip >nul 2>&1 || %PY% -m venv --clear --system-site-packages .venv
if not exist ".venv\Scripts\python.exe" goto failed
echo Step 1 of 2: her voice, her ears and her hands (about 250 MB)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --retries 8 --timeout 30 -r requirements.txt
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --retries 8 --timeout 60 -r requirements.txt
if errorlevel 1 goto failed
rem Optional: smoother audio.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --only-binary=:all: pygame >nul 2>&1 || echo Using the Windows audio player instead.
if not exist .env copy .env.example .env >nul
copy /y requirements.txt ".venv\installed.txt" >nul

:window
if /i not "%~1"=="window" ".venv\Scripts\python.exe" desk.py electron || echo Her desktop window did not download. For now she opens in your browser.
if /i "%~1"=="setup" exit /b 0
set "ANGEL_CONSOLE=yes"
rem In brackets, because an update may put another ANGEL.bat here while she is open.
(
  ".venv\Scripts\python.exe" angel.py %*
  if errorlevel 1 pause
  exit /b
)

:nopython
if /i "%~1"=="setup" echo Python was not found. & exit /b 1
echo Angel needs Python 3.12. The installer brings it by itself:
echo https://github.com/reshamkumar8899-droid/ANGEL-V1
echo Or install it from https://www.python.org/downloads/ and open this file again.
pause
exit /b 1

:failed
echo.
echo Setup did not finish. Check your internet, then open this file again.
if /i "%~1"=="setup" exit /b 1
pause
exit /b 1
