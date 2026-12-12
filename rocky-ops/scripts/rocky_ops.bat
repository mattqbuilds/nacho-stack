@echo off
rem rocky-ops service control (doc 08 §3): start | stop | status
rem Binds 127.0.0.1:8420 only. Clean environment (PYTHONPATH cleared) per
rem venv hygiene rules — never inherit the Hermes shell PYTHONPATH.
setlocal EnableDelayedExpansion
set "ROOT=%~dp0.."
set "VENV=%ROOT%\.venv\Scripts"
set "DATA=%ROOT%\data"
set "PIDFILE=%DATA%\rocky_ops.pid"
if not exist "%DATA%" mkdir "%DATA%"

if /I "%~1"=="start" goto :start
if /I "%~1"=="stop" goto :stop
if /I "%~1"=="status" goto :status
echo usage: rocky_ops.bat start^|stop^|status
exit /b 1

:status
if exist "%PIDFILE%" (
  set /p PID=<"%PIDFILE%"
  echo rocky-ops pid !PID! — verify: curl http://127.0.0.1:8420/api/health
) else (
  echo rocky-ops not running ^(no pidfile^)
)
exit /b 0

:start
if exist "%PIDFILE%" (
  set /p PID=<"%PIDFILE%"
  echo already running with pid !PID!
  exit /b 0
)
cd /d "%ROOT%"
set "PYTHONPATH="
start "" /MIN cmd /c ""%VENV%\python.exe" -m uvicorn rocky_ops.main:app --host 127.0.0.1 --port 8420 >> "%DATA%\rocky_ops.log" 2>&1"
echo launched rocky-ops ^(pidfile appears within ~2s^)
exit /b 0

:stop
if not exist "%PIDFILE%" (
  echo not running
  exit /b 0
)
set /p PID=<"%PIDFILE%"
taskkill /PID !PID! /F >nul 2>&1
if exist "%PIDFILE%" del "%PIDFILE%"
echo stopped rocky-ops ^(pid !PID!^)
exit /b 0