@echo off
setlocal
if not exist "%~dp0Inventory.exe" (
    echo Run Build.ps1 first, or run python guardian.py for monitoring only.
    exit /b 1
)
python -I -B "%~dp0guardian.py" --trial
if errorlevel 1 pause
