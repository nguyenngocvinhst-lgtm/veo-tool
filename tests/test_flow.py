"""Kiểm thử chế độ Flow với trang Flow GIẢ + Chrome chạy ngầm (không cần tài khoản Google).
Bỏ qua nếu máy không có playwright hoặc Chrome."""
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
os.environ["VEO_FLOW_HEADLESS"] = "1"

pw = pytest.importorskip("playwright")
from veo_tool import flow_client as fc  # noqa: E402
from veo_tool.config import Settings  # noqa: E402
from veo_tool.jobs import DONE, FAILED, Runner, build_jobs  # noqa: E402
from veo_tool.veo_client import make_client  # noqa: E402

if not fc.find_browser():
    pytest.skip("không có Chrome", allow_module_level=True)

from tests import fake_flow_server as srv_mod  # noqa: E402


def test_pure_helpers():
    assert fc.norm("Cô gái  ĐANG chạy") == "co gai dang chay"
    t = '{"a":"https:\\/\\/storage.googleapis.com\\/x\\/v.mp4?sig\\u003d1","b":"https://x.com/t.jpg"}'
    assert fc.extract_video_urls(t) == ["https://storage.googleapis.com/x/v.mp4?sig=1"]
    u = fc.extract_video_urls('["https://lh3.googleusercontent.com/abc=m22","https://fonts.gstatic.com/x"]')
    assert u == ["https://lh3.googleusercontent.com/abc=m22"]
    recs = fc.find_records('{"items":[{"id":"media_aaaaaaaaaaaaaaaaaa","prompt":"a cat","u":"https://h/v.mp4"},'
                           '{"id":"media_bbbbbbbbbbbbbbbbbb","prompt":"a dog","u":"https://h/w.mp4"}]}', "a dog")
    assert len(recs) == 1 and recs[0]["urls"] == ["https://h/w.mp4"] and "media_bbbbbbbbbbbbbbbbbb" in recs[0]["ids"]
    sel = fc.DEFAULT_SELECTORS
    assert fc.classify_failure("This might violate our policies", sel) == "policy"
    assert fc.classify_failure("Bạn đã hết credit", sel) == "quota"


def kill_browser(port):
    """Tắt Chrome điều khiển ở cổng này (chạy được cả Windows lẫn Linux/macOS)."""
    import subprocess
    if os.name == "nt":
        ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "
              f"'remote-debugging-port={port}' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force "
              "-ErrorAction SilentlyContinue }")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False, capture_output=True)
    else:
        subprocess.run(["pkill", "-f", f"remote-debugging-port={port}"], check=False)
    time.sleep(1)


def _run(mode, prompts, parallel, tmp_path, port, image=False):
    os.environ["APPDATA"] = str(tmp_path / "appdata")  # hồ sơ Chrome riêng cho từng bài
    server = srv_mod.start()
    path = ("agent/project/abc" if mode.startswith("agent") else "nf/project/abc" if mode.startswith("asb")
            else "fx/tools/flow/project/abc")
    url = f"http://127.0.0.1:{server.server_address[1]}/{path}?mode={mode}"
    s = Settings(video_source="flow", flow_url=url, flow_parallel=parallel, flow_port=port,
                 output_dir=str(tmp_path), poll_seconds=1, max_retries=1, skip_existing=False)
    fc._session = None
    images = None
    if image:
        from PIL import Image
        images = []
        for i in range(len(prompts)):
            p = tmp_path / f"img{i}.png"
            Image.new("RGB", (160, 90), (i * 40, 100, 200)).save(p)
            images.append(str(p))
    jobs = build_jobs("image" if image else "text", prompts, s, images=images)
    done = []
    r = Runner(make_client, s, lambda j: None, lambda: done.append(1))
    r.start(jobs, s)
    t0 = time.time()
    while not done and time.time() - t0 < 180:
        time.sleep(0.5)
    server.shutdown()
    kill_browser(port)
    return jobs, server


def _check(jobs):
    for j in jobs:
        if "BLOCK" in j.prompt:
            assert j.status == FAILED, j.message
            continue
        assert j.status == DONE, f"{j.prompt}: {j.message}"
        assert Path(j.output).read_bytes() == srv_mod.video_for(j.prompt), f"sai video cho {j.prompt}"


PROMPTS = ["a red fox runs in snow", "SLOW a cat sleeps on a sofa", "a boat on a calm lake at dawn",
           "BLOCK something bad", "children play football in a park"]


