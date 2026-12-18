"""Kiểm tra kết nối Google Cloud trước khi chạy thật (gần như miễn phí: chỉ đọc thông tin model + 1 câu hỏi rất ngắn)."""
from __future__ import annotations

import os
from typing import Callable

from .config import Settings


def check_vbee(s: Settings) -> tuple[bool, str, str]:
    """Thử App ID/Token Vbee bằng cách đọc danh sách giọng (miễn phí, không trừ ký tự)."""
    name = "Giọng Vbee"
    if not (s.vbee_app_id.strip() and s.vbee_token.strip()) and os.environ.get("VEO_FAKE") != "1":
        return False, name, "Chưa nhập App ID / Token Vbee (bỏ qua nếu không dùng Vbee)."
    try:
        from .vbee import VbeeTTS
        v = VbeeTTS(s.vbee_app_id, s.vbee_token, s.vbee_webhook)
        try:
            voices = v.list_voices("vi-VN")
        except Exception as e1:
            # Danh sách giọng nằm ở máy chủ khác; thử Token trực tiếp với máy chủ đọc (không trừ điểm)
            try:
                v.check_auth()
            except Exception:
                raise e1
            return True, name, ("Token đúng, đọc được. Chưa tải được danh sách giọng "
                                f"({str(e1)[:120]}) → dùng giọng mặc định hoặc dán mã giọng.")
        s.vbee_voices = voices or s.vbee_voices
        return bool(voices), name, (f"OK, {len(voices)} giọng tiếng Việt (đã lưu vào danh sách giọng)"
                                    if voices else "Kết nối được nhưng không thấy giọng tiếng Việt nào")
    except Exception as e:
        return False, name, str(e)[:300]


def run_checks(s: Settings, text_model: str, image_model: str, log: Callable[[str], None] = print) -> list[tuple[bool, str, str]]:
    """Trả về [(ok, hạng mục, chi tiết)]."""
    res = _google_checks(s, text_model, image_model, log)
    ok, name, detail = check_vbee(s)
    res.append((ok, name, detail))
    log(("✅ " if ok else "❌ ") + name + ": " + detail)
    return res


def text_check(s: Settings, text_model: str, add) -> None:
    """Thử Gemini viết chữ bằng 1 câu rất ngắn (key miễn phí nếu có, không thì Google Cloud)."""
    from .gemini_text import fallback_models, first_model, friendly_error, is_billing_error, is_model_missing, make_text_client
    name = "Gemini (viết prompt)"
    try:
        g, mode = make_text_client(s)
    except Exception as e:
        add(False, name, str(e)[:400])
        return
    first = first_model(text_model, mode)
    ok_model, last = None, ""
    for m in [first] + [x for x in fallback_models(mode) if x != first]:
        try:
            r = g.models.generate_content(model=m, contents="Reply with the single word OK.")
            if (r.text or "").strip():
                ok_model = m
                break
        except Exception as e:
            last = str(e)
            if not (is_model_missing(last) or (mode == "key" and is_billing_error(last))):
                break
    how = "key miễn phí" if mode == "key" else "Google Cloud"
    if ok_model:
        add(True, name, f"{ok_model} ({how})" + (" (model bạn chọn không dùng được, hãy chọn model này)"
                                                  if ok_model != text_model else ""))
    else:
        add(False, name, friendly_error(last, mode).replace("\n", " "))


