@echo off
rem ============================================================================
rem Retail ETL - Windows Scheduled Task helper
rem
rem Usage:
rem   schedule_task.bat                 register daily task at 02:00
rem   schedule_task.bat /time 03:30      register daily task at 03:30
rem   schedule_task.bat /uninstall       remove the scheduled task
rem
rem Prerequisites:
rem   1. Put the 6 CN_Ecommerce_Ops CSVs into data_ecommerce/
rem   2. Set the real MySQL passwords in config/project_config.py
rem   3. Run `python tools/generate_backend_logs.py` once to create data_log/
rem
rem Logs: logs/schedule_task.log (this script), logs/pyetl-*.log (the ETL program)
rem ============================================================================
setlocal

set "TASK_NAME=RetailETL_Daily"
set "RUN_TIME=02:00"

if /i "%~1"=="/uninstall" goto uninstall
if /i "%~1"=="/u" goto uninstall
if /i "%~1"=="/time" (
    if "%~2"=="" goto usage
    set "RUN_TIME=%~2"
    goto register
)
if not "%~1"=="" goto usage

:register
for %%I in ("%~dp0..") do set "PROJ_DIR=%%~fI"
set "PY_EXE=%PROJ_DIR%\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

if not exist "%PROJ_DIR%\logs" mkdir "%PROJ_DIR%\logs"
set "LOG_FILE=%PROJ_DIR%\logs\schedule_task.log"

echo Project dir : %PROJ_DIR%
echo Python      : %PY_EXE%
echo Task        : %TASK_NAME% (daily %RUN_TIME%)
echo.

schtasks /Create /TN "%TASK_NAME%" /TR "\"%PY_EXE%\" \"%PROJ_DIR%\main.py\"" /SC DAILY /ST %RUN_TIME% /F > "%LOG_FILE%" 2>&1
set "RC=%ERRORLEVEL%"
type "%LOG_FILE%"
echo.
if not "%RC%"=="0" (
    echo [FAILED] Could not create the task. See %LOG_FILE%
    echo          If access is denied, run this script as Administrator.
) else (
    echo [OK] Task registered. Check with: schtasks /Query /TN "%TASK_NAME%" /V /FO LIST
)
goto end

:uninstall
for %%I in ("%~dp0..") do set "PROJ_DIR=%%~fI"
if not exist "%PROJ_DIR%\logs" mkdir "%PROJ_DIR%\logs"
set "LOG_FILE=%PROJ_DIR%\logs\schedule_task.log"

schtasks /Delete /TN "%TASK_NAME%" /F > "%LOG_FILE%" 2>&1
set "RC=%ERRORLEVEL%"
type "%LOG_FILE%"
echo.
if not "%RC%"=="0" (
    echo [FAILED] Task not found or access denied. See %LOG_FILE%
) else (
    echo [OK] Task removed.
)
goto end

:usage
echo Usage: schedule_task.bat [/time HH:MM] ^| [/uninstall]
goto end

:end
echo.
echo ---------------------------------------------------------------------------
echo Press any key to close this window...
pause >nul
exit /b 0