@pytest.mark.parametrize("mode,parallel", [("both", 3), ("net", 2), ("dom", 2), ("notext", 1)])
def test_flow_modes(tmp_path, mode, parallel):
    port = {"both": 9411, "net": 9412, "dom": 9413, "notext": 9414}[mode]
    prompts = PROMPTS if mode != "notext" else [p for p in PROMPTS if "BLOCK" not in p][:3]
    jobs, _ = _run(mode, prompts, parallel, tmp_path, port)
    _check(jobs)


@pytest.mark.parametrize("parallel", [1, 2])
def test_flow_agent_ui(tmp_path, parallel):
    """Giao diện Flow 12/2026 (khung trò chuyện, có tiện ích AITOPIA chèn ô giả)."""
    prompts = ["a red fox runs in snow", "a boat on a calm lake at dawn", "BLOCK something bad",
               "children play football in a park"]
    jobs, _ = _run("agent", prompts, parallel, tmp_path, 9420 + parallel)
    _check(jobs)
    sent = [u["sent"] for u in srv_mod.UPLOADS if "sent" in u and u.get("prompt") in prompts]
    assert sent and all(x.startswith("Create exactly 1 video") for x in sent), sent
    assert not any(srv_mod.WRONG_CLICKS), "đã bấm nhầm nút của tiện ích AITOPIA"


@pytest.mark.parametrize("mode,parallel,port", [("asb", 1, 9430), ("asb", 3, 9431), ("asbimg", 2, 9432)])
def test_flow_new_asb(tmp_path, mode, parallel, port):
    """Flow mới: video là ảnh /asb/ không kèm chữ → mở ô đọc prompt; tải qua link hoặc nút Tải xuống 720p."""
    prompts = PROMPTS if parallel > 1 else ["a red fox runs in snow", "a boat on a calm lake at dawn"]
    jobs, _ = _run(mode, prompts, parallel, tmp_path, port)
    _check(jobs)


@pytest.mark.parametrize("mode,port", [("asbsticky", 9434), ("asbflaky", 9435)])
def test_flow_new_asb_hard(tmp_path, mode, port):
    """Trình xem video không đóng bằng Esc (phải bấm Quay lại) / Flow bỏ qua cú bấm Gửi: vẫn đúng video từng cảnh."""
    srv_mod.UPLOADS.clear()
    jobs, _ = _run(mode, PROMPTS, 3, tmp_path, port)
    _check(jobs)
    sent = [u for u in srv_mod.UPLOADS if u.get("prompt") in PROMPTS and u.get("id", "").startswith("AEOJ")]
    assert len(sent) == len({u["prompt"] for u in sent}), "gửi 1 prompt 2 lần"


def test_flow_new_asb_collection(tmp_path, monkeypatch):
    monkeypatch.setattr(fc.FlowSession, "COLLECT_AFTER", 12)
    jobs, _ = _run("asbcoll", ["a red fox runs in snow", "a boat on a calm lake at dawn"], 2, tmp_path, 9436)
    _check(jobs)


@pytest.mark.parametrize("parallel,port", [(3, 9433)])
def test_flow_new_asb_shared_prefix(tmp_path, parallel, port):
    jobs, _ = _run("asb", SHARED, parallel, tmp_path, port)
    _check(jobs)


def test_flow_agent_image(tmp_path):
    jobs, _ = _run("agent", ["a dog jumps high", "a bird flies away"], 1, tmp_path, 9425, image=True)
    _check(jobs)
    frames = [u.get("frame", "") for u in srv_mod.UPLOADS if u.get("prompt") in ("a dog jumps high", "a bird flies away")]
    assert len(frames) == 2 and all(f.startswith(("001_start", "002_start")) for f in frames), frames


def test_flow_image(tmp_path):
    jobs, _ = _run("both", ["a dog jumps", "a bird flies"], 1, tmp_path, 9415, image=True)
    _check(jobs)
    frames = [u.get("frame", "") for u in srv_mod.UPLOADS if u.get("prompt") in ("a dog jumps", "a bird flies")]
    assert all(f.startswith("frame:") for f in frames) and len(frames) == 2


def test_flow_agent_approve(tmp_path):
    """Flow 12/2026 hỏi 'Phê duyệt / Luôn phê duyệt trong dự án / Từ chối': tool tự bấm Luôn phê duyệt."""
    srv_mod.ALWAYS.clear()
    srv_mod.WRONG_CLICKS.clear()
    prompts = ["a red fox runs in snow", "a boat on a calm lake at dawn", "children play football in a park"]
    jobs, _ = _run("agentapprove", prompts, 1, tmp_path, 9426)
    _check(jobs)
    assert srv_mod.ALWAYS, "chưa bấm 'Luôn phê duyệt trong dự án'"
    assert not srv_mod.WRONG_CLICKS, "đã bấm nhầm Từ chối hoặc nút tiện ích"


