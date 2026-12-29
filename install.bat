@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"

where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] uv was not found.
    echo Install uv as described in README.md, then run install.bat again.
    exit /b 1
)

echo [1/2] Installing locked dependencies...
call uv sync --frozen
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Read the message above.
    exit /b 1
)

echo [2/2] Running required environment checks...
".venv\Scripts\python.exe" -m automatic_fishing --check
if errorlevel 1 (
    echo [ERROR] Environment checks failed.
    exit /b 1
)

echo.
echo Installation and checks completed. You can now run start.bat.
exit /b 0
