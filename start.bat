@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title Project Initializer
set "result=1"
set "entered="
pushd "%~dp0src" 2>nul || goto incomplete
set "entered=1"
if not exist "project_init\wizard.py" goto incomplete
if not exist "project_init\data\sources.default.json" goto incomplete
if not exist "project_init\data\manifests\agent.json" goto incomplete
if not exist "project_init\data\templates\project\README.md" goto incomplete
py -3 -I -B -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto launcher
python -I -B -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto python
echo Python 3.11 or later is required.
echo Install Python, add it to PATH, then run start.bat again.
goto done

:launcher
py -3 -E -s -B -X utf8 -m project_init.wizard
goto finished

:python
python -E -s -B -X utf8 -m project_init.wizard

:finished
set "result=%errorlevel%"
goto done

:incomplete
echo Missing project files. Keep start.bat and the entire src folder together.

:done
if defined entered popd
echo.
echo Press any key to close.
pause >nul
exit /b %result%
