"""Xử lý ảnh / video: cắt ảnh theo tỷ lệ, lấy khung cuối, nối video (ffmpeg đi kèm imageio-ffmpeg)."""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

MAX_SIDE = 1920  # ảnh gửi lên Veo: cạnh dài tối đa (giảm dung lượng, tránh vượt giới hạn)


def ffmpeg_exe() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW: không bật cửa sổ đen
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=flags)
    if check and r.returncode != 0:
        raise RuntimeError("ffmpeg lỗi: " + (r.stderr or "")[-800:])
    return r


def crop_to_aspect(src: str, aspect: str, out_dir: str | Path, tag: str = "") -> str:
    """Cắt giữa ảnh cho đúng tỷ lệ 16:9 / 9:16, xoay theo EXIF, thu nhỏ nếu quá lớn. Trả về đường dẫn ảnh mới."""
    w_r, h_r = (int(x) for x in aspect.split(":"))
    with Image.open(src) as im:
        img = ImageOps.exif_transpose(im)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
    w, h = img.size
    target = w_r / h_r
    if abs(w / h - target) > 0.01:
        if w / h > target:
            nw = int(h * target)
            left = (w - nw) // 2
            img = img.crop((left, 0, left + nw, h))
        else:
            nh = int(w / target)
            top = (h - nh) // 2
            img = img.crop((0, top, w, top + nh))
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{tag or Path(src).stem}_{w_r}x{h_r}.jpg"
    img.save(out, "JPEG", quality=95)
    return str(out)


def extract_last_frame(video: str, out_png: str) -> str:
    """Lấy đúng khung hình CUỐI của video (dùng để nối cảnh)."""
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    _run([ffmpeg_exe(), "-y", "-sseof", "-1", "-i", video, "-update", "1", "-q:v", "1", str(out)], check=False)
    if not out.exists() or out.stat().st_size == 0:  # video ngắn / lỗi tua: giải mã cả video, giữ khung cuối
        _run([ffmpeg_exe(), "-y", "-i", video, "-update", "1", "-q:v", "1", str(out)])
    if not out.exists():
        raise RuntimeError(f"Không lấy được ảnh cuối của {Path(video).name}")
    return str(out)


def probe(video: str) -> dict:
    r = _run([ffmpeg_exe(), "-hide_banner", "-i", video], check=False)
    err = r.stderr or ""
    m = re.search(r"Video: (\w+).*?, (\d{2,5})x(\d{2,5})", err)
    fps = re.search(r"(\d+(?:\.\d+)?) fps", err)
    return {"vcodec": m.group(1) if m else "", "w": int(m.group(2)) if m else 0, "h": int(m.group(3)) if m else 0,
            "fps": fps.group(1) if fps else "", "audio": "Audio:" in err}


def _concat_copy(files: list[str], out: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        for v in files:
            p = Path(v).resolve().as_posix().replace("'", "'\\''")  # dùng / để ffmpeg không hiểu \\ là ký tự thoát
            f.write(f"file '{p}'\n")
        lst = f.name
    try:
        _run([ffmpeg_exe(), "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
              "-movflags", "+faststart", out])
    finally:
        Path(lst).unlink(missing_ok=True)


def concat_videos(videos: list[str], out: str, log: Callable[[str], None] = lambda m: None) -> str:
    """Nối video theo thứ tự.
    - Cùng kích thước / codec / có âm thanh: nối nhanh, không mã hóa lại.
    - Khác nhau (vd. trộn 16:9 với 9:16, có/không tiếng): chuẩn hóa từng clip trước rồi nối."""
    if not videos:
        raise ValueError("Không có video để nối")
    missing = [v for v in videos if not Path(v).exists()]
    if missing:
        raise FileNotFoundError("Không tìm thấy: " + ", ".join(Path(m).name for m in missing[:5]))
    out_p = Path(out).resolve()
    if any(Path(v).resolve() == out_p for v in videos):
        raise ValueError("File kết quả trùng với một video đầu vào, hãy đặt tên khác")
    infos = [probe(v) for v in videos]
    first = infos[0]
    same = all((i["vcodec"], i["w"], i["h"], i["fps"], i["audio"]) ==
               (first["vcodec"], first["w"], first["h"], first["fps"], first["audio"]) for i in infos)
    if same:
        log(f"Đang nối nhanh {len(videos)} video…")
        _concat_copy(videos, out)
        return out
    w, h = (first["w"] or 1280), (first["h"] or 720)
    with tempfile.TemporaryDirectory() as d:
        norm = []
        for k, (v, info) in enumerate(zip(videos, infos), 1):
            log(f"Chuẩn hóa clip {k}/{len(videos)}…")
            o = str(Path(d) / f"n{k:04d}.mp4")
            args = [ffmpeg_exe(), "-y", "-i", v]
            if not info["audio"]:  # clip không có tiếng: thêm tiếng im lặng để ghép không lệch
                args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            args += ["-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=24,setsar=1",
                     "-map", "0:v:0", "-map", "0:a:0" if info["audio"] else "1:a:0",
                     *([] if info["audio"] else ["-shortest"]),
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-ar", "48000", "-ac", "2", o]
            _run(args)
            norm.append(o)
        log("Đang ghép…")
        _concat_copy(norm, out)
    return out
