"""Kiểm thử ở chế độ giả lập: python -m pytest tests  (không gọi Google, không tốn tiền)."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ["VEO_FAKE"] = "1"
os.environ["VEO_FAKE_DELAY"] = "0.5"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veo_tool.config import Settings, estimate_cost  # noqa: E402
from veo_tool.jobs import DONE, FAILED, PENDING, SKIPPED, Runner, build_jobs  # noqa: E402
from veo_tool.media import concat_videos, extract_last_frame, ffmpeg_exe, probe  # noqa: E402
from veo_tool.veo_client import FakeVeoClient  # noqa: E402


class Counting(FakeVeoClient):
    def __init__(self, s):
        super().__init__(s)
        self.submits = 0
        self.active = 0
        self.max_active = 0
        self.lock = threading.Lock()

    def submit(self, req):
        with self.lock:
            self.submits += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            return super().submit(req)
        except Exception:
            with self.lock:
                self.active -= 1
            raise

    def result(self, op):
        try:
            return super().result(op)
        finally:
            with self.lock:
                self.active -= 1


def run(jobs, s, client=None, stop_after=None):
    client = client or Counting(s)
    done = threading.Event()
    r = Runner(lambda _s: client, s, lambda j: None, done.set)
    r._sleep = lambda sec, ev: ev.wait(min(sec, 0.05))  # bỏ thời gian chờ dài khi test
    r._throttle = lambda: None
    r.start(jobs, s)
    if stop_after:
        time.sleep(stop_after)
        r.stop()
    assert done.wait(60)
    return client


def settings(tmp, **kw):
    s = Settings(output_dir=str(tmp), poll_seconds=0, concurrency=5, max_retries=3)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_parallel_limit_and_all_done(tmp_path):
    s = settings(tmp_path)
    jobs = build_jobs("text", [f"scene {i}" for i in range(12)], s)
    c = run(jobs, s)
    assert all(j.status == DONE for j in jobs)
    assert c.max_active <= 5 and c.max_active >= 2
    assert len(list(tmp_path.glob("Scene_*.mp4"))) == 12
    assert not list(tmp_path.glob("*.part"))


def test_poll_error_does_not_resubmit(tmp_path):
    s = settings(tmp_path)
    jobs = build_jobs("text", ["POLLERR x"], s)
    c = run(jobs, s)
    assert jobs[0].status == DONE and c.submits == 1


def test_transient_retry_then_fail(tmp_path):
    s = settings(tmp_path)
    jobs = build_jobs("text", ["FAIL x"], s)
    c = run(jobs, s)
    assert jobs[0].status == FAILED and c.submits == 3


def test_bad_argument_and_blocked_not_retried(tmp_path):
    s = settings(tmp_path)
    jobs = build_jobs("text", ["BADARG x", "BLOCK y"], s)
    c = run(jobs, s)
    assert [j.status for j in jobs] == [FAILED, FAILED]
    assert c.submits == 2
    assert "chặn" in jobs[1].message.lower()


def test_stop_keeps_inflight(tmp_path):
    os.environ["VEO_FAKE_DELAY"] = "1.0"
    try:
        s = settings(tmp_path, concurrency=2)
        jobs = build_jobs("text", [f"s{i}" for i in range(6)], s)
        run(jobs, s, stop_after=0.3)
        st = [j.status for j in jobs]
        assert st.count(DONE) == 2, st          # 2 video đã gửi vẫn được tải về
        assert st.count(PENDING) == 4, st
    finally:
        os.environ["VEO_FAKE_DELAY"] = "0.5"


def test_skip_existing_and_settings_snapshot(tmp_path):
    s = settings(tmp_path)
    (tmp_path / "Scene_001.mp4").write_bytes(b"x")
    (tmp_path / "Scene_002.mp4").write_bytes(b"")  # file rỗng = hỏng, phải tạo lại
    jobs = build_jobs("text", ["a", "b"], s)
    run(jobs, s)
    assert [j.status for j in jobs] == [SKIPPED, DONE]


def test_chain_uses_real_last_frame(tmp_path):
    s = settings(tmp_path)
    jobs = build_jobs("text", ["c1", "c2", "c3"], s, chain=True)
    run(jobs, s)
    assert all(j.status == DONE for j in jobs)
    assert (tmp_path / "_work" / "last_001.png").exists() and (tmp_path / "_work" / "last_002.png").exists()


def _clip(path, size, audio):
    args = [ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"testsrc=s={size}:d=1:r=24"]
    if audio:
        args += ["-f", "lavfi", "-i", "sine=d=1", "-shortest", "-c:a", "aac"]
    subprocess.run(args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], capture_output=True, check=True)


def test_concat_mixed_and_unicode_paths(tmp_path):
    d = tmp_path / "thư mục có dấu 'nháy' & space"
    d.mkdir()
    a, b, c = d / "Cảnh 1.mp4", d / "Cảnh 2.mp4", d / "Cảnh 3.mp4"
    _clip(a, "1280x720", True)
    _clip(b, "1280x720", True)
    _clip(c, "720x1280", False)  # khác tỷ lệ, không tiếng
    out = d / "NOI.mp4"
    concat_videos([str(a), str(b)], str(out))  # nối nhanh
    assert probe(str(out))["w"] == 1280
    concat_videos([str(a), str(c), str(b)], str(out))  # phải chuẩn hóa
    info = probe(str(out))
    assert (info["w"], info["h"], info["audio"]) == (1280, 720, True)
    png = extract_last_frame(str(c), str(d / "last.png"))
    assert Path(png).stat().st_size > 0


def test_cost_estimates():
    assert round(estimate_cost("veo-3.1-fast-generate-001", "1080p", 8, 90), 2) == 86.4
    assert round(estimate_cost("veo-3.1-fast-generate-001", "1080p", 8, 90, audio=False), 2) == 72.0


def test_ai_tools_fake(tmp_path):
    from veo_tool.ai_tools import WRITING_TOOLS, generate_images, run_writing_tool
    s = settings(tmp_path)
    for tool in WRITING_TOOLS:
        assert run_writing_tool(s, "gemini-2.5-flash", tool, "a\nb")
    res = generate_images(s, "imagen-4.0-fast-generate-001", ["p1", "p2", "p3"], "9:16", tmp_path / "img")
    assert all(p and not e for p, e in res) and len(res) == 3


def test_narration_end_to_end(tmp_path):
    from veo_tool.narration import build_narration, cues_to_srt, mix_into_video, parse_srt, _duration, _run
    v = tmp_path / "video.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:d=24:r=24", "-f", "lavfi",
                    "-i", "sine=f=200:d=24", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(v)], capture_output=True, check=True)
    srt = ("1\n00:00:00,000 --> 00:00:08,000\nCâu ngắn.\n\n"
           "2\n00:00:08,000 --> 00:00:16,000\n" + "rất dài " * 20 + "\n\n"
           "3\r\n00:00:16,000 --> 00:00:24,000\r\n<i>Câu cuối</i>\r\n")
    cues = parse_srt(srt)
    assert [c[2] for c in cues][::2] == ["Câu ngắn.", "Câu cuối"] and len(cues) == 3
    wav = build_narration(settings(tmp_path), cues, "vi-VN-Chirp3-HD-Aoede", 1.0, str(tmp_path / "n.wav"))
    d = _duration(wav)
    assert 17 < d < 26, d  # câu 2 dài đã được đọc nhanh hơn nhưng vẫn giữ mốc câu 3
    out = tmp_path / "out.mp4"
    mix_into_video(str(v), wav, str(out), 0.25, cues_to_srt(cues))
    err = _run([ffmpeg_exe(), "-hide_banner", "-i", str(out)], check=False).stderr
    assert "Audio:" in err and "Subtitle:" in err
    assert abs(_duration(str(out)) - 24) < 0.6
    out2 = tmp_path / "out2.mp4"
    mix_into_video(str(v), wav, str(out2), 0.0, None)  # tắt tiếng gốc, không phụ đề
    assert "Subtitle:" not in _run([ffmpeg_exe(), "-hide_banner", "-i", str(out2)], check=False).stderr


def test_checks_fake_and_models():
    from veo_tool.checks import run_checks
    from veo_tool.ai_tools import IMAGE_MODELS
    from veo_tool.prompt_studio import TEXT_MODELS
    assert all(ok for ok, _, _ in run_checks(Settings(), "x", "y", log=lambda m: None))
    assert not any(m.startswith("gemini-2.5-flash") and "image" not in m for m in TEXT_MODELS)  # 2.5 đã ngừng
    assert not any(m.startswith("imagen-4") for m in IMAGE_MODELS)  # Imagen 4 đã ngừng


def test_vbee_split_and_fake(tmp_path):
    from veo_tool.vbee import REALTIME_MAX, VbeeTTS, split_text
    long = ("Đây là một câu thuyết minh khá dài, có dấu phẩy. " * 20).strip()
    parts = split_text(long)
    assert len(parts) > 1 and all(len(p) <= REALTIME_MAX for p in parts)
    assert " ".join(parts).split() == long.split()
    assert split_text("x" * 700) and all(len(p) <= REALTIME_MAX for p in split_text("x" * 700))
    v = VbeeTTS("", "")
    assert v.list_voices()
    wav = v.synthesize("Xin chào các bạn", "hn_female_ngochuyen_full_48k-fhg", 1.2)
    assert wav[:4] == b"RIFF"


def test_vbee_narration_fake(tmp_path):
    from veo_tool.narration import build_narration, _duration
    cues = [(0, 4, "Câu một."), (4, 8, "Câu hai.")]
    wav = build_narration(settings(tmp_path), cues, "hn_female_ngochuyen_full_48k-fhg", 1.0,
                          str(tmp_path / "v.wav"), provider="vbee")
    assert 4 < _duration(wav) < 9


def test_vbee_http_flow(monkeypatch, tmp_path):
    """Giả lập máy chủ Vbee: giọng không có realtime → tự chuyển batch rồi hỏi kết quả."""
    import veo_tool.vbee as vb
    from veo_tool.media import _run, ffmpeg_exe
    mp3 = tmp_path / "a.mp3"
    _run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", "sine=f=300:d=1", str(mp3)])
    audio = mp3.read_bytes()
    calls = []

    class R:
        def __init__(self, code, js=None, content=b"", ctype="application/json"):
            self.status_code, self._js, self.content, self.headers = code, js, content, {"Content-Type": ctype}
            self.text = str(js)

        def json(self):
            return self._js

        def raise_for_status(self):
            pass

    class Sess:
        def post(self, url, json=None, headers=None, timeout=None):
            calls.append(("POST", json["mode"]))
            assert headers["App-Id"] == "app" and headers["Authorization"] == "Bearer tok"
            if json["mode"] == "sync":
                return R(400, {"error": {"code": "BAD_REQUEST", "message": "voiceCode is not supported"}})
            return R(200, {"requestId": "r1", "status": "PROCESSING"})

        def get(self, url, headers=None, params=None, timeout=None):
            calls.append(("GET", url))
            if url.endswith("/requests/r1"):
                n = sum(1 for c in calls if c[1] == url)
                return R(200, {"requestId": "r1", "status": "COMPLETED" if n > 1 else "PROCESSING",
                               "audioLink": "https://x/a.mp3"})
            if url == "https://x/a.mp3":
                return R(200, None, audio, "audio/mpeg")
            assert params["voiceOwnership"] in ("VBEE", "PERSONAL") and "language_code" not in params
            if params["voiceOwnership"] == "PERSONAL":
                return R(400, {"status": 0, "error_code": 400, "error_message": "x"})
            return R(200, {"status": 1, "result": {"voices": [{"code": "c1", "name": "A", "gender": "female"}],
                                                    "pagination": {"has_next_page": False}}})

    monkeypatch.setenv("VEO_FAKE", "0")
    monkeypatch.setattr(vb.time, "sleep", lambda s: None)
    t = vb.VbeeTTS("app", "Bearer tok")
    t.http = Sess()
    assert t.list_voices()[0]["code"] == "c1"
    wav = t.synthesize("Xin chào", "sg_x", 1.0)
    assert wav[:4] == b"RIFF" and ("POST", "async") in calls
    calls.clear()
    t.synthesize("Lần hai", "sg_x", 1.0)  # đã nhớ giọng chỉ có batch → không thử sync nữa
    assert ("POST", "sync") not in calls


def test_vbee_token_hints():
    from veo_tool.vbee import VbeeTTS
    import os
    os.environ["VEO_FAKE"] = "0"
    try:
        app = "7f1e2450-fd16-4337-9549-356f0f1f3ec0"
        assert "App ID" in VbeeTTS(app, app).token_problem()
        assert "copy thiếu" in VbeeTTS(app, "abc123").token_problem()
        assert VbeeTTS(app, "Bearer eyJhbGciOiJ.eyJhcHAi\n.sig ").token_problem() == ""
    finally:
        os.environ["VEO_FAKE"] = "1"


def test_hard_stop_is_immediate_even_if_client_stuck(tmp_path):
    """Dừng ngay: không chờ luồng đang kẹt (vd Flow đang gửi/đọc trang), bỏ các lượt gửi còn xếp hàng."""
    class Stuck(FakeVeoClient):
        cancelled = False

        def submit(self, req):
            time.sleep(8)  # giả lập trình duyệt Flow đang bận
            return super().submit(req)

        def cancel_pending(self):
            Stuck.cancelled = True

    s = settings(tmp_path, concurrency=2)
    jobs = build_jobs("text", [f"k{i}" for i in range(5)], s)
    client = Stuck(s)
    done = threading.Event()
    r = Runner(lambda _s: client, s, lambda j: None, done.set)
    r._throttle = lambda: None
    r.start(jobs, s)
    time.sleep(0.5)
    r.stop(); r.stop()  # Dừng ngay
    t = time.time()
    assert done.wait(5), "Dừng ngay phải xong trong vài giây"
    assert time.time() - t < 5 and Stuck.cancelled and not r.running


def test_vbee_package_without_realtime_falls_back_to_batch(tmp_path, monkeypatch):
    """Gói Vbee không có Realtime (400 'not supported in user package') → tự dùng Batch, nhớ cho lần sau."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("VEO_FAKE", raising=False)
    from veo_tool import vbee
    v = vbee.VbeeTTS("app123", "eyJtoken")
    calls = []

    def sync(text, voice, speed):
        calls.append("sync")
        raise vbee.VbeeError("Vbee lỗi 400 BAD_REQUEST: This feature is not supported in user package")

    v._sync = sync
    v._async = lambda text, voice, speed: calls.append("async") or b"mp3"
    assert v._raw("Xin chào", "hn_female", 1.0) == b"mp3"
    assert v._raw("Câu hai", "hn_female", 1.0) == b"mp3"
    assert calls == ["sync", "async", "async"]
    v2 = vbee.VbeeTTS("app123", "eyJtoken")  # lần mở tool sau: nhớ luôn
    assert v2.no_sync
    monkeypatch.setenv("VEO_FAKE", "1")
