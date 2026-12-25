@echo off
chcp 65001 >nul
title Bandcamp Hub Launcher

cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto venv_ready

echo [INFO] 正在建立 Python 虛擬環境 (.venv)...
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] 找不到 Python 3.10+，請確認系統已安裝 Python 3.10+ 並勾選 Add python.exe to PATH。
        pause
        exit /b 1
    )
    python -m venv .venv
)
if errorlevel 1 (
    echo [ERROR] 無法建立虛擬環境，請確認系統已安裝 Python 3.10+。
    pause
    exit /b 1
)

:venv_ready
call .\.venv\Scripts\python.exe run.py --ensure-deps
if errorlevel 1 (
    pause
    exit /b 1
)

echo [INFO] 啟動 Bandcamp-Hub 本機伺服器...
call .\.venv\Scripts\python.exe run.py

if errorlevel 1 (
    echo [ERROR] 伺服器異常終止。
    pause
)
