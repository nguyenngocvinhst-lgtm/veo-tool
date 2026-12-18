"""Đọc prompt, sắp xếp ảnh, gán nhân vật."""
from __future__ import annotations

import re
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def parse_prompt_lines(text: str) -> list[str]:
    """Mỗi dòng không rỗng là một prompt."""
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def load_prompt_folder(folder: str | Path) -> list[str]:
    """Đọc mọi file .txt trong thư mục (Scene_001.txt, Scene_002.txt...), mỗi file là MỘT prompt."""
    files = sorted(Path(folder).glob("*.txt"), key=lambda p: natural_key(p.name))
    out = []
    for f in files:
        txt = f.read_text(encoding="utf-8-sig").strip()
        if txt:
            out.append(" ".join(txt.split()))
    return out


def sort_images(paths: list[str]) -> list[str]:
    return sorted(paths, key=lambda p: natural_key(Path(p).name))


def match_characters(prompt: str, characters: list[dict], limit: int) -> tuple[list[dict], list[str]]:
    """Tìm nhân vật được nhắc tên trong prompt. Trả về (nhân vật dùng, nhân vật bị bỏ vì vượt giới hạn)."""
    found = []
    low = prompt.lower()
    for c in characters:
        name = (c.get("name") or "").strip()
        if not name or not c.get("image"):
            continue
        if re.search(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", low):
            found.append((low.find(name.lower()), c))
    found.sort(key=lambda x: x[0])
    chars = [c for _, c in found]
    return chars[:limit], [c["name"] for c in chars[limit:]]
