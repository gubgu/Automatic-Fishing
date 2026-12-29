@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment is missing. Running install.bat...
    call install.bat
    if errorlevel 1 (
        echo [ERROR] Automatic installation failed. See README.md.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -m automatic_fishing %*
if errorlevel 1 (
    echo.
    echo [ERROR] The application exited with an error. See logs\assistant.log.
    pause
    exit /b 1
)
exit /b 0