def test_approval_timeout_is_error():
    sel = fc.DEFAULT_SELECTORS
    msg = "The generation was cancelled because the confirmation timed out, and no credits were spent."
    assert fc.classify_failure(msg, sel) == "error"


STYLE = ("Pixar-like 3D animation, soft global illumination, vibrant color palette with warm undertones, expressive "
         "character faces with large emotive eyes, rounded character designs, and detailed textures. ")
END = " no subtitles, no on-screen text, no logos, no watermark."
SHARED = [STYLE + "Living room, a boy plays a video game on the sofa, medium shot." + END,
          STYLE + "Kitchen, mother cooks noodles and smiles at the camera, close-up." + END,
          STYLE + "Garden, father waters the flowers in the morning sun, wide shot." + END,
          STYLE + "Bedroom, grandmother reads a story book by lamp light, close-up." + END]


def test_unique_snippet():
    snips = [fc.unique_snippet(p, SHARED) for p in SHARED]
    assert len(set(snips)) == 4
    for s, p in zip(snips, SHARED):
        assert s in fc.norm(p) and sum(s in fc.norm(q) for q in SHARED) == 1


@pytest.mark.parametrize("mode,parallel,port", [("agent", 3, 9427), ("both", 3, 9428), ("dom", 2, 9429)])
def test_flow_shared_style_prefix(tmp_path, mode, parallel, port):
    """Prompt Xưởng Prompt chung đoạn phong cách dài ở đầu + câu chung ở cuối: không được gán nhầm video."""
    jobs, _ = _run(mode, SHARED, parallel, tmp_path, port)
    _check(jobs)


def test_owner_with_shared_prefix():
    """Video nằm ngay sau prompt cảnh 1 phải thuộc cảnh 1, kể cả khi 3 prompt chung 40 ký tự đầu."""
    s = fc.FlowSession()
    s.prepare_batch(SHARED[:3])
    ops = []
    for p in SHARED[:3]:
        o = {"prompt": p, "snip": fc.unique_snippet(p, s.batch_prompts), "state": "running"}
        ops.append(o)
    s.history = list(ops)
    for i, p in enumerate(SHARED[:3]):
        assert s._owner({"text": "", "before": "user: " + p + " bot: day la video cua ban"}) is ops[i]
        assert s._owner({"text": p}) is ops[i]


def test_worker_never_resubmits_started_job():
    """Gửi đã bắt đầu thì chờ tới xong (không báo lỗi để gửi lại); việc chưa chạy thì hủy hẳn khỏi hàng đợi."""
    w = fc._Worker()
    ran = []

    def slow(tag, secs):
        time.sleep(secs)
        ran.append(tag)
        return tag

    import threading as th
    res = {}
    t1 = th.Thread(target=lambda: res.setdefault("a", w.call(slow, "a", 1.5, timeout=0.3, wait_if_started=True)))
    t1.start()
    time.sleep(0.1)
    with pytest.raises(RuntimeError, match="chưa gửi"):
        w.call(slow, "b", 0.1, timeout=0.3, wait_if_started=True)  # đang xếp hàng sau "a" → hủy
    t1.join()
    time.sleep(0.5)
    assert res["a"] == "a" and ran == ["a"], ran  # "b" không bao giờ chạy


def test_snippet_avoids_quotes():
    a = 'In the sunny garden at sunrise the little boy runs very fast. Kai says "we are a family" warmly.'
    b = 'In the dark kitchen at night the old woman cooks noodle soup. Kai says "we are a family" warmly.'
    s = fc.unique_snippet(a, [a, b])
    assert '"' not in s and s in fc.norm(a) and s not in fc.norm(b)


def test_download_error_never_resubmits(monkeypatch):
    """Video đã xong trên Flow mà tải về lỗi: chỉ tải lại, rồi báo lỗi KHÔNG thử lại (không gửi lại prompt)."""
    from veo_tool.veo_client import NonRetryableError
    calls = {"dl": 0, "forget": 0}

    class Sess:
        def download(self, op):
            calls["dl"] += 1
            raise RuntimeError("Trình duyệt Flow bận")

        def forget(self, op):
            calls["forget"] += 1

    c = fc.FlowClient.__new__(fc.FlowClient)
    c.sess = Sess()
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    with pytest.raises(NonRetryableError, match="tải tay"):
        c.result({"state": "done"})
    assert calls == {"dl": 3, "forget": 1}
