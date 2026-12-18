"""Giọng đọc tiếng Việt Vbee (https://api-docs.vbee.vn/).

Cần 2 thông tin lấy trên trang Vbee: App ID và Token (Access token, chuỗi JWT dài).
- Câu ngắn (≤ 300 ký tự): dùng Realtime API (mode "sync"), trả âm thanh ngay.
- Giọng không hỗ trợ realtime: tự chuyển sang Batch API (mode "async") rồi hỏi kết quả
  qua GET /v1/tts/requests/{requestId} cho tới khi có audioLink.
Âm thanh trả về được đổi sang WAV 24 kHz mono để ghép giống giọng Google.
"""
from __future__ import annotations

import os
import re
import tempfile
import time
from pathlib import Path

TTS_URL = "https://api.vbee.vn/v1/tts"
VOICES_URL = "https://vbee.vn/api/public/v1/voices"
REALTIME_MAX = 300
SAMPLE_RATE = 24000
SPEED_RANGE = (0.25, 1.9)
# Giọng mặc định khi chưa tải danh sách (mã lấy từ tài liệu Vbee)
DEFAULT_VOICES = [{"code": "hn_female_ngochuyen_full_48k-fhg", "name": "HN - Ngọc Huyền", "gender": "female",
                   "language_code": "vi-VN"}]


class VbeeError(RuntimeError):
    pass


def _hint(status: int, code: str, msg: str) -> str:
    m = (code + " " + msg).lower()
    if status == 401 or "unauthorized" in m:
        return "Sai App ID hoặc Token Vbee → vào Cài đặt dán lại đúng App ID và Token (Access token)."
    if "credit" in m:
        return "Tài khoản Vbee hết ký tự/credit → nạp thêm trên vbee.vn."
    if "voicecode" in m or "voice_code" in m or "voice code" in m:
        return "Mã giọng không tồn tại hoặc tài khoản chưa được dùng giọng này → bấm 🔄 tải lại danh sách giọng."
    if status == 429 or "ccr" in m:
        return "Gửi quá nhiều yêu cầu cùng lúc → tool tự chờ rồi thử lại."
    return ""


