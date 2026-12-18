"""Prompt mẫu theo từng danh mục: AI viết prompt theo ĐÚNG định dạng của mẫu thật, không tự nghĩ ra định dạng.

Mẫu được đọc từ 2 nơi (nơi người dùng thêm được ưu tiên):
1. %APPDATA%/VeoTool/mau_prompt/<tên danh mục>.txt   (người dùng tự dán mẫu, nút "📄 Mẫu prompt" trong tab Prompt AI)
2. veo_tool/samples/<tên danh mục>.txt               (mẫu đi kèm tool, lấy từ nguồn người dùng đã gửi)
Trong file: mỗi prompt mẫu cách nhau bằng MỘT DÒNG TRỐNG. Dòng bắt đầu bằng # là ghi chú, bỏ qua.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .config import config_dir

BUILTIN = Path(__file__).resolve().parent / "samples"
MAX_SAMPLES = 3
MAX_CHARS = 2500

HELP = ("# Dán 1-3 prompt mẫu THẬT của danh mục này (ví dụ prompt từ tool/kênh bạn muốn làm theo).\n"
        "# Mỗi prompt cách nhau bằng MỘT DÒNG TRỐNG. Dòng bắt đầu bằng # sẽ bị bỏ qua.\n"
        "# Prompt AI sẽ viết theo đúng cấu trúc, độ dài, cách tả góc máy / âm thanh của mẫu (không chép nội dung).\n\n")


def slug(name: str) -> str:
    s = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower() or "mau"


def user_dir() -> Path:
    return config_dir() / "mau_prompt"


def user_file(name: str) -> Path:
    return user_dir() / f"{slug(name)}.txt"


def parse_samples(text: str) -> list[str]:
    lines = [ln for ln in text.replace("\r\n", "\n").split("\n") if not ln.lstrip().startswith("#")]
    blocks = re.split(r"\n\s*\n", "\n".join(lines))
    out = [" ".join(b.split())[:MAX_CHARS] for b in blocks if b.strip()]
    return out[:MAX_SAMPLES]


def load_samples(name: str) -> list[str]:
    for f in (user_file(name), BUILTIN / f"{slug(name)}.txt"):
        try:
            if f.exists():
                got = parse_samples(f.read_text(encoding="utf-8-sig"))
                if got:
                    return got
        except OSError:
            pass
    return []


def ensure_user_file(name: str) -> Path:
    """Tạo file mẫu của danh mục (chép sẵn mẫu đi kèm nếu có) để người dùng mở ra sửa."""
    f = user_file(name)
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        b = BUILTIN / f"{slug(name)}.txt"
        body = b.read_text(encoding="utf-8") if b.exists() else ""
        f.write_text(HELP + f"# Danh mục: {name}\n\n" + body, encoding="utf-8")
    return f
