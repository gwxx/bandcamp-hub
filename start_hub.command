#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "[INFO] 正在建立 Python 虛擬環境 (.venv)..."
    if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
        echo "[ERROR] 找不到 Python 3.10+，請先安裝 Python 3.10 或更新版本。"
        exit 1
    fi
    python3 -m venv .venv || { echo "[ERROR] 建立虛擬環境失敗"; exit 1; }
fi

./.venv/bin/python run.py --ensure-deps || exit 1

echo "[INFO] 啟動 Bandcamp-Hub 本機伺服器..."
./.venv/bin/python run.py
