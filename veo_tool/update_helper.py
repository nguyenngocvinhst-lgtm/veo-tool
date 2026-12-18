"""Trình cập nhật chạy riêng (chỉ dùng thư viện chuẩn của Python).

Được tool chép ra thư mục tạm rồi chạy. Nó:
1. đợi tool thoát hẳn,
2. giải nén bản mới, cất bản cũ vào <thư mục tool>/_update_backup,
3. chép bản mới vào (giữ nguyên .venv; cài đặt ở %APPDATA%\\VeoTool không bị đụng),
4. nếu requirements.txt thay đổi thì cài thêm thư viện,
5. lỗi ở bất kỳ bước nào thì trả lại bản cũ,
6. mở lại tool và ghi kết quả để tool báo cho người dùng.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

KEEP = {".venv", "venv", "_update_backup", "__pycache__", ".git", "releases"}
LOG: Path | None = None


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    if LOG:
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    try:
        print(line, flush=True)
    except Exception:
        pass


def wait_pid(pid: int, timeout: float = 120) -> bool:
    if pid <= 0:
        return True
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not h:
            return True  # tiến trình đã thoát
        try:
            return k.WaitForSingleObject(h, int(timeout * 1000)) == 0
        finally:
            k.CloseHandle(h)
    end = time.time() + timeout
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.3)
    return False


def retry(fn, *a, tries: int = 10):
    for i in range(tries):
        try:
            return fn(*a)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(1)  # phần mềm diệt virus / Explorer đang giữ file


def remove(p: Path) -> None:
    if p.is_dir() and not p.is_symlink():
        retry(shutil.rmtree, p)
    elif p.exists():
        retry(p.unlink)


def copy_item(src: Path, dst: Path) -> None:
    if src.is_dir():
        retry(shutil.copytree, src, dst)
    else:
        retry(shutil.copy2, src, dst)


def _pip(python: str, app: Path, *args):
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # không hiện cửa sổ
    return subprocess.run([python, "-m", "pip", "--disable-pip-version-check", *args],
                          cwd=str(app), capture_output=True, text=True, **kw)


def run_pip(python: str, app: Path) -> None:
    req = app / "requirements.txt"
    if not req.exists():
        return
    log("Cài/cập nhật thư viện (requirements.txt thay đổi)...")
    frozen = ""
    try:
        f = _pip(python, app, "freeze")
        frozen = f.stdout if f.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        pass
    r = _pip(python, app, "install", "-q", "-r", str(req))
    log((r.stdout or "")[-2000:])
    if r.returncode != 0:
        if frozen.strip():  # trả thư viện về đúng như trước khi cập nhật
            log("Trả thư viện về như cũ...")
            snap = Path(tempfile.mkdtemp(prefix="veotool_freeze_")) / "before.txt"
            snap.write_text(frozen, encoding="utf-8")
            back = _pip(python, app, "install", "-q", "-r", str(snap))
            log(f"  pip trả lại: mã {back.returncode}")
        raise RuntimeError("Cài thư viện lỗi:\n" + (r.stderr or "")[-1500:])


def relaunch(python: str, app: Path) -> None:
    py = Path(python)
    if os.name == "nt":
        w = py.with_name("pythonw.exe")
        if w.exists():
            py = w
    kw = {"cwd": str(app), "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200
    else:
        kw["start_new_session"] = True
    subprocess.Popen([str(py), str(app / "main.py")], **kw)
    log("Đã mở lại tool.")


def apply_update(zip_path: Path, app: Path, python: str, skip_pip: bool = False) -> str:
    stage = Path(tempfile.mkdtemp(prefix="veotool_stage_"))
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            parts = n.replace("\\", "/").split("/")
            if n.startswith("/") or ".." in parts or ":" in n:
                raise RuntimeError(f"Đường dẫn không an toàn trong zip: {n}")
        z.extractall(stage)
    roots = [p for p in [stage, *[d for d in stage.iterdir() if d.is_dir()]] if (p / "main.py").exists()]
    if not roots or not (roots[0] / "veo_tool" / "__init__.py").exists():
        raise RuntimeError("File zip không phải bản Veo Tool.")
    new = roots[0]
    items = [p for p in new.iterdir() if p.name not in KEEP]

    backup = app / "_update_backup"
    if backup.exists():
        remove(backup)
    backup.mkdir()
    old_req = (app / "requirements.txt").read_text(encoding="utf-8", errors="ignore") \
        if (app / "requirements.txt").exists() else ""
    moved: list[str] = []
    copied: list[str] = []
    try:
        for it in items:
            cur = app / it.name
            if cur.exists():
                retry(shutil.move, str(cur), str(backup / it.name))
                moved.append(it.name)
        for it in items:
            copy_item(it, app / it.name)
            copied.append(it.name)
        new_req = (app / "requirements.txt").read_text(encoding="utf-8", errors="ignore") \
            if (app / "requirements.txt").exists() else ""
        if new_req.strip() != old_req.strip() and not skip_pip:
            run_pip(python, app)
    except Exception:
        log("Lỗi, trả lại bản cũ...")
        for name in copied:
            try:
                remove(app / name)
            except Exception as e:  # noqa: BLE001
                log(f"  không xóa được {name}: {e}")
        for name in moved:
            try:
                if (app / name).exists():
                    remove(app / name)
                retry(shutil.move, str(backup / name), str(app / name))
            except Exception as e:  # noqa: BLE001
                log(f"  không trả lại được {name}: {e}")
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    txt = (app / "veo_tool" / "__init__.py").read_text(encoding="utf-8", errors="ignore")
    import re
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", txt)
    return m.group(1) if m else "?"


def main(argv=None) -> int:
    global LOG
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--app-dir", required=True)
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--config-dir", default="")
    ap.add_argument("--old-version", default="?")
    ap.add_argument("--no-relaunch", action="store_true")
    ap.add_argument("--skip-pip", action="store_true")
    a = ap.parse_args(argv)
    app = Path(a.app_dir)
    cfg = Path(a.config_dir) if a.config_dir else app
    cfg.mkdir(parents=True, exist_ok=True)
    LOG = cfg / "update_log.txt"
    log(f"=== Cập nhật Veo Tool từ v{a.old_version}: {a.zip}")
    result = {"ok": False, "old": a.old_version, "new": "", "message": "", "time": time.strftime("%Y-%m-%d %H:%M")}
    exited = wait_pid(a.pid)
    if not exited:
        result["message"] = "Tool chưa thoát hẳn sau 2 phút, đã hủy cập nhật. Hãy đóng tool rồi bấm Cập nhật lại."
        log(result["message"])
    else:
        time.sleep(0.5)
        try:
            result["new"] = apply_update(Path(a.zip), app, a.python, a.skip_pip)
            result["ok"] = True
            result["message"] = f"Đã cập nhật lên v{result['new']}."
            log(result["message"])
            zdir = Path(a.zip).parent
            if zdir.name.startswith("veotool_update_"):  # chỉ xóa thư mục tạm do tool tạo
                shutil.rmtree(zdir, ignore_errors=True)
        except Exception as e:  # noqa: BLE001
            result["message"] = f"Cập nhật lỗi, đã giữ nguyên bản v{a.old_version}.\n{e}"
            log(result["message"])
    try:
        (cfg / "update_result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    if not a.no_relaunch and exited:  # tool cũ chưa thoát thì không mở thêm cửa sổ thứ 2
        try:
            relaunch(a.python, app)
        except Exception as e:  # noqa: BLE001
            log(f"Không mở lại được tool: {e}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
