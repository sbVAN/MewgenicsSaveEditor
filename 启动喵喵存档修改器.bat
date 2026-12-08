@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title Mewgenics Save Editor

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3 not found. Please install Python 3.10+.
    pause
    exit /b 1
)

python server.py %*
if errorlevel 1 (
    echo.
    echo [ERROR] Server exited with code %errorlevel%.
    pause
)
