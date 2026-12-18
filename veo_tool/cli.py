"""Chạy không cần giao diện: python -m veo_tool.cli THU_MUC_PROMPT --out THU_MUC_VIDEO"""
from __future__ import annotations

import argparse
import threading

from .config import Settings, estimate_cost
from .jobs import DONE, FAILED, SKIPPED, Runner, build_jobs
from .prompts import load_prompt_folder, parse_prompt_lines
from .veo_client import make_client


def _utf8_console():
    """Cửa sổ dòng lệnh Windows (cp1252/cp1258) không in được tiếng Việt → chuyển sang UTF-8."""
    import sys
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(description="Tạo video hàng loạt bằng Veo 3.1 (Vertex AI)")
    ap.add_argument("prompts", help="Thư mục chứa Scene_XXX.txt hoặc file .txt (mỗi dòng một prompt)")
    ap.add_argument("--out", help="Thư mục lưu video")
    ap.add_argument("--project"); ap.add_argument("--key", help="File JSON service account")
    ap.add_argument("--model"); ap.add_argument("--resolution"); ap.add_argument("--aspect")
    ap.add_argument("--duration", type=int); ap.add_argument("--concurrency", type=int)
    ap.add_argument("--chain", action="store_true", help="Lấy ảnh cuối cảnh trước làm ảnh đầu cảnh sau")
    ap.add_argument("--join", help="Nối tất cả video xong thành file này")
    ap.add_argument("--yes", action="store_true", help="Không hỏi xác nhận chi phí")
    a = ap.parse_args(argv)

    s = Settings.load()
    for k, v in dict(output_dir=a.out, project_id=a.project, credentials_file=a.key, model=a.model,
                     resolution=a.resolution, aspect=a.aspect, duration=a.duration, concurrency=a.concurrency).items():
        if v:
            setattr(s, k, v)
    from pathlib import Path
    p = Path(a.prompts)
    prompts = load_prompt_folder(p) if p.is_dir() else parse_prompt_lines(p.read_text(encoding="utf-8-sig"))
    jobs = build_jobs("text", prompts, s, chain=a.chain)
    cost = estimate_cost(s.model, s.resolution, s.duration, len(jobs), s.generate_audio)
    print(f"{len(jobs)} cảnh · {s.model} · {s.resolution} · {s.duration}s · ước tính ≈ ${cost:.2f}")
    if not a.yes and input("Tiếp tục? (y/n) ").strip().lower() != "y":
        return
    done = threading.Event()
    r = Runner(make_client, s,
               lambda j: print(f"[{j.index:03d}] {j.status}: {j.message}", flush=True), done.set)
    r.start(jobs, s)
    try:
        while not done.wait(0.5):
            pass
    except KeyboardInterrupt:
        print("Đang dừng: chờ các video đã gửi tải về xong (Ctrl+C lần nữa để bỏ)…")
        r.stop()
        try:
            done.wait()
        except KeyboardInterrupt:
            r.stop(); done.wait()
    ok = sum(j.status in (DONE, SKIPPED) for j in jobs)
    print(f"Xong {ok}/{len(jobs)}, lỗi {sum(j.status == FAILED for j in jobs)}")
    if a.join:
        from .media import concat_videos
        files = [j.output for j in jobs if j.output]
        if len(files) < len(jobs):
            print(f"Cảnh báo: chỉ nối {len(files)}/{len(jobs)} cảnh (có cảnh lỗi)")
        concat_videos(files, a.join, log=print)
        print("Đã nối:", a.join)


if __name__ == "__main__":
    main()