def _google_checks(s: Settings, text_model: str, image_model: str, log: Callable[[str], None]) -> list[tuple[bool, str, str]]:
    res: list[tuple[bool, str, str]] = []

    def add(ok, name, detail):
        res.append((ok, name, detail))
        log(("✅ " if ok else "❌ ") + name + ": " + detail)

    if os.environ.get("VEO_FAKE") == "1":
        for n in ("Đăng nhập", "Veo", "Gemini", "Ảnh", "Giọng đọc"):
            add(True, n, "[giả lập] OK")
        return res
    from google import genai
    import google.auth
    from .gemini_text import api_key
    if api_key(s) and not s.project_id and not s.credentials_file:
        # Chỉ có key miễn phí (dùng Google Flow tạo video): chỉ kiểm tra phần viết prompt
        text_check(s, text_model, add)
        return res
    scopes = ["https://www.googleapis.com/auth/cloud-platform"]
    try:
        if s.credentials_file:
            from google.oauth2 import service_account
            creds = service_account.Credentials.from_service_account_file(s.credentials_file, scopes=scopes)
            how = f"file key ({getattr(creds, 'service_account_email', '')})"
        else:
            creds, _ = google.auth.default(scopes=scopes)
            how = "gcloud ADC"
        project = s.project_id or getattr(creds, "project_id", None)
        if not project:
            add(False, "Đăng nhập", "Chưa có Project ID")
            return res
        add(True, "Đăng nhập", f"{how}, project {project}")
    except Exception as e:
        add(False, "Đăng nhập", f"Không đọc được key: {e}. Chọn file JSON service account trong Cài đặt, "
                                "hoặc chạy 'gcloud auth application-default login'.")
        return res

    def hint(msg: str) -> str:
        m = msg.lower()
        if "invalid_grant" in m or "invalid jwt" in m:
            return "Key không hợp lệ (đã bị xóa, sai project, hoặc đồng hồ máy tính bị lệch giờ) → tạo key JSON mới."
        if "service_disabled" in m or "has not been used" in m or "is disabled" in m:
            return "API chưa bật trong project → APIs & Services → Enable."
        if "billing" in m:
            return ("→ Project Google Cloud CHƯA BẬT THANH TOÁN: vào console.cloud.google.com → Billing → "
                    "gắn tài khoản thanh toán (thẻ) cho project. Nếu chỉ tạo video bằng Google Flow thì bỏ qua dòng này.")
        if "permission" in m or "403" in m:
            return "Tài khoản thiếu quyền → cấp vai trò 'Vertex AI User' (và 'Service Usage Consumer')."
        if "not_found" in m or "404" in m:
            return "Model không tồn tại / đã ngừng ở vùng này → chọn model khác."
        return ""

    # Veo: đọc thông tin model (không tạo video, không tốn tiền)
    try:
        c = genai.Client(vertexai=True, project=project, location=s.location, credentials=creds)
        c.models.get(model=s.model)
        add(True, "Veo", f"{s.model} @ {s.location} sẵn sàng")
    except Exception as e:
        add(False, "Veo", f"{str(e)[:200]} {hint(str(e))}")
    # Gemini: 1 câu rất ngắn (~vài chục token)
    text_check(s, text_model, add)
    g = genai.Client(vertexai=True, project=project, location="global", credentials=creds)
    # Model ảnh
    try:
        g.models.get(model=image_model)
        add(True, "Tạo ảnh", image_model)
    except Exception as e:
        add(False, "Tạo ảnh", f"{str(e)[:200]} {hint(str(e))}")
    # Text-to-Speech: liệt kê giọng (miễn phí)
    try:
        from google.auth.transport.requests import AuthorizedSession
        r = AuthorizedSession(creds).get("https://texttospeech.googleapis.com/v1/voices?languageCode=vi-VN",
                                         headers={"x-goog-user-project": project}, timeout=30)
        if r.status_code == 200:
            n = sum(1 for v in r.json().get("voices", []) if "Chirp3-HD" in v.get("name", ""))
            add(n > 0, "Giọng đọc (Text-to-Speech)", f"{n} giọng Chirp 3 HD tiếng Việt" if n else "không thấy giọng Chirp 3 HD tiếng Việt")
        else:
            add(False, "Giọng đọc (Text-to-Speech)", f"{r.status_code}: {r.text[:150]} {hint(r.text)}")
    except Exception as e:
        add(False, "Giọng đọc (Text-to-Speech)", str(e)[:200])
    return res
