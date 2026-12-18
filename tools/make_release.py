"""Đóng gói 1 bản phát hành: python tools/make_release.py "Ghi chú thay đổi"

Tạo releases/VeoTool_v<version>.zip (+ .sha256) và releases/latest.json mà nút ⬆ CẬP NHẬT đọc.
Phiên bản lấy từ veo_tool/__init__.py. Commit + push thư mục releases/ là người dùng thấy bản mới.
Chỉ giữ 3 bản zip gần nhất cho kho gọn.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "nguyenngocvinhst-lgtm/veo-tool"
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "_update_backup", "releases", "dist", "build", ".pytest_cache"}
SKIP_FILES = {".gitignore"}


def version() -> str:
    t = (ROOT / "veo_tool" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r"__version__\s*=\s*['\"]([^'\"]+)", t).group(1)


def main() -> None:
    notes = sys.argv[1] if len(sys.argv) > 1 else ""
    v = version()
    out = ROOT / "releases"
    out.mkdir(exist_ok=True)
    name = f"VeoTool_v{v}.zip"
    zp = out / name
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES or p.is_dir():
                continue
            if p.suffix == ".pyc":
                continue
            z.write(p, f"VeoTool/{rel.as_posix()}")
    sha = hashlib.sha256(zp.read_bytes()).hexdigest()
    (out / f"{name}.sha256").write_text(f"{sha}  {name}\n", encoding="utf-8")
    raw = f"https://raw.githubusercontent.com/{REPO}/main/releases"
    (out / "latest.json").write_text(json.dumps({
        "version": v, "notes": notes, "zip_url": f"{raw}/{name}", "sha256": sha,
        "download_page": f"https://github.com/{REPO}/raw/main/releases/{name}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    zips = sorted(out.glob("VeoTool_v*.zip"), key=lambda p: tuple(int(x) for x in re.findall(r"\d+", p.stem)))
    for old in zips[:-3]:
        old.unlink()
        Path(str(old) + ".sha256").unlink(missing_ok=True)
    print(f"Đã tạo {zp} ({zp.stat().st_size // 1024} KB), sha256 {sha}")


if __name__ == "__main__":
    main()
