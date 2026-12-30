@echo off
rem Starts AeroTutor and opens it in the browser. Run Setup.bat once before.
rem Options: Start.bat --backend cpu   Start.bat --base-only   Start.bat --no-browser
setlocal
title AeroTutor
pushd "%~dp0" || goto failed

echo AeroTutor
echo.
if not exist ".venv\Scripts\python.exe" goto no_setup
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, pydantic_settings" >nul 2>&1
if errorlevel 1 goto no_setup

".venv\Scripts\python.exe" -m scripts.start_app %*
if errorlevel 1 goto failed
popd
exit /b 0

:no_setup
echo ERROR: The Python environment is missing or incomplete. Run Setup.bat first.

:failed
echo.
echo AeroTutor is not running. Solutions for common problems are in docs\SETUP.md.
echo.
pause
exit /b 1
