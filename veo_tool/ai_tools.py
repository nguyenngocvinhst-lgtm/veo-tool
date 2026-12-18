"""Bộ công cụ AI (viết nội dung + tạo ảnh) dùng chung tài khoản Google Cloud.

Viết nội dung: Gemini. Tạo ảnh: model ảnh Gemini (Nano Banana) trên Vertex AI.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

from .config import Settings

# Imagen 4 đã ngừng ngày 30/06/2026 → dùng model ảnh Gemini ("Nano Banana").
IMAGE_MODELS = {
    "gemini-3.1-flash-lite-image": {"label": "Nano Banana 2 Lite (~$0.034/ảnh)", "price": 0.034},
    "gemini-3.1-flash-image": {"label": "Nano Banana 2 (~$0.067/ảnh)", "price": 0.067},
    "gemini-3-pro-image": {"label": "Nano Banana Pro (~$0.134/ảnh)", "price": 0.134},
    "gemini-2.5-flash-image": {"label": "Nano Banana (~$0.039/ảnh, ngừng 15/03/2027)", "price": 0.039},
}

# Công cụ viết: tên → (mô tả ô nhập, chỉ dẫn hệ thống)
WRITING_TOOLS = {
    "SEO YouTube: tiêu đề, mô tả, tag, chương": (
        "Nhập chủ đề video hoặc dán kịch bản / lời thuyết minh",
        "You are a YouTube SEO expert. From the input, write in {lang}: 10 click-worthy but honest titles (<70 chars) "
        "ranked by CTR potential; one SEO description (first 2 lines hook + keywords, then summary, then 3-5 hashtags); "
        "30 tags comma-separated (mix broad and long-tail); timestamps/chapters if a script is given (assume {seconds}s per "
        "scene/paragraph); 3 pinned-comment ideas. Use clear headings."),
    "Kịch bản video YouTube": (
        "Nhập chủ đề, đối tượng khán giả, độ dài mong muốn (phút)",
        "You are a top YouTube scriptwriter. Write in {lang} a full video script: strong 15-second hook, intro, main "
        "sections with retention tricks (open loops, pattern interrupts), call-to-action, outro. Format as numbered "
        "paragraphs, each ~{seconds} seconds of narration, each followed by a short [VISUAL: ...] note in English that can "
        "be used as a video prompt."),
    "Ý tưởng video theo ngách": (
        "Nhập ngách / kênh (vd: hoạt hình ASMR nấu ăn, kênh khoa học thiếu nhi)",
        "You are a YouTube growth strategist. In {lang}, give 20 video ideas for this niche: for each, a title, the hook "
        "in one sentence, why it can get views, and a one-line visual concept. Then suggest a posting plan for 30 days."),
    "Bài viết chuẩn SEO website": (
        "Nhập từ khóa chính + từ khóa phụ + thông tin sản phẩm/dịch vụ",
        "You are an SEO content writer. In {lang}, write a complete SEO article (1200-1800 words): SEO title (<60 chars), "
        "meta description (<155 chars), slug, H1, H2/H3 outline with full content, natural keyword use, FAQ section with 5 "
        "questions, conclusion with call-to-action. Use Markdown."),
    "Bài đăng mạng xã hội": (
        "Nhập sản phẩm / chủ đề / thông điệp, nền tảng (Facebook, TikTok, Instagram…)",
        "You are a social media copywriter. In {lang}, write 5 different posts (varying angles: story, pain-point, "
        "benefit list, question, urgency) with emojis where natural, line breaks, a clear CTA and 5-8 hashtags each."),
    "Bài viết Affiliate / review sản phẩm": (
        "Nhập tên sản phẩm, điểm nổi bật, giá, đối tượng, link (nếu có)",
        "You are an honest affiliate marketer. In {lang}, write a product review post: hook, who it is for, key "
        "features as benefits, pros and cons (honest), comparison tips, FAQ, CTA. Do not invent specifications that are "
        "not given; mark assumptions clearly."),
    "Prompt ảnh bán hàng chuyên nghiệp": (
        "Nhập sản phẩm, phong cách mong muốn, nơi đăng (Shopee, Facebook ads…)",
        "You are a commercial product photographer. Write 10 detailed English image prompts for professional product "
        "photos (studio, lifestyle, flat-lay, hero shot, in-use…), one per line, no numbering, no extra text, ready to "
        "paste into an image generator."),
    "Viết lại / dịch prompt sang tiếng Anh": (
        "Dán prompt tiếng Việt (mỗi dòng một prompt)",
        "Translate and improve each line into a vivid, precise English prompt for Google Veo video generation, keeping "
        "the meaning. Output exactly one prompt per input line, same order, no numbering, no extra text."),
}

LANGS = ["Tiếng Việt", "English"]


def _client(s: Settings, location: str):
    from google import genai
    creds = None
    if s.credentials_file:
        from google.oauth2 import service_account
        creds = service_account.Credentials.from_service_account_file(
            s.credentials_file, scopes=["https://www.googleapis.com/auth/cloud-platform"])
    project = s.project_id or getattr(creds, "project_id", None)
    if not project:
        raise ValueError("Chưa nhập Project ID của Google Cloud")
    return genai.Client(vertexai=True, project=project, location=location, credentials=creds)


def _image_client(s: Settings):
    """Tạo ảnh: ưu tiên Google Cloud (Project ID / file JSON); không có thì dùng Gemini API key."""
    if s.project_id or s.credentials_file:
        return _client(s, "global")
    from .gemini_text import api_key
    key = api_key(s)
    if key:
        from google import genai
        return genai.Client(api_key=key)
    raise ValueError("Chưa có Project ID Google Cloud hoặc Gemini API key → vào ⚙ Cài đặt để nhập.")


def _image_error(msg: str) -> str:
    m = msg.lower()
    if "limit: 0" in m or ("billing" in m and "429" not in m):
        return ("Model ảnh không có lượt miễn phí: key/project này cần BẬT THANH TOÁN mới tạo ảnh được "
                "(aistudio.google.com → Billing, hoặc dùng Project Google Cloud đã bật thanh toán).")
    if "api_key_invalid" in m or "api key not valid" in m:
        return "Gemini API key sai hoặc đã bị xóa → tạo key mới ở https://aistudio.google.com/apikey."
    return msg[:300]


def run_writing_tool(s: Settings, model: str, tool: str, user_input: str, lang: str = "Tiếng Việt",
                     log: Callable[[str], None] = lambda m: None) -> str:
    _hint, system = WRITING_TOOLS[tool]
    system = system.format(lang="Vietnamese" if lang == "Tiếng Việt" else "English", seconds=s.duration)
    if os.environ.get("VEO_FAKE") == "1":
        time.sleep(0.3)
        if tool.startswith("Viết lại") or tool.startswith("Prompt ảnh"):
            return "\n".join(f"[demo] English prompt {i + 1}: a cute orange cat in a sunny kitchen"
                             for i in range(max(1, len(user_input.splitlines()))))
        return f"# [demo] {tool}\n\n{user_input}\n\n- mục 1\n- mục 2"
    from google.genai import types
    from .gemini_text import (fallback_models, first_model, friendly_error, is_billing_error, is_model_missing,
                              is_quota_error, make_text_client)
    client, mode = make_text_client(s)
    model = first_model(model, mode)
    last = None
    tried: set = {model}

    def switch() -> bool:
        nonlocal model
        nxt = [m for m in fallback_models(mode) if m not in tried]
        if not nxt:
            return False
        model = nxt[0]
        tried.add(model)
        return True

    attempt = 0
    while attempt < 7:
        attempt += 1
        try:
            log(f"Đang viết… (lần {attempt})")
            r = client.models.generate_content(
                model=model, contents=user_input,
                config=types.GenerateContentConfig(system_instruction=system, temperature=0.8))
            return (r.text or "").strip()
        except Exception as e:
            last = e
            msg = str(e)
            if "API_KEY" in msg or "api key" in msg.lower():
                raise RuntimeError(friendly_error(msg, mode))
            if is_billing_error(msg):
                if mode == "key" and switch():
                    log(f"Model này cần trả phí, chuyển sang model miễn phí {model}…")
                    attempt -= 1
                    continue
                raise RuntimeError(friendly_error(msg, mode))
            if is_quota_error(msg) and mode == "key" and switch():
                log(f"Hết lượt miễn phí của model trước, chuyển sang {model}…")
                attempt -= 1
                continue
            if is_model_missing(msg):
                if switch():
                    log(f"Model không dùng được, chuyển sang {model}…")
                    attempt -= 1
                    continue
                raise RuntimeError(friendly_error(msg, mode))
            if any(k in msg for k in ("400", "401", "403", "PERMISSION", "API_KEY")) and "429" not in msg:
                raise RuntimeError(friendly_error(msg, mode))
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(friendly_error(str(last), mode))


def generate_images(s: Settings, model: str, prompts: list[str], aspect: str, out_dir: str | Path,
                    prefix: str = "Anh_", log: Callable[[str], None] = lambda m: None,
                    should_stop: Callable[[], bool] = lambda: False) -> list[tuple[str, str]]:
    """Tạo 1 ảnh cho mỗi prompt. Trả về [(đường dẫn ảnh hoặc "", lỗi hoặc "")] theo đúng thứ tự."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fake = os.environ.get("VEO_FAKE") == "1"
    client = None if fake else _image_client(s)
    results = []
    for i, p in enumerate(prompts, 1):
        if should_stop():
            results.append(("", "Đã dừng"))
            continue
        path = out_dir / f"{prefix}{i:03d}.png"
        log(f"Đang tạo ảnh {i}/{len(prompts)}…")
        err = ""
        for attempt in range(1, 4):
            try:
                if fake:
                    from PIL import Image
                    import zlib
                    w, h = (1280, 720) if aspect == "16:9" else (720, 1280) if aspect == "9:16" else (1024, 1024)
                    Image.new("RGB", (w, h), zlib.crc32(p.encode()) & 0xFFFFFF).save(path)
                else:
                    from google.genai import types
                    r = client.models.generate_content(
                        model=model, contents=p,
                        config=types.GenerateContentConfig(response_modalities=["IMAGE"],
                                                           image_config=types.ImageConfig(aspect_ratio=aspect)))
                    data = None
                    for c in (r.candidates or []):
                        for part in ((c.content.parts if c.content else None) or []):
                            if part.inline_data and part.inline_data.data:
                                data = part.inline_data.data
                                break
                        if data:
                            break
                    if not data:
                        fr = r.candidates[0].finish_reason if r.candidates else getattr(r.prompt_feedback, "block_reason", "")
                        raise PermissionError(f"Không nhận được ảnh (có thể bị bộ lọc an toàn chặn: {fr})")
                    path.write_bytes(data)
                err = ""
                break
            except PermissionError as e:
                err = str(e)
                break
            except Exception as e:
                err = _image_error(str(e))
                if "limit: 0" in str(e).lower() or (
                        any(k in str(e) for k in ("400", "403", "404", "PERMISSION", "INVALID_ARGUMENT"))
                        and "429" not in str(e)):
                    break
                time.sleep(5 * 2 ** attempt)
        results.append(("" if err else str(path), err))
    return results
