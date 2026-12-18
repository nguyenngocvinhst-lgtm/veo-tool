"""Lưu / đọc cài đặt của tool (file JSON trong thư mục người dùng)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Giá tham khảo (USD / giây video). Kiểm tra lại bảng giá Google Cloud trước khi dùng thật.
MODELS = {
    "veo-3.1-fast-generate-001": {"label": "Veo 3.1 Fast (rẻ, nhanh)", "price": {"720p": 0.10, "1080p": 0.12}, "silent": {"720p": 0.08, "1080p": 0.10}},
    "veo-3.1-generate-001": {"label": "Veo 3.1 (chất lượng cao)", "price": {"720p": 0.40, "1080p": 0.40}, "silent": {"720p": 0.20, "1080p": 0.20}},
    "veo-3.1-lite-generate-001": {"label": "Veo 3.1 Lite (preview, rẻ nhất)", "price": {"720p": 0.05, "1080p": 0.08}, "silent": {"720p": 0.03, "1080p": 0.05}},
}
DURATIONS = [8, 6, 4]
RESOLUTIONS = ["1080p", "720p"]
ASPECTS = {"16:9 (Ngang)": "16:9", "9:16 (Dọc)": "9:16"}
MAX_REFERENCE_IMAGES = 3  # Veo 3.1 nhận tối đa 3 ảnh tham chiếu (asset) mỗi video
MAX_CHARACTERS = 10


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / "VeoTool"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    project_id: str = ""
    location: str = "us-central1"
    credentials_file: str = ""  # file JSON service account; để trống = dùng gcloud ADC
    model: str = "veo-3.1-fast-generate-001"
    resolution: str = "1080p"
    duration: int = 8
    aspect: str = "16:9"
    generate_audio: bool = True
    negative_prompt: str = ""
    output_dir: str = str(Path.home() / "Videos" / "VeoTool")
    file_prefix: str = "Scene_"
    ask_output_dir: bool = True  # hỏi nơi lưu video mỗi lần bấm BẮT ĐẦU
    concurrency: int = 5  # số luồng chạy song song (giống Veo3 Go: 5 luồng)
    max_retries: int = 3
    skip_existing: bool = True
    poll_seconds: int = 10
    gemini_api_key: str = ""  # key MIỄN PHÍ từ aistudio.google.com/apikey, dùng cho Tạo Prompt / Viết AI
    characters: list = field(default_factory=list)  # [{"name": ..., "image": ...}]
    # Giọng đọc Vbee (https://api-docs.vbee.vn/)
    vbee_app_id: str = ""
    vbee_token: str = ""
    vbee_webhook: str = ""  # chỉ cần nếu Vbee bắt buộc khi đọc bằng Batch API
    vbee_voices: list = field(default_factory=list)  # danh sách giọng đã tải [{"code","name","gender",...}]
    tts_provider: str = "google"  # "google" | "vbee"
    # Nguồn tạo video: "api" = Google Cloud (trả theo giây) | "flow" = Google Flow bằng tài khoản Pro/Ultra của bạn
    video_source: str = "api"
    flow_url: str = "https://flow.google.com/"
    flow_parallel: int = 1          # số video gửi cùng lúc lên Flow (1–4)
    flow_browser_path: str = ""     # để trống = tự tìm Chrome/Edge
    flow_port: int = 9333           # cổng điều khiển trình duyệt
    flow_warned: bool = False
    # câu dặn thêm trước mỗi prompt (Flow mới nhập qua khung trò chuyện, cần nói rõ là tạo VIDEO)
    flow_prompt_prefix: str = "Create exactly 1 video (not an image), do not ask questions, use this prompt exactly: "
    flow_auto_approve: bool = True     # tự bấm "Phê duyệt" khi Flow hỏi xác nhận trừ credit
    flow_always_approve: bool = True   # bấm "Luôn phê duyệt trong dự án" để Flow không hỏi lại
    # Tự cập nhật (v1.0): để trống update_url = dùng kho GitHub mặc định
    update_url: str = ""
    auto_check_update: bool = True
    skip_update_version: str = ""   # bản mới người dùng chọn "Bỏ qua bản này"

    @classmethod
    def load(cls) -> "Settings":
        p = config_dir() / "settings.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                if "labs.google" in str(known.get("flow_url", "")):  # Flow đã chuyển sang flow.google.com
                    known["flow_url"] = "https://flow.google.com/"
                return cls(**known)
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        p = config_dir() / "settings.json"
        p.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def estimate_cost(model: str, resolution: str, seconds: int, count: int, audio: bool = True) -> float:
    m = MODELS.get(model, {})
    price = (m.get("price") if audio else m.get("silent", m.get("price", {})) or {}).get(resolution, 0.0)
    return price * seconds * count
