"""Gọi Veo trên Google Cloud (Vertex AI) qua SDK chính thức google-genai."""
from __future__ import annotations

import mimetypes
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Settings


class BlockedError(Exception):
    """Video bị bộ lọc an toàn của Google chặn: thử lại không có tác dụng, cần sửa prompt."""


class NonRetryableError(Exception):
    """Lỗi cần người dùng sửa (chưa đăng nhập, sai cài đặt…): thử lại tự động vô ích."""


def is_policy_error(msg: str) -> bool:
    m = msg.lower()
    return any(k in m for k in ("safety", "policy", "violat", "blocked", "prohibited", "sensitive", "responsible ai"))


def is_retryable(msg: str) -> bool:
    """Chỉ thử lại với lỗi tạm thời (quá hạn mức, lỗi máy chủ, mạng). Lỗi tham số/quyền thì thử lại vô ích."""
    m = msg.lower()
    if is_policy_error(m):
        return False
    if any(k in m for k in ("invalid_grant", "400", "invalid_argument", "403", "permission", "401", "unauthenticated",
                             "404", "not_found", "not found", "billing")):
        return False
    return True


@dataclass
class VideoRequest:
    prompt: str
    image: str | None = None        # ảnh đầu (Image to Video / Start-End)
    last_frame: str | None = None   # ảnh cuối (Start-End)
    references: list[str] = field(default_factory=list)  # ảnh nhân vật


def _image(path: str):
    from google.genai import types
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return types.Image(image_bytes=Path(path).read_bytes(), mime_type=mime)


class VeoClient:
    def __init__(self, s: Settings):
        from google import genai
        self.s = s
        creds = None
        if s.credentials_file:
            from google.oauth2 import service_account
            creds = service_account.Credentials.from_service_account_file(
                s.credentials_file, scopes=["https://www.googleapis.com/auth/cloud-platform"])
        project = s.project_id or getattr(creds, "project_id", None)
        if not project:
            raise ValueError("Chưa nhập Project ID của Google Cloud")
        self.creds = creds
        self.client = genai.Client(vertexai=True, project=project, location=s.location, credentials=creds)

    def submit(self, req: VideoRequest):
        """Gửi yêu cầu tạo video (bị tính phí). Trả về operation để theo dõi."""
        from google.genai import types
        s = self.s
        duration = s.duration
        refs = None
        if req.references:
            duration = 8  # Veo yêu cầu 8 giây khi dùng ảnh tham chiếu
            refs = [types.VideoGenerationReferenceImage(image=_image(p), reference_type="ASSET")
                    for p in req.references]
        cfg = types.GenerateVideosConfig(
            number_of_videos=1,
            duration_seconds=duration,
            aspect_ratio=s.aspect,
            resolution=s.resolution,
            generate_audio=s.generate_audio,
            negative_prompt=s.negative_prompt or None,
            last_frame=_image(req.last_frame) if req.last_frame else None,
            reference_images=refs,
        )
        return self.client.models.generate_videos(
            model=s.model, prompt=req.prompt,
            image=_image(req.image) if req.image else None, config=cfg)

    @staticmethod
    def done(op) -> bool:
        return bool(op.done)

    def poll(self, op):
        """Hỏi trạng thái một lần. Lỗi mạng ở đây KHÔNG làm mất video: chỉ cần hỏi lại."""
        return self.client.operations.get(op)

    def result(self, op) -> bytes:
        if op.error:
            err = str(op.error)
            if is_policy_error(err):
                raise BlockedError(f"Bị chặn: {err}")
            raise RuntimeError(f"Google báo lỗi: {err}")
        resp = op.response or op.result
        vids = (resp.generated_videos if resp else None) or []
        if not vids:
            reasons = getattr(resp, "rai_media_filtered_reasons", None) if resp else None
            raise BlockedError("Bị bộ lọc an toàn chặn" + (f": {'; '.join(reasons)}" if reasons else ""))
        video = vids[0].video
        if video.video_bytes:
            return video.video_bytes
        if video.uri:
            return self._download_gcs(video.uri)
        raise RuntimeError("Google không trả về dữ liệu video")

    def _download_gcs(self, uri: str) -> bytes:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        from urllib.parse import quote
        creds = self.creds or google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])[0]
        bucket, _, name = uri.removeprefix("gs://").partition("/")
        url = f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{quote(name, safe='')}?alt=media"
        r = AuthorizedSession(creds).get(url, timeout=300)
        r.raise_for_status()
        return r.content


class FakeVeoClient:
    """Giả lập để thử giao diện mà không tốn tiền (bật bằng biến môi trường VEO_FAKE=1)."""

    def __init__(self, s: Settings):
        self.s = s

    def submit(self, req: VideoRequest):
        import itertools
        if "FAIL" in req.prompt:
            raise RuntimeError("[giả lập] 503 UNAVAILABLE lỗi mạng")
        if "BADARG" in req.prompt:
            raise RuntimeError("[giả lập] 400 INVALID_ARGUMENT")
        return {"req": req, "t": time.time(), "polls": 0}

    def poll(self, op):
        op["polls"] += 1
        if "POLLERR" in op["req"].prompt and op["polls"] == 1:
            raise RuntimeError("[giả lập] mất mạng khi hỏi trạng thái")
        return op

    def done(self, op) -> bool:
        return time.time() - op["t"] >= float(os.environ.get("VEO_FAKE_DELAY", "1"))

    def result(self, op) -> bytes:
        import subprocess, tempfile, zlib
        from .media import ffmpeg_exe
        req = op["req"]
        if "BLOCK" in req.prompt:
            raise BlockedError("[giả lập] Bị bộ lọc an toàn chặn")
        w, h = (1280, 720) if self.s.aspect == "16:9" else (720, 1280)
        color = "0x%06x" % (zlib.crc32(req.prompt.encode()) & 0xFFFFFF)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "v.mp4"
            subprocess.run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:d=2:r=24",
                            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)],
                           capture_output=True, check=True)
            return out.read_bytes()


def make_client(s: Settings):
    if getattr(s, "video_source", "api") == "flow":
        from .flow_client import FlowClient
        return FlowClient(s)
    if os.environ.get("VEO_FAKE") == "1":
        return FakeVeoClient(s)
    return VeoClient(s)
