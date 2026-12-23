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
rem Logs: logs/pyetl-YYYYMMDD-HH.log (created by the ETL program itself)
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

echo Project dir : %PROJ_DIR%
echo Python      : %PY_EXE%
echo Task        : %TASK_NAME% (daily %RUN_TIME%)

schtasks /Create /TN "%TASK_NAME%" /TR "\"%PY_EXE%\" \"%PROJ_DIR%\main.py\"" /SC DAILY /ST %RUN_TIME% /F
if errorlevel 1 (
    echo [FAILED] Could not create the task. If access is denied, run as Administrator.
    exit /b 1
)
echo [OK] Task registered. Check with: schtasks /Query /TN "%TASK_NAME%" /V /FO LIST
exit /b 0

:uninstall
schtasks /Delete /TN "%TASK_NAME%" /F
if errorlevel 1 (
    echo [FAILED] Task not found or access denied.
    exit /b 1
)
echo [OK] Task removed.
exit /b 0

:usage
echo Usage: schedule_task.bat [/time HH:MM] ^| [/uninstall]
exit /b 1
