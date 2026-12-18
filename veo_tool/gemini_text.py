"""Kết nối Gemini cho phần VIẾT CHỮ (Tạo Prompt AI, Viết AI, kiểm tra kết nối).

Hai cách:
- "key": API key miễn phí tạo ở https://aistudio.google.com/apikey (Gemini API, có Free Tier cho dòng Flash / Flash-Lite).
- "vertex": Google Cloud Vertex AI (Project ID + file JSON). Vertex LUÔN cần bật thanh toán (billing).
Có API key thì ưu tiên dùng key (không tốn tiền). Phần tạo video KHÔNG dùng file này.
"""
from __future__ import annotations

import os

from .config import Settings

# Model có Free Tier trên Gemini API (theo ai.google.dev/gemini-api/docs/pricing, 12/2026). Thứ tự = thứ tự thử.
FREE_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.5-flash-lite",
               "gemini-3.6-flash"]

AISTUDIO_URL = "https://aistudio.google.com/apikey"


def api_key(s: Settings) -> str:
    return (getattr(s, "gemini_api_key", "") or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY") or "").strip()


def text_ready(s: Settings) -> bool:
    return bool(api_key(s) or s.project_id or s.credentials_file)


def make_text_client(s: Settings):
    """Trả về (client, mode). mode = "key" (miễn phí) hoặc "vertex" (cần billing)."""
    from google import genai
    key = api_key(s)
    if key:
        return genai.Client(api_key=key), "key"
    creds = None
    if s.credentials_file:
        from google.oauth2 import service_account
        creds = service_account.Credentials.from_service_account_file(
            s.credentials_file, scopes=["https://www.googleapis.com/auth/cloud-platform"])
    project = s.project_id or getattr(creds, "project_id", None)
    if not project:
        raise ValueError(no_key_message())
    # Gemini chạy ở endpoint "global" (rẻ hơn ~10% và có nhiều model nhất)
    return genai.Client(vertexai=True, project=project, location="global", credentials=creds), "vertex"


def first_model(model: str, mode: str) -> str:
    """Dùng key miễn phí mà chọn model Pro/ảnh/không có free tier → đổi sang Flash-Lite."""
    m = (model or "").lower()
    if mode == "key" and (not m or "pro" in m or "image" in m or "veo" in m or "flash" not in m):
        return FREE_MODELS[0]
    return model or FREE_MODELS[0]


def fallback_models(mode: str) -> list[str]:
    if mode == "key":
        return list(FREE_MODELS)
    from .prompt_studio import TEXT_MODELS
    return list(TEXT_MODELS)


def is_billing_error(msg: str) -> bool:
    m = msg.lower()
    # "limit: 0" = model này không có lượt miễn phí cho key/project này
    if "limit: 0" in m:
        return True
    # Lỗi 429 hết lượt thường kèm câu "check your plan and billing details": đó là HẾT LƯỢT, không phải thiếu thanh toán
    if is_quota_error(msg):
        return False
    return "billing" in m


def is_quota_error(msg: str) -> bool:
    m = msg.lower()
    return "429" in m or "resource_exhausted" in m or "exceeded your current quota" in m


def is_model_missing(msg: str) -> bool:
    return "404" in msg or "NOT_FOUND" in msg


def no_key_message() -> str:
    return ("Chưa có key Gemini để viết prompt.\n\n"
            "Cách lấy key MIỄN PHÍ (2 phút):\n"
            f"1. Mở {AISTUDIO_URL} và đăng nhập Gmail.\n"
            "2. Bấm 'Create API key', copy chuỗi bắt đầu bằng AIza…\n"
            "3. Vào ⚙ Cài đặt → ô 'Gemini API key (miễn phí)' → dán → bấm OK.")


def friendly_error(msg: str, mode: str) -> str:
    """Biến lỗi Gemini (tiếng Anh, khó hiểu) thành hướng dẫn tiếng Việt."""
    m = msg.lower()
    if is_billing_error(msg):
        if mode == "vertex":
            return ("Google báo: project Google Cloud của bạn CHƯA BẬT THANH TOÁN, nên không viết prompt được.\n\n"
                    "Cách sửa miễn phí (không cần thẻ):\n"
                    f"1. Mở {AISTUDIO_URL}, đăng nhập Gmail, bấm 'Create API key', copy key (AIza…).\n"
                    "2. Vào ⚙ Cài đặt → dán vào ô 'Gemini API key (miễn phí)' → OK.\n"
                    "3. Bấm TẠO PROMPT lại. Tool sẽ tự dùng model Flash miễn phí.\n\n"
                    "(Nếu tạo video bằng Google Flow thì không cần Project ID / file JSON.)")
        return ("Key Gemini này không dùng được gói miễn phí (Google báo cần bật thanh toán), "
                "tool đã thử hết các model Flash miễn phí.\n\n"
                "Cách sửa:\n"
                f"1. Mở {AISTUDIO_URL} → bấm 'Create API key' → chọn 'Create API key in new project' "
                "(project MỚI, chưa gắn thanh toán).\n"
                "2. Dán key mới vào ⚙ Cài đặt → OK, rồi tắt tool mở lại.\n"
                "3. Nếu vẫn lỗi: Gmail của bạn có thể ở khu vực Google không cho dùng miễn phí. "
                "Đợi vài phút rồi thử lại, hoặc dùng Gmail khác.")
    if "api_key_invalid" in m or "api key not valid" in m or "api key expired" in m:
        return ("Key Gemini sai hoặc đã bị xóa/hết hạn.\n"
                f"Tạo key mới ở {AISTUDIO_URL}, dán vào ⚙ Cài đặt → ô 'Gemini API key (miễn phí)' → OK.")
    if "429" in msg or "resource_exhausted" in m or "quota" in m:
        return ("Đã dùng hết lượt miễn phí của Gemini trong phút/ngày này.\n"
                "Đợi 1–2 phút rồi bấm lại (lượt miễn phí theo ngày sẽ hồi lại sau 0 giờ giờ Mỹ, ~14–15 giờ chiều VN), "
                "hoặc giảm số cảnh.")
    if "service_disabled" in m or "has not been used" in m:
        return (f"API Gemini chưa được bật cho key này. Tạo key mới ở {AISTUDIO_URL} rồi dán vào ⚙ Cài đặt.")
    if "permission" in m or "403" in m:
        if mode == "vertex":
            return ("Tài khoản Google Cloud thiếu quyền dùng Gemini.\n"
                    f"Cách dễ nhất: lấy key miễn phí ở {AISTUDIO_URL} và dán vào ⚙ Cài đặt → 'Gemini API key (miễn phí)'.")
        return (f"Google từ chối key này. Tạo key mới ở {AISTUDIO_URL} (chọn project mới) rồi dán vào ⚙ Cài đặt.")
    if "location is not supported" in m or "user location" in m:
        return ("Google chưa cho dùng Gemini API miễn phí ở khu vực mạng của bạn. Tắt VPN/đổi mạng rồi thử lại, "
                "hoặc dùng Project Google Cloud đã bật thanh toán.")
    if is_model_missing(msg):
        return "Không tìm thấy model Gemini nào dùng được. Hãy chọn model khác (vd gemini-3.1-flash-lite) ở ô model."
    return f"Gemini báo lỗi: {msg[:300]}"