def split_text(text: str, limit: int = REALTIME_MAX) -> list[str]:
    """Cắt câu dài thành các đoạn ≤ limit ký tự, ưu tiên cắt ở dấu câu."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return [text] if text else []
    parts, cur = [], ""
    for piece in re.split(r"(?<=[.!?…;:,])\s+", text):
        while len(piece) > limit:  # câu quá dài không có dấu câu: cắt ở khoảng trắng
            cut = piece.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if cur:
                parts.append(cur); cur = ""
            parts.append(piece[:cut].strip()); piece = piece[cut:].strip()
        if cur and len(cur) + 1 + len(piece) > limit:
            parts.append(cur); cur = piece
        else:
            cur = f"{cur} {piece}".strip()
    if cur:
        parts.append(cur)
    return [p for p in parts if p]


def is_package_error(msg: str) -> bool:
    m = (msg or "").lower()
    return ("not supported" in m and ("package" in m or "feature" in m)) or "user package" in m


def _state_file() -> Path:
    from .config import config_dir
    return config_dir() / "vbee_state.json"


def _load_no_sync(app_id: str) -> bool:
    import json
    try:
        return bool(json.loads(_state_file().read_text(encoding="utf-8")).get(app_id, {}).get("no_sync"))
    except Exception:  # noqa: BLE001
        return False


def _save_no_sync(app_id: str) -> None:
    import json
    try:
        p = _state_file()
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        d.setdefault(app_id, {})["no_sync"] = True
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


class VbeeTTS:
    def __init__(self, app_id: str, token: str, webhook: str = ""):
        self.fake = os.environ.get("VEO_FAKE") == "1"
        self.app_id = (app_id or "").strip()
        self.token = (token or "").strip().strip('"').strip("'")
        if self.token.lower().startswith("bearer"):
            self.token = self.token[6:].strip()
        self.token = "".join(self.token.split())  # bỏ xuống dòng / dấu cách lẫn vào khi copy
        self.webhook = (webhook or "").strip()
        self.async_voices: set[str] = set()  # giọng không chạy được realtime
        self.no_sync = _load_no_sync(self.app_id)  # gói tài khoản không có Realtime API → luôn dùng Batch
        if not self.fake and (not self.app_id or not self.token):
            raise VbeeError("Chưa nhập App ID / Token Vbee → ⚙ Cài đặt → mục Vbee.")
        if not self.fake:
            import requests
            self.http = requests.Session()

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}", "App-Id": self.app_id, "Content-Type": "application/json"}

    @staticmethod
    def _err(r) -> tuple[str, str]:
        try:
            js = r.json()
            e = js.get("error") if isinstance(js.get("error"), dict) else {}
            if e:
                return str(e.get("code", "")), str(e.get("message", r.text[:200]))
            msg = str(js.get("error_message") or js.get("message") or r.text[:200])
            if js.get("details"):
                msg += f" {js['details']}"
            return str(js.get("error_code", "")), msg
        except Exception:
            return "", r.text[:200]

    def token_problem(self) -> str:
        """Đoán lỗi Token hay gặp (dán nhầm App ID, dán thiếu)."""
        tk = self.token
        if tk == self.app_id or re.fullmatch(r"[0-9a-fA-F-]{36}", tk or ""):
            return "Ô Token đang là App ID (mã dạng 7f1e2450-…). Token là chuỗi KHÁC, dài, bắt đầu bằng eyJ…"
        if not (tk.startswith("eyJ") and tk.count(".") == 2):
            return (f"Token bạn dán dài {len(tk)} ký tự và không giống token Vbee (token đúng bắt đầu bằng eyJ… "
                    "và có 2 dấu chấm, thường dài 150–400 ký tự). Có thể đã copy thiếu.")
        return ""

    def _raise(self, r):
        code, msg = self._err(r)
        extra = self.token_problem() if r.status_code == 401 else ""
        raise VbeeError(f"Vbee {r.status_code} {code}: {msg}. {extra or _hint(r.status_code, code, msg)}".strip())

    # ---------- danh sách giọng ----------
    def list_voices(self, language_code: str = "vi-VN", max_pages: int = 20,
                    ownerships: tuple = ("VBEE", "PERSONAL")) -> list[dict]:
        """Giọng của Vbee + giọng riêng của bạn (voiceOwnership là tham số bắt buộc)."""
        if self.fake:
            return DEFAULT_VOICES + [{"code": "sg_male_fake_48k", "name": "SG - Giọng nam (giả lập)",
                                      "gender": "male", "language_code": "vi-VN"}]
        out, seen, first_err = [], set(), None
        for own in ownerships:
            try:
                for v in self._list_one(own, language_code, max_pages):
                    if v["code"] not in seen:
                        seen.add(v["code"]); out.append(v)
            except VbeeError as e:
                if own == ownerships[0]:
                    first_err = e
        if not out and first_err:
            raise first_err
        return out

    def _list_one(self, ownership: str, language_code: str, max_pages: int) -> list[dict]:
        out, cursor = [], None
        for _ in range(max_pages):
            params = {"voiceOwnership": ownership, "languageCode": language_code, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            h = dict(self._headers(), **{"app-id": self.app_id})
            r = self.http.get(VOICES_URL, headers=h, params=params, timeout=30)
            if r.status_code != 200:
                self._raise(r)
            data = r.json()
            res = data.get("result") or {}
            out += [v for v in res.get("voices", []) if v.get("code")]
            pg = res.get("pagination") or {}
            cursor = pg.get("next_cursor") or pg.get("nextCursor")
            if not (pg.get("has_next_page") or pg.get("hasNextPage")) or not cursor:
                break
        return out

    def check_auth(self) -> str:
        """Thử Token với máy chủ đọc (api.vbee.vn) bằng yêu cầu thiếu chữ: đúng Token → 400, sai → 401.
        Không đọc gì nên không trừ điểm."""
        if self.fake:
            return "OK"
        r = self.http.post(TTS_URL, json={"mode": "sync", "text": "", "voiceCode": DEFAULT_VOICES[0]["code"]},
                           headers=self._headers(), timeout=30)
        if r.status_code == 401:
            self._raise(r)
        return "OK"

    # ---------- đọc ----------
    def _sync(self, text: str, voice: str, speed: float) -> bytes:
        body = {"text": text, "mode": "sync", "voiceCode": voice, "outputFormat": "mp3", "bitrate": 128,
                "speed": speed}
        last = ""
        for attempt in range(5):
            r = self.http.post(TTS_URL, json=body, headers=self._headers(), timeout=120)
            ctype = r.headers.get("Content-Type", "")
            if r.status_code == 200 and "json" not in ctype and r.content:
                return r.content
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"{r.status_code} {self._err(r)}"
                time.sleep(2 * 2 ** attempt)
                continue
            self._raise(r)
        raise VbeeError(f"Vbee lỗi sau nhiều lần thử: {last}")

    def _async(self, text: str, voice: str, speed: float, timeout: float = 600) -> bytes:
        body = {"text": text, "mode": "async", "voiceCode": voice, "outputFormat": "mp3", "bitrate": 128,
                "speed": speed}
        if self.webhook:
            body["webhookUrl"] = self.webhook
        rid = None
        for attempt in range(5):
            r = self.http.post(TTS_URL, json=body, headers=self._headers(), timeout=60)
            if r.status_code == 200 or r.status_code == 201:
                rid = r.json().get("requestId") or (r.json().get("result") or {}).get("requestId")
                break
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 * 2 ** attempt)
                continue
            code, msg = self._err(r)
            if "webhook" in msg.lower() and not self.webhook:
                raise VbeeError("Giọng này chỉ đọc được qua Batch API và Vbee bắt buộc có Webhook URL. "
                                "Vào ⚙ Cài đặt → Vbee → điền Webhook URL (bất kỳ địa chỉ https nào của bạn), "
                                "hoặc chọn giọng hỗ trợ đọc nhanh (Ngọc Huyền, Tường Vy, Mai Phương, Lan Trinh, Thảo Trinh).")
            self._raise(r)
        if not rid:
            raise VbeeError("Vbee không trả requestId")
        t0, wait = time.time(), 2.0
        while time.time() - t0 < timeout:
            time.sleep(wait)
            wait = min(wait * 1.5, 10)
            r = self.http.get(f"{TTS_URL}/requests/{rid}", headers=self._headers(), timeout=30)
            if r.status_code in (429, 500, 502, 503, 504):
                continue
            if r.status_code != 200:
                self._raise(r)
            d = r.json()
            d = d.get("result", d) if isinstance(d.get("result"), dict) else d
            st = str(d.get("status", "")).upper()
            if st in ("COMPLETED", "SUCCESS", "DONE") and d.get("audioLink"):
                a = self.http.get(d["audioLink"], timeout=120)  # link hết hạn sau 3 phút → tải ngay
                a.raise_for_status()
                return a.content
            if st in ("FAILED", "FAILURE", "ERROR"):
                raise VbeeError(f"Vbee đọc lỗi: {d.get('error_message') or d.get('error') or d}")
        raise VbeeError("Vbee xử lý quá lâu (quá 10 phút)")

    def _raw(self, text: str, voice: str, speed: float) -> bytes:
        if not self.no_sync and voice not in self.async_voices and len(text) <= REALTIME_MAX:
            try:
                return self._sync(text, voice, speed)
            except VbeeError as e:
                m = str(e).lower()
                if is_package_error(m):
                    # "This feature is not supported in user package": gói Vbee không có đọc nhanh → Batch, nhớ luôn
                    self.no_sync = True
                    _save_no_sync(self.app_id)
                elif "voice" in m:
                    self.async_voices.add(voice)  # giọng không có realtime → dùng batch
                else:
                    raise
        return self._async(text, voice, speed)

    def synthesize(self, text: str, voice: str, rate: float = 1.0) -> bytes:
        """Trả về WAV (PCM 16-bit, 24 kHz, mono) giống TTS Google."""
        from .media import _run, ffmpeg_exe
        speed = max(SPEED_RANGE[0], min(SPEED_RANGE[1], float(rate)))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            files = []
            if self.fake:
                secs = max(1.0, len(text.split()) / 2.6 / speed)
                f = d / "a.wav"
                _run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"sine=f=330:d={secs:.2f}", str(f)])
                files.append(f)
            else:
                # Câu ≤300 ký tự đọc 1 lần; dài hơn: nếu giọng chỉ có batch thì gửi cả đoạn, nếu không cắt nhỏ
                chunks = [text] if voice in self.async_voices else split_text(text)
                for i, c in enumerate(chunks):
                    f = d / f"c{i:03d}.mp3"
                    f.write_bytes(self._raw(c, voice, speed))
                    files.append(f)
            if not files:
                raise VbeeError("Câu trống")
            out = d / "out.wav"
            args = [ffmpeg_exe(), "-y"]
            for f in files:
                args += ["-i", str(f)]
            n = len(files)
            args += ["-filter_complex", "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]",
                     "-map", "[a]", "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(out)]
            _run(args)
            return out.read_bytes()


def voice_label(v: dict) -> str:
    g = {"female": "Nữ", "male": "Nam"}.get(str(v.get("gender", "")).lower(), "")
    return f"{v.get('name') or v.get('code')}" + (f" ({g})" if g else "")
