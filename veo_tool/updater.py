"""Tự cập nhật tool: kiểm tra bản mới trên GitHub Releases, tải về, kiểm tra, rồi thay mã.

Chỉ thay MÃ CỦA TOOL (thư mục chứa main.py). Cài đặt, key, hồ sơ Chrome Flow nằm ở
%APPDATA%\\VeoTool nên không bị đụng tới. Thư mục .venv (thư viện) được giữ nguyên.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import __version__
from .config import config_dir

# Kho chứa các bản phát hành. Đổi được trong settings.json (ô "update_url") mà không cần bản mới.
UPDATE_REPO = "nguyenngocvinhst-lgtm/veo-tool"
# File latest.json trong thư mục releases/ của kho: {"version","notes","zip_url","sha256"}
DEFAULT_UPDATE_URL = f"https://raw.githubusercontent.com/{UPDATE_REPO}/main/releases/latest.json"
RESULT_FILE = "update_result.json"
LOG_FILE = "update_log.txt"
USER_AGENT = f"VeoTool-Updater/{__version__}"


def app_dir() -> Path:
    """Thư mục chứa main.py (nơi sẽ được thay mã khi cập nhật)."""
    return Path(__file__).resolve().parents[1]


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:4]) + (0,) * (4 - min(4, len(nums)))


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def can_self_update() -> tuple[bool, str]:
    if getattr(sys, "frozen", False):
        return False, ("Bản .exe đóng gói không tự cập nhật được. Hãy cài bằng CAI_DAT.bat "
                       "(bản cài đặt), sau đó nút Cập nhật sẽ dùng được.")
    if sys.version_info < (3, 11):
        return False, ("Máy đang chạy tool bằng Python cũ (dưới 3.11), bản mới cần Python 3.11 trở lên. "
                       "Hãy tải bản mới nhất, giải nén rồi chạy CAI_DAT.bat: bộ cài tự cài Python 3.12 và giữ "
                       "nguyên cài đặt của bạn.")
    d = app_dir()
    if not (d / "main.py").exists():
        return False, f"Không tìm thấy main.py trong {d}"
    if not os.access(d, os.W_OK):
        return False, f"Không có quyền ghi vào thư mục {d}"
    return True, ""


@dataclass
class ReleaseInfo:
    version: str
    notes: str
    zip_url: str
    sha256: str = ""        # mã kiểm tra (nếu có trong bản phát hành)
    sha256_url: str = ""
    page_url: str = ""


def _get(url: str, timeout: int = 30):
    import requests
    r = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT,
                                                     "Accept": "application/vnd.github+json"})
    return r


def check_latest(url: str = "") -> ReleaseInfo:
    url = (url or DEFAULT_UPDATE_URL).strip()
    if "?" not in url and "raw.githubusercontent.com" in url:
        import time
        url += f"?t={int(time.time())}"  # tránh bộ nhớ đệm, thấy bản mới ngay
    return _check_latest(url)


def _check_latest(url: str) -> ReleaseInfo:
    """Đọc thông tin bản mới nhất. Hỗ trợ API GitHub Releases hoặc 1 file JSON
    dạng {"version","notes","zip_url","sha256"}."""
    url = (url or DEFAULT_UPDATE_URL).strip()
    try:
        r = _get(url)
    except Exception as e:
        raise RuntimeError(f"Không kết nối được máy chủ cập nhật. Kiểm tra mạng rồi thử lại.\n({e})")
    if r.status_code == 404:
        raise RuntimeError("Chưa có bản phát hành nào trên máy chủ cập nhật "
                           "(hoặc kho GitHub đang để Riêng tư, cần chuyển sang Public).")
    if r.status_code == 403 and "rate limit" in r.text.lower():
        raise RuntimeError("GitHub tạm giới hạn lượt kiểm tra (60 lần/giờ). Đợi ít phút rồi thử lại.")
    if r.status_code != 200:
        raise RuntimeError(f"Máy chủ cập nhật báo lỗi {r.status_code}: {r.text[:200]}")
    data = r.json()
    if "tag_name" in data:  # GitHub Releases
        zip_url = sha_url = ""
        for a in data.get("assets", []):
            name = a.get("name", "").lower()
            if name.endswith(".zip") and not zip_url:
                zip_url = a.get("browser_download_url", "")
            elif name.endswith(".sha256"):
                sha_url = a.get("browser_download_url", "")
        if not zip_url:
            raise RuntimeError("Bản phát hành mới chưa có file .zip đính kèm.")
        m = re.search(r"sha256[:\s`]*([0-9a-fA-F]{64})", data.get("body") or "")
        return ReleaseInfo(version=data["tag_name"].lstrip("vV"), notes=data.get("body") or "",
                           zip_url=zip_url, sha256=m.group(1).lower() if m else "",
                           sha256_url=sha_url, page_url=data.get("html_url", ""))
    if "version" in data and "zip_url" in data:
        return ReleaseInfo(version=str(data["version"]).lstrip("vV"), notes=data.get("notes", ""),
                           zip_url=data["zip_url"], sha256=(data.get("sha256") or "").lower())
    raise RuntimeError("Thông tin cập nhật không đúng định dạng.")


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(info: ReleaseInfo, progress: Optional[Callable[[int, int], None]] = None,
             should_stop: Callable[[], bool] = lambda: False) -> Path:
    import requests
    expected = info.sha256
    if not expected and info.sha256_url:
        try:
            r = _get(info.sha256_url)
            m = re.search(r"[0-9a-fA-F]{64}", r.text) if r.status_code == 200 else None
            expected = m.group(0).lower() if m else ""
        except Exception:
            expected = ""
    dest_dir = Path(tempfile.mkdtemp(prefix="veotool_update_"))
    dest = dest_dir / f"VeoTool_v{info.version}.zip"
    with requests.get(info.zip_url, stream=True, timeout=60, headers={"User-Agent": USER_AGENT}) as r:
        if r.status_code != 200:
            raise RuntimeError(f"Tải bản cập nhật lỗi {r.status_code}")
        total = int(r.headers.get("content-length") or 0)
        got = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                if should_stop():
                    raise RuntimeError("Đã hủy tải.")
                f.write(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
    if expected and file_sha256(dest) != expected:
        raise RuntimeError("File tải về bị hỏng (mã kiểm tra không khớp). Hãy thử lại.")
    validate_zip(dest)
    return dest


def zip_root(names: list[str]) -> str:
    """Thư mục gốc trong zip chứa main.py ('' nếu main.py ở ngay gốc)."""
    for n in names:
        parts = n.replace("\\", "/").split("/")
        if parts[-1] == "main.py" and len(parts) <= 2:
            return "/".join(parts[:-1])
    return None  # type: ignore[return-value]


def validate_zip(p: Path) -> str:
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            bad = z.testzip()
    except zipfile.BadZipFile:
        raise RuntimeError("File không phải zip hợp lệ.")
    if bad:
        raise RuntimeError(f"File zip bị hỏng ({bad}).")
    root = zip_root(names)
    if root is None:
        raise RuntimeError("File zip không phải bản Veo Tool (không thấy main.py).")
    pre = f"{root}/" if root else ""
    if f"{pre}veo_tool/__init__.py" not in names:
        raise RuntimeError("File zip không phải bản Veo Tool (thiếu thư mục veo_tool).")
    for n in names:
        if n.startswith("/") or ".." in n.replace("\\", "/").split("/") or ":" in n:
            raise RuntimeError(f"File zip chứa đường dẫn không an toàn: {n}")
    return root


def zip_version(p: Path) -> str:
    root = validate_zip(p)
    pre = f"{root}/" if root else ""
    with zipfile.ZipFile(p) as z:
        txt = z.read(f"{pre}veo_tool/__init__.py").decode("utf-8", "ignore")
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", txt)
    return m.group(1) if m else "?"


def helper_python() -> str:
    """python.exe (có cửa sổ ẩn) để chạy trình cập nhật; dùng pythonw nếu có cho khỏi hiện cửa sổ đen."""
    exe = Path(sys.executable)
    if os.name == "nt":
        w = exe.with_name("pythonw.exe")
        if w.exists():
            return str(w)
    return str(exe)


def launch_helper(zip_path: Path, relaunch: bool = True) -> None:
    """Chạy trình cập nhật ở tiến trình riêng: nó đợi tool thoát, thay mã, cài thư viện nếu cần,
    rồi mở lại tool. Gọi xong thì tool phải tự thoát."""
    src = Path(__file__).with_name("update_helper.py")
    tmp = Path(tempfile.mkdtemp(prefix="veotool_helper_"))
    helper = tmp / "update_helper.py"
    shutil.copy2(src, helper)
    py = Path(sys.executable)
    if os.name == "nt" and py.name.lower() == "pythonw.exe":
        py = py.with_name("python.exe")  # pip cần python.exe
    args = [helper_python(), "-I", str(helper), "--zip", str(zip_path), "--app-dir", str(app_dir()),
            "--pid", str(os.getpid()), "--python", str(py), "--config-dir", str(config_dir()),
            "--old-version", __version__]
    if not relaunch:
        args.append("--no-relaunch")
    kw = {"cwd": str(tmp), "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen(args, **kw)


def pop_last_result() -> Optional[dict]:
    """Kết quả lần cập nhật trước (để báo cho người dùng khi mở lại tool), đọc xong thì xóa."""
    p = config_dir() / RESULT_FILE
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        data = None
    try:
        p.unlink()
    except OSError:
        pass
    return data
