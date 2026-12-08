@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title Build Mewgenics Save Editor EXE

echo [1/3] Checking PyInstaller...
python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

echo [2/3] Building single-file executable...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --name "MewgenicsSaveEditor" ^
  --add-data "web;web" ^
  --add-data "data/catalog.json;data" ^
  server.py

if errorlevel 1 (
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo [3/3] Updating release folder and zip archive...
python -c "import shutil, pathlib; r=pathlib.Path('release'); r.mkdir(exist_ok=True); d=r/'MewgenicsSaveEditor_v1.0.0'; d.mkdir(parents=True, exist_ok=True); shutil.copy2('dist/MewgenicsSaveEditor.exe', d/'MewgenicsSaveEditor.exe'); shutil.make_archive(str(d), 'zip', r, d.name)"

echo.
echo Build complete: dist\MewgenicsSaveEditor.exe
pause
