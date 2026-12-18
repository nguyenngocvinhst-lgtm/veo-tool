"""Thuyết minh bằng giọng AI (Google Chirp 3 HD hoặc Vbee tiếng Việt) và ghép vào video.

Giá tham khảo: Chirp 3 HD $30 / 1 triệu ký tự, miễn phí 1 triệu ký tự đầu mỗi tháng
(90 cảnh thuyết minh ≈ 10.000 ký tự ≈ miễn phí). Cần bật "Cloud Text-to-Speech API" trong project.
"""
from __future__ import annotations

import base64
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Callable

from .config import Settings
from .media import _run, ffmpeg_exe, probe

TTS_URL = "https://texttospeech.googleapis.com/v1"
VOICE_NAMES = {  # Chirp 3 HD: cùng bộ tên cho mọi ngôn ngữ
    "Nữ": ["Aoede", "Kore", "Leda", "Zephyr", "Achernar", "Autonoe", "Callirrhoe", "Despina", "Erinome",
           "Gacrux", "Laomedeia", "Pulcherrima", "Sulafat", "Vindemiatrix"],
    "Nam": ["Charon", "Puck", "Fenrir", "Orus", "Achird", "Algenib", "Algieba", "Alnilam", "Enceladus",
            "Iapetus", "Rasalgethi", "Sadachbia", "Sadaltager", "Schedar", "Umbriel", "Zubenelgenubi"],
}
LANG_CODES = {"Tiếng Việt": "vi-VN", "English (US)": "en-US"}
SAMPLE_RATE = 24000
MAX_SPEEDUP = 1.35  # câu dài hơn cảnh thì đọc nhanh hơn tối đa 1.35 lần


def voice_options(lang_code: str) -> list[tuple[str, str]]:
    out = []
    for g, names in VOICE_NAMES.items():
        for n in names:
            out.append((f"{n} ({g})", f"{lang_code}-Chirp3-HD-{n}"))
    return out


# ---------------- SRT ----------------
def _t(ts: str) -> float:
    h, m, rest = ts.strip().replace(".", ",").split(":")
    s, ms = (rest.split(",") + ["0"])[:2]
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("﻿", "").strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            m = re.match(r"\s*(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", ln)
            if m:
                txt = " ".join(lines[i + 1:]).strip()
                txt = re.sub(r"<[^>]+>", "", txt)
                if txt:
                    cues.append((_t(m.group(1)), _t(m.group(2)), txt))
                break
    return sorted(cues)


def lines_to_cues(lines: list[str], seconds: float) -> list[tuple[float, float, str]]:
    return [(i * seconds, (i + 1) * seconds, ln) for i, ln in enumerate(lines) if ln.strip()]


def cues_to_srt(cues) -> str:
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))


