@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\python.exe" (
    call install.bat
    if errorlevel 1 exit /b 1
)

echo [1/6] Validating config schema and release inputs...
call uv run python scripts\validate_config.py
if errorlevel 1 exit /b 1
call uv run python scripts\release_check.py
if errorlevel 1 exit /b 1

echo [2/6] Building the PyInstaller onedir application...
call uv run pyinstaller --noconfirm --clean AutomaticFishing.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

echo [3/6] Copying editable config, schema and templates...
if not exist "dist\AutomaticFishing\config" mkdir "dist\AutomaticFishing\config"
copy /Y "config\config.json" "dist\AutomaticFishing\config\config.json" >nul
copy /Y "config\config.schema.json" "dist\AutomaticFishing\config\config.schema.json" >nul
xcopy /E /I /Y "assets\templates" "dist\AutomaticFishing\assets\templates" >nul

echo [4/6] Running a headless check on the packaged executable...
if /I "%CI%"=="true" (
    "dist\AutomaticFishing\AutomaticFishing.exe" --check --skip-adb
) else (
    "dist\AutomaticFishing\AutomaticFishing.exe" --check
)
if errorlevel 1 (
    echo [ERROR] Packaged executable check failed.
    exit /b 1
)

echo [5/6] Cleaning runtime-generated logs and state from the release directory...
if exist "dist\AutomaticFishing\debug\maafw.log" del /F /Q "dist\AutomaticFishing\debug\maafw.log"
if exist "dist\AutomaticFishing\config\maa_option.json" del /F /Q "dist\AutomaticFishing\config\maa_option.json"

echo [6/6] Writing build manifest and auditing package privacy...
call uv run python scripts\build_manifest.py
if errorlevel 1 exit /b 1
call uv run python scripts\audit_package.py
if errorlevel 1 exit /b 1

echo.
echo Build completed: dist\AutomaticFishing\AutomaticFishing.exe
exit /b 0
