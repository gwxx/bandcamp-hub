import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable

from app.config import APP_TITLE

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
REQUIREMENTS_PATH = BASE_DIR / "requirements.txt"
REQUIREMENTS_STAMP_PATH = VENV_DIR / ".requirements.sha256"
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ensure_runtime_dirs(base_dir: Path = BASE_DIR) -> None:
    (base_dir / "app" / "static").mkdir(parents=True, exist_ok=True)
    (base_dir / "app" / "templates").mkdir(parents=True, exist_ok=True)
    (base_dir / "data").mkdir(parents=True, exist_ok=True)
    (base_dir / ".auth").mkdir(parents=True, exist_ok=True)


def compute_requirements_hash(requirements_path: Path = REQUIREMENTS_PATH) -> str:
    raw = requirements_path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _is_running_from_venv(venv_dir: Path = VENV_DIR) -> bool:
    try:
        return Path(sys.prefix).resolve() == venv_dir.resolve()
    except OSError:
        return False


def ensure_dependencies(
    requirements_path: Path = REQUIREMENTS_PATH,
    stamp_path: Path = REQUIREMENTS_STAMP_PATH,
    runner: Callable[..., object] = subprocess.run,
) -> bool:
    current_hash = compute_requirements_hash(requirements_path)
    try:
        if stamp_path.is_file() and stamp_path.read_text(encoding="utf-8").strip() == current_hash:
            return False
    except (OSError, UnicodeDecodeError):
        pass

    print("[INFO] 偵測到相依套件需安裝或更新，正在檢查並補齊套件...")
    runner(
        [sys.executable, "-m", "pip", "install", "--quiet", "-r", str(requirements_path)],
        check=True,
    )
    stamp_path.parent.mkdir(parents=True, exist_ok=True)
    stamp_path.write_text(current_hash, encoding="utf-8")
    return True


def is_port_in_use(port: int, host: str = "127.0.0.1", timeout: float = 0.05) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def is_bandcamp_hub_running(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> bool:
    url = f"http://{host}:{port}/openapi.json"
    try:
        with _LOCAL_OPENER.open(url, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return False
            payload = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    info = payload.get("info")
    return isinstance(info, dict) and info.get("title") == APP_TITLE


def resolve_launch_target(
    start_port: int = 8000,
    max_attempts: int = 20,
    port_in_use_fn: Callable[[int], bool] = is_port_in_use,
    hub_running_fn: Callable[[int], bool] = is_bandcamp_hub_running,
) -> tuple[str, int]:
    first_free_port: int | None = None
    for port in range(start_port, start_port + max_attempts):
        if port_in_use_fn(port):
            if hub_running_fn(port):
                return ("reuse", port)
        elif first_free_port is None:
            first_free_port = port

    if first_free_port is not None:
        return ("start", first_free_port)
    end_port = start_port + max_attempts - 1
    raise RuntimeError(f"在 {start_port} 至 {end_port} 間找不到可用連接埠。")


def open_browser(port: int) -> None:
    time.sleep(1.2)
    url = f"http://127.0.0.1:{port}"
    print(f"\n🚀 Bandcamp-Hub 已啟動：{url}")
    webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Bandcamp-Hub launcher")
    parser.add_argument(
        "--ensure-deps",
        action="store_true",
        help="Install requirements.txt only when missing or changed, then exit.",
    )
    args = parser.parse_args(argv)

    if args.ensure_deps:
        if not _is_running_from_venv():
            print("[ERROR] 請使用專案虛擬環境（.venv）執行 --ensure-deps，或直接啟動 start_hub.bat / start_hub.command。")
            return 1
        try:
            ensure_dependencies()
        except FileNotFoundError:
            print(f"[ERROR] 找不到相依套件清單：{REQUIREMENTS_PATH}")
            return 1
        except subprocess.CalledProcessError as exc:
            print(f"[ERROR] 相依套件安裝失敗（結束代碼 {exc.returncode}），請確認網路連線與 Python 環境後重試。")
            return exc.returncode or 1
        except OSError as exc:
            print(f"[ERROR] 讀取或寫入相依套件資訊失敗：{exc}")
            return 1
        return 0

    ensure_runtime_dirs()
    action, port = resolve_launch_target(8000)
    url = f"http://127.0.0.1:{port}"

    if action == "reuse":
        print(f"[INFO] Bandcamp-Hub 已在執行中：{url}（已為您以瀏覽器開啟）")
        webbrowser.open(url)
        return 0

    import uvicorn

    os.environ["APP_PORT"] = str(port)
    threading.Thread(target=open_browser, args=(port,), daemon=True).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
