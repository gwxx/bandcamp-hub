import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import run as run_mod

REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeHttpResponse:
    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TestLauncher(unittest.TestCase):
    def test_compute_requirements_hash_normalizes_line_endings(self):
        with tempfile.TemporaryDirectory() as tmp:
            lf_file = Path(tmp) / "req_lf.txt"
            crlf_file = Path(tmp) / "req_crlf.txt"
            lf_file.write_bytes(b"fastapi>=0.110\nuvicorn>=0.27\n")
            crlf_file.write_bytes(b"fastapi>=0.110\r\nuvicorn>=0.27\r\n")
            self.assertEqual(
                run_mod.compute_requirements_hash(lf_file),
                run_mod.compute_requirements_hash(crlf_file),
            )

    def test_ensure_dependencies_skips_when_stamp_matches_and_updates_on_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            req_path = Path(tmp) / "requirements.txt"
            stamp_path = Path(tmp) / ".venv" / ".requirements.sha256"
            req_path.write_text("fastapi==0.115.0\n", encoding="utf-8")
            runner = MagicMock()

            installed = run_mod.ensure_dependencies(req_path, stamp_path, runner=runner)
            self.assertTrue(installed)
            runner.assert_called_once_with(
                [sys.executable, "-m", "pip", "install", "--quiet", "-r", str(req_path)],
                check=True,
            )
            self.assertTrue(stamp_path.is_file())

            runner.reset_mock()
            installed_again = run_mod.ensure_dependencies(req_path, stamp_path, runner=runner)
            self.assertFalse(installed_again)
            runner.assert_not_called()

            req_path.write_text("fastapi==0.116.0\n", encoding="utf-8")
            installed_after_change = run_mod.ensure_dependencies(req_path, stamp_path, runner=runner)
            self.assertTrue(installed_after_change)
            runner.assert_called_once()

    def test_ensure_dependencies_recovers_from_corrupt_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            req_path = Path(tmp) / "requirements.txt"
            stamp_path = Path(tmp) / ".venv" / ".requirements.sha256"
            req_path.write_text("fastapi==0.115.0\n", encoding="utf-8")
            stamp_path.parent.mkdir(parents=True, exist_ok=True)
            stamp_path.write_bytes(b"\xff\xfe\x00invalid-utf8")
            runner = MagicMock()

            self.assertTrue(run_mod.ensure_dependencies(req_path, stamp_path, runner=runner))
            runner.assert_called_once()
            self.assertEqual(
                stamp_path.read_text(encoding="utf-8"),
                run_mod.compute_requirements_hash(req_path),
            )

    def test_ensure_dependencies_does_not_write_stamp_when_pip_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            req_path = Path(tmp) / "requirements.txt"
            stamp_path = Path(tmp) / ".venv" / ".requirements.sha256"
            req_path.write_text("bad-pkg\n", encoding="utf-8")

            def fail_runner(*_args, **_kwargs):
                raise subprocess.CalledProcessError(1, "pip")

            with self.assertRaises(subprocess.CalledProcessError):
                run_mod.ensure_dependencies(req_path, stamp_path, runner=fail_runner)
            self.assertFalse(stamp_path.exists())

    def test_is_bandcamp_hub_running_verifies_openapi_title_and_bypasses_proxy(self):
        hub_body = json.dumps({"info": {"title": run_mod.APP_TITLE, "version": "3.3.0"}}).encode("utf-8")
        other_body = json.dumps({"info": {"title": "Other FastAPI App", "version": "0.1.0"}}).encode("utf-8")
        null_info_body = json.dumps({"info": None}).encode("utf-8")

        # Confirm module-level opener omits ProxyHandler even if HTTP_PROXY is set
        import urllib.request

        self.assertFalse(any(isinstance(h, urllib.request.ProxyHandler) for h in run_mod._LOCAL_OPENER.handlers))
        with patch.dict("os.environ", {"HTTP_PROXY": "http://127.0.0.1:9999"}):
            bypass_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            self.assertFalse(any(isinstance(h, urllib.request.ProxyHandler) for h in bypass_opener.handlers))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(hub_body)):
            self.assertTrue(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(hub_body, status=503)):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(other_body)):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(null_info_body)):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(b"[]")):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", return_value=_FakeHttpResponse(b"not-json")):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

        with patch.object(run_mod._LOCAL_OPENER, "open", side_effect=OSError("refused")):
            self.assertFalse(run_mod.is_bandcamp_hub_running(8000))

    def test_resolve_launch_target_reuses_existing_hub_even_behind_other_app(self):
        # Other app occupies 8000, Bandcamp-Hub runs on 8001 -> reuse 8001
        action, port = run_mod.resolve_launch_target(
            start_port=8000,
            max_attempts=5,
            port_in_use_fn=lambda p: p in {8000, 8001},
            hub_running_fn=lambda p: p == 8001,
        )
        self.assertEqual((action, port), ("reuse", 8001))

        # 8000 became free later, Bandcamp-Hub still runs on 8001 -> still reuse 8001
        action, port = run_mod.resolve_launch_target(
            start_port=8000,
            max_attempts=5,
            port_in_use_fn=lambda p: p == 8001,
            hub_running_fn=lambda p: p == 8001,
        )
        self.assertEqual((action, port), ("reuse", 8001))

        # Other app occupies 8000, no Bandcamp-Hub running -> start on 8001
        action, port = run_mod.resolve_launch_target(
            start_port=8000,
            max_attempts=5,
            port_in_use_fn=lambda p: p == 8000,
            hub_running_fn=lambda _p: False,
        )
        self.assertEqual((action, port), ("start", 8001))

        # All ports occupied by other apps -> RuntimeError with inclusive upper bound
        with self.assertRaises(RuntimeError) as ctx:
            run_mod.resolve_launch_target(
                start_port=8000,
                max_attempts=3,
                port_in_use_fn=lambda _p: True,
                hub_running_fn=lambda _p: False,
            )
        self.assertIn("8000 至 8002", str(ctx.exception))

    def test_main_ensure_deps_guards_and_error_exit_codes(self):
        with (
            patch("run._is_running_from_venv", return_value=False),
            patch("run.ensure_dependencies") as ensure_mock,
            patch("sys.stdout", new_callable=io.StringIO) as buf,
        ):
            self.assertEqual(run_mod.main(["--ensure-deps"]), 1)
            ensure_mock.assert_not_called()
            self.assertIn(".venv", buf.getvalue())

        with (
            patch("run._is_running_from_venv", return_value=True),
            patch("run.ensure_dependencies", return_value=False) as ensure_mock,
        ):
            self.assertEqual(run_mod.main(["--ensure-deps"]), 0)
            ensure_mock.assert_called_once()

        with (
            patch("run._is_running_from_venv", return_value=True),
            patch("run.ensure_dependencies", side_effect=FileNotFoundError("requirements.txt")),
            patch("sys.stdout", new_callable=io.StringIO) as buf,
        ):
            self.assertEqual(run_mod.main(["--ensure-deps"]), 1)
            self.assertIn("找不到相依套件清單", buf.getvalue())

        with (
            patch("run._is_running_from_venv", return_value=True),
            patch("run.ensure_dependencies", side_effect=subprocess.CalledProcessError(2, "pip")),
            patch("sys.stdout", new_callable=io.StringIO) as buf,
        ):
            self.assertEqual(run_mod.main(["--ensure-deps"]), 2)
            self.assertIn("結束代碼 2", buf.getvalue())

    def test_main_reuse_opens_browser_and_skips_uvicorn(self):
        with (
            patch("run.ensure_runtime_dirs"),
            patch("run.resolve_launch_target", return_value=("reuse", 8001)),
            patch("run.webbrowser.open") as open_mock,
            patch("sys.stdout", new_callable=io.StringIO) as buf,
        ):
            self.assertEqual(run_mod.main([]), 0)
            open_mock.assert_called_once_with("http://127.0.0.1:8001")
            self.assertIn("http://127.0.0.1:8001", buf.getvalue())

    def test_launcher_scripts_contracts_and_strict_line_endings(self):
        bat_bytes = (REPO_ROOT / "start_hub.bat").read_bytes()
        cmd_bytes = (REPO_ROOT / "start_hub.command").read_bytes()

        # Windows batch must be pure CRLF; macOS bash script must be pure LF
        bat_without_crlf = bat_bytes.replace(b"\r\n", b"")
        self.assertIn(b"\r\n", bat_bytes)
        self.assertNotIn(b"\n", bat_without_crlf)
        self.assertNotIn(b"\r", bat_without_crlf)

        self.assertNotIn(b"\r", cmd_bytes)

        bat_text = bat_bytes.decode("utf-8")
        cmd_text = cmd_bytes.decode("utf-8")

        self.assertIn("py -3", bat_text)
        self.assertIn("run.py --ensure-deps", bat_text)
        self.assertNotIn("--upgrade pip", bat_text)
        self.assertNotIn("%errorlevel%", bat_text.lower())

        self.assertTrue(cmd_text.startswith("#!/usr/bin/env bash\n"))
        self.assertIn("run.py --ensure-deps", cmd_text)
        self.assertNotIn("--upgrade pip", cmd_text)


if __name__ == "__main__":
    unittest.main()