# ---------------- TTS ----------------
class TTS:
    def __init__(self, s: Settings):
        self.s = s
        self.fake = os.environ.get("VEO_FAKE") == "1"
        if not self.fake:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession
            scopes = ["https://www.googleapis.com/auth/cloud-platform"]
            if s.credentials_file:
                from google.oauth2 import service_account
                creds = service_account.Credentials.from_service_account_file(s.credentials_file, scopes=scopes)
            else:
                creds = google.auth.default(scopes=scopes)[0]
            self.project = s.project_id or getattr(creds, "project_id", None) or ""
            self.http = AuthorizedSession(creds)

    def _headers(self):
        return {"x-goog-user-project": self.project} if self.project else {}

    def synthesize(self, text: str, voice: str, rate: float = 1.0) -> bytes:
        """Trả về WAV (PCM 16-bit, 24 kHz, mono)."""
        if self.fake:
            secs = max(1.0, len(text.split()) / 2.6 / rate)
            with tempfile.TemporaryDirectory() as d:
                o = Path(d) / "a.wav"
                _run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"sine=f=440:d={secs:.2f}",
                      "-ar", str(SAMPLE_RATE), "-ac", "1", str(o)])
                return o.read_bytes()
        body = {"input": {"text": text},
                "voice": {"languageCode": "-".join(voice.split("-")[:2]), "name": voice},
                "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SAMPLE_RATE, "speakingRate": rate}}
        last = ""
        for attempt in range(1, 5):
            r = self.http.post(f"{TTS_URL}/text:synthesize", json=body, headers=self._headers(), timeout=120)
            if r.status_code == 200:
                return base64.b64decode(r.json()["audioContent"])
            last = f"{r.status_code}: {r.text[:300]}"
            if r.status_code in (400, 401, 403, 404):
                if "SERVICE_DISABLED" in r.text or "has not been used" in r.text:
                    raise RuntimeError("Chưa bật Cloud Text-to-Speech API trong project. Vào Google Cloud → "
                                       "APIs & Services → Enable APIs → tìm 'Cloud Text-to-Speech API' → Enable.")
                raise RuntimeError(f"Lỗi đọc giọng: {last}")
            time.sleep(3 * 2 ** attempt)
        raise RuntimeError(f"Lỗi đọc giọng sau nhiều lần thử: {last}")


def make_tts(s: Settings, provider: str = "google"):
    """provider: "google" (Chirp 3 HD) hoặc "vbee"."""
    if provider == "vbee":
        from .vbee import VbeeTTS
        return VbeeTTS(s.vbee_app_id, s.vbee_token, s.vbee_webhook)
    return TTS(s)


def _duration(path: str) -> float:
    r = _run([ffmpeg_exe(), "-hide_banner", "-i", path], check=False)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def build_narration(s: Settings, cues, voice: str, rate: float, out_wav: str,
                    log: Callable[[str], None] = lambda m: None,
                    should_stop: Callable[[], bool] = lambda: False, provider: str = "google") -> str:
    """Đọc từng câu và đặt đúng mốc thời gian của câu đó (như phụ đề). Câu dài hơn khung thì đọc nhanh hơn một chút."""
    if not cues:
        raise ValueError("Không có câu thuyết minh nào")
    tts = make_tts(s, provider)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        pieces = []
        cursor = 0.0
        for i, (start, end, text) in enumerate(cues, 1):
            if should_stop():
                raise InterruptedError("Đã dừng")
            log(f"Đọc câu {i}/{len(cues)}…")
            raw = d / f"r{i:04d}.wav"
            raw.write_bytes(tts.synthesize(text, voice, rate))
            dur = _duration(str(raw))
            slot = max(0.5, (cues[i][0] if i < len(cues) else end) - start)  # tới câu kế tiếp
            clip = raw
            if dur > slot + 0.05:
                speed = min(MAX_SPEEDUP, dur / slot)
                clip = d / f"s{i:04d}.wav"
                _run([ffmpeg_exe(), "-y", "-i", str(raw), "-filter:a", f"atempo={speed:.3f}",
                      "-ar", str(SAMPLE_RATE), "-ac", "1", str(clip)])
                dur = _duration(str(clip))
            gap = start - cursor
            if gap > 0.01:
                sil = d / f"g{i:04d}.wav"
                _run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono",
                      "-t", f"{gap:.3f}", "-c:a", "pcm_s16le", str(sil)])
                pieces.append(sil)
                cursor += gap
            pieces.append(clip)
            cursor += dur
        lst = d / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in pieces), encoding="utf-8")
        log("Ghép giọng đọc…")
        _run([ffmpeg_exe(), "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
              "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", out_wav])
    return out_wav


def mix_into_video(video: str, narration_wav: str, out: str, original_volume: float = 0.25,
                   srt_text: str | None = None) -> str:
    """Trộn giọng đọc vào video. Tiếng gốc của video giữ ở mức original_volume (0 = tắt).
    Nếu có srt_text: gắn phụ đề (bật/tắt được trong trình phát)."""
    info = probe(video)
    with tempfile.TemporaryDirectory() as d:
        args = [ffmpeg_exe(), "-y", "-i", video, "-i", narration_wav]
        if srt_text:
            sp = Path(d) / "sub.srt"
            sp.write_text(srt_text, encoding="utf-8")
            args += ["-i", str(sp)]
        if info["audio"] and original_volume > 0:
            fc = (f"[0:a]volume={original_volume}[a0];[1:a]apad[a1];"
                  f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
        else:
            fc = "[1:a]apad[a]"
        args += ["-filter_complex", fc, "-map", "0:v:0", "-map", "[a]"]
        if srt_text:
            args += ["-map", "2:s:0", "-c:s", "mov_text", "-metadata:s:s:0", "language=vie"]
        args += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out]
        _run(args)
    return out
