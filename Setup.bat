@echo off
rem Installs AeroTutor in this folder. Safe to run again: finished steps are kept.
setlocal
title AeroTutor setup
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "VENV_PYTHON=.venv\Scripts\python.exe"
set "NPM_STAMP=frontend\node_modules\.aerotutor-lock.json"
set "CHECK_PYTHON=import struct, sys; sys.exit(sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8)"
set "E8_MISSING="
set "STEP=Opening the AeroTutor folder"
pushd "%~dp0" || goto failed

echo AeroTutor setup
echo The first run downloads about 4.4 GB and needs about 8 GB of disk space.
echo.

echo [1/7] Checking Python and Node.js ...
set "PYTHON="
py -3.12 -c "%CHECK_PYTHON%" >nul 2>&1
if not errorlevel 1 set "PYTHON=py -3.12"
if defined PYTHON goto python_found
python -c "%CHECK_PYTHON%" >nul 2>&1
if not errorlevel 1 set "PYTHON=python"
if not defined PYTHON goto no_python
:python_found
node -e "const [a, b] = process.versions.node.split('.').map(Number); process.exit(a > 22 || (a === 22 && b >= 18) ? 0 : 1)" >nul 2>&1
if errorlevel 1 goto no_node
where npm >nul 2>&1
if errorlevel 1 goto no_npm

echo [2/7] Python environment and packages ...
set "STEP=Creating the Python environment"
if not exist "%VENV_PYTHON%" goto create_venv
"%VENV_PYTHON%" -m pip --version >nul 2>&1
if errorlevel 1 goto create_venv
"%VENV_PYTHON%" -c "%CHECK_PYTHON%"
if errorlevel 1 goto wrong_venv
goto packages
:create_venv
%PYTHON% -m venv .venv
if errorlevel 1 goto failed
:packages
set "STEP=Installing the Python packages"
"%VENV_PYTHON%" -m pip install --quiet -r requirements-dev.txt
if errorlevel 1 goto failed

echo [3/7] Base model (E3) and inference program. The first download can take a long time ...
set "STEP=Preparing the model"
"%VENV_PYTHON%" -m scripts.setup_local_inference --models qwen3-4b-q4
if errorlevel 1 goto failed

echo [4/7] Fine-tuned adapter (E8) ...
"%VENV_PYTHON%" -m scripts.setup_local_inference --e8-only
if not errorlevel 1 goto search_model
set "E8_MISSING=1"
echo WARNING: E8 was not installed. Setup continues, because E3 works without it.

:search_model
echo [5/7] Model for the handbook search ...
"%VENV_PYTHON%" -m scripts.setup_local_inference --embedding-only
if errorlevel 1 echo WARNING: It was not installed. Setup continues: the handbook is then searched by words only.

echo [6/7] Web page packages ...
set "STEP=Installing the web page packages"
fc /b "frontend\package-lock.json" "%NPM_STAMP%" >nul 2>&1
if not errorlevel 1 goto build
call npm --prefix frontend ci --no-audit --no-fund
if errorlevel 1 goto failed
copy /y "frontend\package-lock.json" "%NPM_STAMP%" >nul
:build
echo [7/7] Building the web page ...
set "STEP=Building the web page"
call npm --prefix frontend run build
if errorlevel 1 goto failed

echo.
echo Setup is complete. Run Start.bat to open AeroTutor.
if not defined E8_MISSING echo Both models are installed: E3, base model, and E8, aviation fine-tuned.
if not defined E8_MISSING goto done
echo.
echo WARNING: only E3, the base model, is installed. E8 could not be installed, see step 4 above.
echo Run Setup.bat again to retry, or add E8 by hand as described in docs\SETUP.md.
:done
popd
echo.
pause
exit /b 0

:no_python
echo.
echo ERROR: Python 3.12 (64-bit) was not found. Other versions are not tested.
echo Install it with:  winget install -e --id Python.Python.3.12
echo or from https://www.python.org/downloads/windows/. Then run Setup.bat again in a new window.
goto stop

:no_node
echo.
echo ERROR: Node.js 22.18 or later was not found.
echo Install it from https://nodejs.org/ and run Setup.bat again in a new window.
goto stop

:no_npm
echo.
echo ERROR: npm was not found. It is part of the Node.js installer from https://nodejs.org/.
goto stop

:wrong_venv
echo.
echo ERROR: The folder .venv uses another Python version. AeroTutor needs Python 3.12, 64-bit.
echo Rename or delete .venv, then run Setup.bat again.
goto stop

:failed
echo.
echo ERROR: This step failed: %STEP%.
echo The messages above give the reason. Often it is the internet connection, the disk space,
echo or AeroTutor still running. Correct it and run Setup.bat again: finished steps are kept.
echo More help: docs\SETUP.md

:stop
echo.
pause
exit /b 1
