"""Kiểm thử tự cập nhật (không cần mạng): python -m pytest tests/test_update.py"""
import hashlib
import http.server
import json
import os
import sys
import threading
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veo_tool import updater, update_helper  # noqa: E402


def make_zip(path: Path, version: str, extra: dict | None = None, root: str = "veo-tool") -> Path:
    files = {
        "main.py": "print('main')\n",
        "veo_tool/__init__.py": f'__version__ = "{version}"\n',
        "veo_tool/gui.py": f"# gui {version}\n",
        "requirements.txt": "requests\n",
    }
    files.update(extra or {})
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items():
            z.writestr(f"{root}/{n}" if root else n, c)
    return path


def test_versions():
    assert updater.is_newer("1.0.1", "1.0.0")
    assert updater.is_newer("v1.1", "1.0.9")
    assert not updater.is_newer("1.0.0", "1.0.0")
    assert not updater.is_newer("0.9.3", "1.0.0")
    assert updater.is_newer("1.0.10", "1.0.9")


def test_validate_zip(tmp_path):
    good = make_zip(tmp_path / "g.zip", "1.2.0")
    assert updater.zip_version(good) == "1.2.0"
    flat = make_zip(tmp_path / "f.zip", "1.2.1", root="")
    assert updater.zip_version(flat) == "1.2.1"
    bad = tmp_path / "b.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("hello.txt", "x")
    with pytest.raises(RuntimeError):
        updater.validate_zip(bad)
    slip = make_zip(tmp_path / "s.zip", "1.0.0", extra={"../evil.py": "x"})
    with pytest.raises(RuntimeError):
        updater.validate_zip(slip)


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "www"
    root.mkdir()

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(root), **k)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_check_and_download(server, tmp_path):
    root, base = server
    z = make_zip(root / "VeoTool_v9.9.9.zip", "9.9.9")
    sha = hashlib.sha256(z.read_bytes()).hexdigest()
    (root / "VeoTool_v9.9.9.zip.sha256").write_text(f"{sha}  VeoTool_v9.9.9.zip\n")
    (root / "latest.json").write_text(json.dumps({
        "tag_name": "v9.9.9", "body": "Sửa lỗi", "html_url": base,
        "assets": [{"name": "VeoTool_v9.9.9.zip", "browser_download_url": f"{base}/VeoTool_v9.9.9.zip"},
                   {"name": "VeoTool_v9.9.9.zip.sha256", "browser_download_url": f"{base}/VeoTool_v9.9.9.zip.sha256"}]}))
    info = updater.check_latest(f"{base}/latest.json")
    assert info.version == "9.9.9" and updater.is_newer(info.version)
    seen = []
    p = updater.download(info, lambda g, t: seen.append(g))
    assert p.read_bytes() == z.read_bytes() and seen
    # mã kiểm tra sai -> báo lỗi
    (root / "VeoTool_v9.9.9.zip.sha256").write_text("0" * 64)
    with pytest.raises(RuntimeError, match="hỏng"):
        updater.download(info)


def test_check_not_found(server):
    _, base = server
    with pytest.raises(RuntimeError, match="Public"):
        updater.check_latest(f"{base}/nope.json")


def fake_app(tmp_path) -> Path:
    app = tmp_path / "app"
    (app / "veo_tool").mkdir(parents=True)
    (app / "main.py").write_text("old main")
    (app / "veo_tool" / "__init__.py").write_text('__version__ = "1.0.0"\n')
    (app / "veo_tool" / "old_only.py").write_text("stale")
    (app / "requirements.txt").write_text("requests\n")
    (app / ".venv").mkdir()
    (app / ".venv" / "keep.txt").write_text("venv")
    return app


def test_helper_applies_and_keeps_settings(tmp_path):
    app = fake_app(tmp_path)
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "settings.json").write_text('{"gemini_api_key": "AIzaSECRET"}')
    z = make_zip(tmp_path / "u.zip", "1.0.1")
    rc = update_helper.main(["--zip", str(z), "--app-dir", str(app), "--config-dir", str(cfg),
                             "--old-version", "1.0.0", "--no-relaunch", "--pid", "0"])
    assert rc == 0
    assert 'version__ = "1.0.1"' in (app / "veo_tool" / "__init__.py").read_text()
    assert not (app / "veo_tool" / "old_only.py").exists()      # file cũ không còn sót
    assert (app / ".venv" / "keep.txt").read_text() == "venv"     # thư viện giữ nguyên
    assert (cfg / "settings.json").read_text() == '{"gemini_api_key": "AIzaSECRET"}'
    res = json.loads((cfg / "update_result.json").read_text(encoding="utf-8"))
    assert res["ok"] and res["new"] == "1.0.1"


def test_helper_rolls_back_when_pip_fails(tmp_path):
    app = fake_app(tmp_path)
    cfg = tmp_path / "cfg"
    fake_py = tmp_path / "fakepy.sh"
    fake_py.write_text("#!/bin/sh\necho pip broke >&2\nexit 1\n")
    fake_py.chmod(0o755)
    z = make_zip(tmp_path / "u.zip", "1.0.2", extra={"requirements.txt": "requests\nnewlib\n"})
    rc = update_helper.main(["--zip", str(z), "--app-dir", str(app), "--config-dir", str(cfg),
                             "--python", str(fake_py), "--old-version", "1.0.0", "--no-relaunch"])
    assert rc == 1
    assert 'version__ = "1.0.0"' in (app / "veo_tool" / "__init__.py").read_text()
    assert (app / "veo_tool" / "old_only.py").exists()
    assert (app / "main.py").read_text() == "old main"
    res = json.loads((cfg / "update_result.json").read_text(encoding="utf-8"))
    assert not res["ok"] and "1.0.0" in res["message"]


def test_wait_pid_gone():
    assert update_helper.wait_pid(0)
    assert update_helper.wait_pid(999999, timeout=2)
