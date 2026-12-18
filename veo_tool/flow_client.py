"""Tạo video qua Google Flow (labs.google/fx/tools/flow) bằng tài khoản Google AI Pro/Ultra CỦA BẠN.

Cách làm: tool mở Chrome (hoặc Edge) thật với một hồ sơ riêng, bạn tự đăng nhập 1 lần. Khi chạy, tool
điều khiển chính trang Flow đó: dán prompt, (tải ảnh lên nếu là Image to Video), bấm Tạo, chờ video xong rồi tải về.

Không dùng API trả phí, chỉ trừ credit Flow trong gói của bạn.
Lưu ý: tự động hóa Flow trái điều khoản của Google, tài khoản có thể bị giới hạn/khóa; Flow đổi giao diện thì
phần này có thể hỏng. Các "selector" (cách tìm ô prompt, nút Tạo…) nằm trong file flow_selectors.json ở thư mục
cài đặt để sửa nhanh mà không cần bản mới.

Playwright (sync API) không dùng chung được giữa nhiều luồng, nên mọi thao tác trình duyệt chạy trên MỘT luồng
riêng (_Worker); các luồng của hàng đợi chỉ gửi việc sang và chờ kết quả.
"""
from __future__ import annotations

import base64
import hashlib
import itertools
import json
import os
import queue
from concurrent.futures import TimeoutError as FutureTimeout
import re
import shutil
import socket
import subprocess
import threading
import time
import unicodedata
from concurrent.futures import Future
from pathlib import Path
from urllib.request import urlopen

from .config import Settings, config_dir
from .veo_client import BlockedError, NonRetryableError, VideoRequest, is_policy_error

DEFAULT_FLOW_URL = "https://flow.google.com/"

SELECTORS_VERSION = "1.0.14"
DEFAULT_SELECTORS: dict = {
    "_phien_ban": SELECTORS_VERSION,
    "_ghi_chu": "File này tool tự tạo. Khi Flow đổi giao diện có thể sửa các selector (CSS/Playwright) ở đây. "
                "Xóa file để quay về mặc định.",
    # ô nhập prompt: lấy ô ĐANG HIỆN đầu tiên khớp
    "prompt_box": [
        "div.ProseMirror[role='textbox']", "[role='textbox'][aria-label*='tạo gì' i]",
        "[role='textbox'][aria-label*='create' i]", "[contenteditable='true'][role='textbox']",
        "textarea[placeholder*='video' i]", "div[contenteditable='true']", "textarea",
    ],
    # bỏ qua ô/nút do tiện ích trình duyệt chèn vào (AITOPIA, trợ lý AI…)
    "ignore_inside": ["[class*='ait-']", "[class*='aifnmjmchg']", "[class*='aitopia']", "[id*='aitopia']",
                      "[class*='monica']", "[class*='sider']", "[class*='maxai']", "[class*='harpa']"],
    # nút gửi / tạo video
    "submit_button": [
        "button.generate-icon-button", "button[aria-label='Bắt đầu tạo']", "button[aria-label*='Bắt đầu tạo' i]",
        "button[aria-label*='Create' i]", "button[aria-label*='Generate' i]", "button[aria-label*='Send' i]",
        "button[aria-label*='Tạo' i]", "button[aria-label*='Gửi' i]",
        "button:has(i:text-is('arrow_forward'))", "button:has(i:text-is('send'))", "button[type='submit']",
    ],
    # nút mở project mới khi đang ở trang chủ Flow
    "new_project_button": [
        "button.projects-grid-new-project-button", "button:has-text('New project')", "a:has-text('New project')", "button:has-text('Dự án mới')",
        "a:has-text('Dự án mới')", "button:has-text('Tạo dự án')",
    ],
    # Flow tự gom video vào bộ sưu tập (tên đúng như dưới) → tool mở vào tìm khi cảnh chờ quá 5 phút
    "collection_names": ["Bộ sưu tập chưa có tên", "Untitled collection"],
    # mở 1 video (bấm vào ô) → thanh trên có nút tải xuống → menu chọn chất lượng
    "download_button": ["button[aria-label='Tải nội dung nghe nhìn xuống']", "button[aria-label*='Tải' i][aria-label*='xuống' i]",
                        "button[aria-label*='Download' i]", "button:has(i:text-is('download'))"],
    "download_quality": ["[role=menuitem]:has-text('Kích thước gốc')", "[role=menuitem]:has-text('720p')",
                         "button:has-text('Kích thước gốc')", "[role=menuitem]:has-text('Original size')",
                         "button:has-text('720p')", "[role=menuitem]:has-text('1080p')"],
    "close_viewer": ["button[aria-label*='quay lại' i]", "button[aria-label*='Back' i]", "button:has-text('Xong')",
                     "button:has-text('Done')"],
    # trang chủ Flow (12/2026): nút "Dự án mới" nằm trong tab "Dự án"
    "projects_tab": ["button:has-text('Dự án')", "[role=tab]:has-text('Dự án')", "button:has-text('Projects')",
                     "[role=tab]:has-text('Projects')"],
    # chỗ tải ảnh lên (Image to Video / Frames to Video)
    "add_image_button": [
        "button[aria-label*='Thêm thành phần' i]", "button[aria-label*='Add to prompt' i]",
        "button[aria-label*='Add media' i]",
        "button[aria-label*='Add' i]:has(i:text-is('add'))", "button:has(i:text-is('add'))",
        "button[aria-label*='frame' i]", "button[aria-label*='image' i]",
    ],
    "upload_button": ["button:has-text('Upload')", "button:has-text('Tải lên')", "[role='menuitem']:has-text('Tải lên')",
                      "[role='menuitem']:has-text('Upload')", "button:has(i:text-is('upload'))",
                      "[role='menuitem']:has(i:text-is('upload'))"],
    "file_input": ["input[type='file']"],
    "after_upload_buttons": [
        "button:has-text('Crop and save')", "button:has-text('Cắt và lưu')", "button:has-text('Crop and Save')",
        "button:has-text('Save')", "button:has-text('Lưu')", "button:has-text('Done')", "button:has-text('Xong')",
    ],
    # chữ báo lỗi / bị chặn / hết lượt (so sánh chữ thường, không dấu)
    "error_words": ["failed", "something went wrong", "khong thanh cong", "da xay ra loi", "that bai", "generation failed",
                    "confirmation timed out", "generation was cancelled", "het thoi gian xac nhan", "da bi huy"],
    # Flow (12/2026) hỏi "Bạn có muốn tôi bắt đầu tạo... với chi phí N tín dụng không?" → tool tự bấm.
    # Bấm "Luôn phê duyệt trong dự án" trước để các cảnh sau Flow không hỏi lại.
    "approve_always_texts": ["Luôn phê duyệt trong dự án", "Always approve in project", "Always approve in this project",
                             "Always approve"],
    "approve_texts": ["Phê duyệt", "Approve"],
    "policy_words": ["policy", "violat", "chinh sach", "vi pham", "unsafe", "might violate", "harmful"],
    "quota_words": ["out of credits", "not enough credits", "het credit", "khong du credit", "limit reached",
                    "too many", "qua nhieu", "try again later", "thu lai sau"],
    "login_hosts": ["accounts.google.com"],
    # Flow mới (khung trò chuyện "Bạn muốn tạo gì?"): thêm câu dặn trước prompt để chắc chắn tạo VIDEO
    "prompt_prefix": "Create exactly 1 video (not an image), do not ask questions, use this prompt exactly: ",
}


def load_selectors() -> dict:
    p = config_dir() / "flow_selectors.json"
    sel = json.loads(json.dumps(DEFAULT_SELECTORS))
    if p.exists():
        try:
            user = json.loads(p.read_text(encoding="utf-8"))
            if user.get("_phien_ban") != SELECTORS_VERSION:  # file của bản cũ → ghi đè bằng mặc định mới
                raise ValueError("old")
            for k, v in user.items():
                if k in sel and type(v) is type(sel[k]):
                    sel[k] = v
        except Exception:
            try:
                p.write_text(json.dumps(DEFAULT_SELECTORS, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
    else:
        try:
            p.write_text(json.dumps(DEFAULT_SELECTORS, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return sel


# ---------------------------------------------------------------- tiện ích thuần (có kiểm thử)

def norm(s: str) -> str:
    """Chữ thường, bỏ dấu, gộp khoảng trắng: để so prompt / chữ báo lỗi cho chắc."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "d")
    return re.sub(r"\s+", " ", s).strip().lower()


def snippet(prompt: str, n: int = 40) -> str:
    return norm(prompt)[:n]


def unique_snippet(prompt: str, others, n: int = 40) -> str:
    """Đoạn chữ 40 ký tự CHỈ có trong prompt này (không có trong các prompt khác cùng lượt).
    Prompt từ Xưởng Prompt có chung đoạn phong cách ở đầu và câu "no subtitles…" ở cuối, nên không thể nhận diện
    bằng 40 ký tự đầu. Tìm từ cuối về đầu: đoạn gần cuối nằm sát video nhất trên trang."""
    p = norm(prompt)
    if len(p) <= n:
        return p
    others = [o for o in {norm(x) for x in others} if o and o != p]
    if not others:
        return p[:n]
    fallback = ""
    for start in range(len(p) - n, -1, -5):
        w = p[start:start + n]
        if not any(w in o for o in others):
            if not any(c in w for c in "\"'\\"):
                return w  # ưu tiên đoạn không có ngoặc kép (JSON của Flow thoát ký tự này → khó so)
            fallback = fallback or w
    return fallback or p[:n]  # prompt trùng hẳn với prompt khác: không phân biệt được


_URL_RE = re.compile(r"https?://[^\s\"'\\<>)\]]+")
_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico")


def unescape_text(t: str) -> str:
    return (t.replace("\\u003d", "=").replace("\\u0026", "&").replace("\\u002F", "/").replace("\\u002f", "/")
            .replace("\\/", "/").replace("\\\\", "\\"))


_SKIP_HOSTS = ("fonts.g", "gstatic.com", "www.google.com", "accounts.google", "support.google", "policies.google",
               "schema.org", "w3.org", "googletagmanager", "google-analytics", "youtube.com", "goo.gl", "g.co/")


def extract_video_urls(text: str) -> list[str]:
    """Tìm link CÓ THỂ là video trong phản hồi mạng của Flow (JSON/batchexecute).
    Link chắc chắn là video xếp trước; link chưa rõ (googleusercontent…) xếp sau, khi tải sẽ kiểm tra lại."""
    sure, maybe = [], []
    for u in _URL_RE.findall(unescape_text(text or "")):
        u = u.rstrip(",;")
        low = u.lower().split("?")[0]
        if low.endswith(_IMG_EXT) or "thumbnail" in low or "/image" in low or any(h in low for h in _SKIP_HOSTS):
            continue
        if ".mp4" in low or "video" in low or "fife" in u.lower():
            if u not in sure:
                sure.append(u)
        elif ("storage.googleapis.com" in low or "googleusercontent.com" in low or "/media" in low
              or "download" in low):
            if u not in maybe:
                maybe.append(u)
    return sure + [u for u in maybe if u not in sure]


def _loads_loose(text: str):
    t = text.strip()
    if t.startswith(")]}'"):
        t = t[4:].lstrip()
    try:
        return json.loads(t)
    except Exception:
        pass
    # batchexecute: nhiều dòng "độ dài" + JSON
    out = []
    for line in t.splitlines():
        line = line.strip()
        if line[:1] in "[{":
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out or None


_ID_RE = re.compile(r"^[A-Za-z0-9_\-:/.]{16,200}$")


def find_records(text: str, snip: str) -> list[dict]:
    """Trong 1 phản hồi JSON, tìm các 'bản ghi' nhỏ nhất vừa chứa prompt (snip) vừa chứa link video.
    Trả về [{"urls": [...], "ids": set(...), "failed": bool}]."""
    data = _loads_loose(text)
    if data is None:
        return []
    found: list[dict] = []

    def walk(node, depth=0):
        hp, urls, ids, fail = False, [], set(), False
        if depth > 60:
            return hp, urls, ids, fail
        if isinstance(node, str):
            st = node.strip()
            if st[:1] in "[{" and len(st) > 20:
                try:
                    return walk(json.loads(st), depth + 1)
                except Exception:
                    pass
            if snip and snip in norm(node):
                hp = True
            urls = extract_video_urls(node) if node.startswith("http") else []
            if _ID_RE.match(node) and not node.startswith("http"):
                ids.add(node)
            if re.search(r"(?i)status[_a-z]*fail", node) or node.upper().endswith("_FAILED"):
                fail = True
            return hp, urls, ids, fail
        children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
        child_hits = False
        for ch in children:
            a, b, c, d = walk(ch, depth + 1)
            if a and (b or d) and isinstance(ch, (dict, list)):
                child_hits = True
            hp = hp or a
            urls += [u for u in b if u not in urls]
            ids |= c
            fail = fail or d
        if hp and (urls or fail) and not child_hits and isinstance(node, (dict, list)):
            found.append({"urls": list(urls), "ids": set(ids), "failed": fail and not urls,
                          "policy": fail and bool(re.search(r"(?i)unsafe|policy|filter", json.dumps(node)[:20000]))})
        return hp or False, urls, ids, fail
    walk(data)
    return found


def all_ids(text: str) -> set[str]:
    data = _loads_loose(text)
    ids: set[str] = set()

    def walk(n, d=0):
        if d > 60:
            return
        if isinstance(n, str):
            st = n.strip()
            if st[:1] in "[{" and len(st) > 20:
                try:
                    walk(json.loads(st), d + 1)
                    return
                except Exception:
                    pass
            if _ID_RE.match(n) and not n.startswith("http"):
                ids.add(n)
        elif isinstance(n, dict):
            for v in n.values():
                walk(v, d + 1)
        elif isinstance(n, list):
            for v in n:
                walk(v, d + 1)
    if data is not None:
        walk(data)
    return ids


def classify_failure(text: str, sel: dict) -> str | None:
    """Trả về 'policy' | 'quota' | 'error' | None dựa trên chữ hiển thị."""
    t = norm(text)
    if any(w in t for w in sel["policy_words"]):
        return "policy"
    if any(w in t for w in sel["quota_words"]):
        return "quota"
    if any(w in t for w in sel["error_words"]):
        return "error"
    return None


def is_mp4(data: bytes) -> bool:
    return len(data) > 1000 and data[4:8] == b"ftyp"


# ---------------------------------------------------------------- tìm & mở trình duyệt

def find_browser(custom: str = "") -> str | None:
    if custom and Path(custom).exists():
        return custom
    cands = []
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands += [Path(base) / "Google/Chrome/Application/chrome.exe",
                      Path(base) / "Microsoft/Edge/Application/msedge.exe"]
    cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")]
    for c in cands:
        if c.exists():
            return str(c)
    for name in ("chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    return None


def profile_dir() -> Path:
    d = config_dir() / "flow_profile"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _port_open(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def launch_browser(s: Settings, url: str | None = None) -> str:
    """Mở Chrome với hồ sơ riêng + cổng điều khiển. Nếu đang mở rồi thì thôi. Trả về thông báo."""
    port = int(s.flow_port or 9333)
    if _port_open(port):
        return "Trình duyệt Flow đang mở sẵn."
    exe = find_browser(s.flow_browser_path)
    if not exe:
        raise NonRetryableError("Không tìm thấy Google Chrome hoặc Microsoft Edge. Cài Chrome rồi thử lại, "
                                "hoặc chỉ đường dẫn chrome.exe trong ⚙ Cài đặt → Google Flow.")
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile_dir()}",
            "--no-first-run", "--no-default-browser-check", "--restore-last-session",
            url or s.flow_url or DEFAULT_FLOW_URL]
    if os.environ.get("VEO_FLOW_HEADLESS") == "1":  # chỉ dùng cho kiểm thử tự động
        args[1:1] = ["--headless=new", "--no-sandbox"]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    for _ in range(60):
        if _port_open(port):
            return "Đã mở trình duyệt Flow."
        time.sleep(0.5)
    raise NonRetryableError(
        "Mở được trình duyệt nhưng không điều khiển được. Hãy TẮT HẲN cửa sổ Chrome của Flow (cả biểu tượng dưới khay) "
        "rồi bấm lại. Nếu vẫn lỗi, đổi 'Cổng điều khiển' trong ⚙ Cài đặt → Google Flow.")


# ---------------------------------------------------------------- luồng Playwright riêng

class _Worker:
    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        self.t = threading.Thread(target=self._loop, daemon=True, name="flow-browser")
        self.t.start()

    def _loop(self):
        while True:
            fn, args, fut = self.q.get()
            if fut.set_running_or_notify_cancel():
                try:
                    fut.set_result(fn(*args))
                except BaseException as e:  # noqa: BLE001
                    fut.set_exception(e)

    def cancel_pending(self):
        """Bỏ mọi việc còn xếp hàng (chưa chạy)."""
        while True:
            try:
                _fn, _args, fut = self.q.get_nowait()
            except queue.Empty:
                return
            fut.cancel()

    def call(self, fn, *args, timeout: float = 600, wait_if_started: bool = False, what: str = "gửi"):
        if threading.current_thread() is self.t:
            return fn(*args)
        fut: Future = Future()
        self.q.put((fn, args, fut))
        try:
            return fut.result(timeout=timeout)
        except FutureTimeout:
            if fut.cancel():  # chưa kịp chạy: bỏ khỏi hàng đợi, chưa gửi gì lên Flow
                raise RuntimeError(f"Trình duyệt Flow bận quá {int(timeout)} giây (chưa {what}), sẽ thử lại") from None
            if wait_if_started:
                try:
                    return fut.result(timeout=900)  # đang chạy dở: chờ cho xong (tối đa 15 phút)
                except FutureTimeout:
                    raise NonRetryableError(f"Trình duyệt Flow bị treo khi {what} (quá 15 phút). Không tự gửi lại để "
                                            "tránh trừ credit 2 lần: kiểm tra cửa sổ Flow rồi bấm Tạo lại video lỗi.") from None
            raise RuntimeError(f"Trình duyệt Flow phản hồi chậm (quá {int(timeout)} giây)") from None


_CAPTURE_JS = r"""
(() => {
  if (window.__veoCapInstalled) return true;
  window.__veoCapInstalled = true; window.__veoCap = [];
  const keep = (url, text) => {
    try {
      if (!text || text.length < 30 || text.length > 8000000) return;
      if (!/https?:/.test(text)) return;
      window.__veoCap.push({url: String(url || ''), t: Date.now(), text: text});
      if (window.__veoCap.length > 400) window.__veoCap.splice(0, 200);
    } catch (e) {}
  };
  const of = window.fetch;
  window.fetch = async function (...args) {
    const r = await of.apply(this, args);
    try {
      const u = (args[0] && args[0].url) || args[0];
      const ct = (r.headers.get('content-type') || '').toLowerCase();
      if (!/image|video|audio|font|css|javascript|octet/.test(ct)) r.clone().text().then(t => keep(u, t)).catch(() => {});
    } catch (e) {}
    return r;
  };
  const oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__veoU = u; return oo.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    this.addEventListener('load', () => {
      try { if (this.responseType === '' || this.responseType === 'text') keep(this.__veoU, this.responseText); } catch (e) {}
    });
    return os.apply(this, arguments);
  };
  return true;
})()
"""

# liệt kê mọi video trên trang + chữ của "ô" chứa nó + chữ đứng NGAY TRƯỚC nó (khung trò chuyện: prompt ở bong bóng trước)
_MARK_OLD_JS = r"""
(errWords) => {
  for (const n of document.querySelectorAll('div, span, p')) {
    const t = (n.innerText || n.textContent || '').trim();
    if (!t || t.length > 400) continue;
    const low = t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
    if (errWords.some(w => low.includes(w))) n.dataset.veoOld = '1';
  }
  return true;
}
"""

_APPROVE_JS = r"""
(arg) => {
  const want = arg.texts.map(s => s.trim().toLowerCase());
  const ign = arg.ignore || [];
  const vis = e => { const r = e.getBoundingClientRect(); const st = getComputedStyle(e);
                     return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'; };
  const ignored = e => ign.some(s => { try { return !!e.closest(s); } catch (x) { return false; } });
  const found = [];
  for (const n of document.querySelectorAll('button, [role=button], [role=option], [role=menuitem], li, span, div, a')) {
    const t = (n.innerText || '').trim().toLowerCase();
    if (!t || t.length > 60) continue;
    // chữ của nút có thể kèm icon: "check\nPhê duyệt"
    const label = t.split('\n').map(x => x.trim()).filter(x => x && x !== 'check' && x !== 'done').join(' ');
    const k = want.indexOf(label);
    if (k < 0) continue;
    if (Array.from(n.children).some(c => (c.innerText || '').trim().toLowerCase() === t)) continue;  // lấy phần tử trong cùng
    if (n.dataset.veoApproved || !vis(n) || ignored(n)) continue;
    if (n.closest('[disabled], [aria-disabled=true]')) continue;
    // chỉ bấm nút thuộc câu hỏi xác nhận credit / tín dụng
    let a = n, near = false;
    for (let i = 0; i < 8 && a; i++, a = a.parentElement) {
      const tx = (a.innerText || '').toLowerCase();
      if (tx.length > 3000) break;
      if (/tín dụng|tin dung|credit/.test(tx)) { near = true; break; }
    }
    if (!near) continue;
    found.push({n, k});
  }
  if (!found.length) return false;
  const best = Math.min(...found.map(f => f.k));            // ưu tiên "Luôn phê duyệt"
  const pick = found.filter(f => f.k === best).pop().n;     // câu hỏi mới nhất (cuối trang)
  found.forEach(f => f.n.dataset.veoApproved = '1');        // câu hỏi cũ/hết hạn: không bấm lại
  const target = pick.closest('button, [role=button], [role=option], [role=menuitem], mat-chip, mat-chip-option') || pick;
  target.click();
  return true;
}
"""


_SCAN_JS = r"""
(errWords) => {
  window.__veoErrSeq = window.__veoErrSeq || 0;
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const tileText = el => {
    let n = el, best = '';
    for (let i = 0; i < 5 && n; i++, n = n.parentElement) {
      const t = (n.innerText || '').trim();
      if (t.length > 900) break;
      if (t.length >= 15) best = t;
    }
    return best;
  };
  const before = (el, max) => {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    w.currentNode = el;
    let out = '';
    while (out.length < max && w.previousNode()) {
      const p = w.currentNode.parentElement;
      if (p && (p.tagName === 'SCRIPT' || p.tagName === 'STYLE')) continue;
      out = w.currentNode.textContent + ' ' + out;
    }
    return out.slice(-max);
  };
  const videos = [], seen = new Set();
  document.querySelectorAll('video').forEach(v => {
    let src = v.currentSrc || v.src || '';
    if (!src) { const s = v.querySelector('source'); if (s) src = s.src || ''; }
    if (src && !seen.has(src)) { seen.add(src); videos.push({src, text: tileText(v), before: before(v, 4000)}); }
  });
  // Flow 12/2026: video hiện dưới dạng ẢNH <img src=".../asb/..."> (di chuột mới thành <video> cùng link)
  document.querySelectorAll('img').forEach(im => {
    const src = im.currentSrc || im.src || '';
    if (!/\/asb\//.test(src) || seen.has(src)) return;
    const r = im.getBoundingClientRect();
    if (r.width < 40 || r.height < 30) return;  // bỏ ảnh đại diện / icon nhỏ
    seen.add(src);
    videos.push({src, text: tileText(im), before: before(im, 4000), asb: true});
  });
  const errors = [];
  if (errWords.length) {
    for (const n of document.querySelectorAll('div, span, p')) {
      if (n.children.length > 3 || !vis(n)) continue;
      const t = (n.innerText || '').trim();
      if (!t || t.length > 400) continue;
      const low = t.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd');
      if (!errWords.some(w => low.includes(w))) continue;
      if (n.dataset.veoOld) continue;
      // chữ pháp lý của trang (reCAPTCHA, Chính sách quyền riêng tư, Điều khoản) không phải lỗi video
      if (/recaptcha|quyen rieng tu|privacy policy|terms of service|dieu khoan dich vu|duoc bao ve boi/.test(low)) continue;
      if (Array.from(n.children).some(c => (c.innerText || '').trim() === t)) continue;  // lấy phần tử trong cùng
      if (!n.dataset.veoErr) n.dataset.veoErr = String(++window.__veoErrSeq);
      errors.push({id: n.dataset.veoErr, text: t, ctx: tileText(n), before: before(n, 4000)});
      if (errors.length > 60) break;
    }
  }
  return {videos, errors, url: location.href};
}
"""

_FETCH_BLOB_JS = r"""
async (src) => {
  const r = await fetch(src);
  const b = new Uint8Array(await r.arrayBuffer());
  let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
  return btoa(s);
}
"""


class FlowSession:
    COLLECT_AFTER = 300  # giây chờ trước khi mở bộ sưu tập tìm video
    """Một kết nối duy nhất tới trình duyệt Flow, dùng chung cho cả ứng dụng."""

    def __init__(self):
        self.w = _Worker()
        self.pw = None
        self.browser = None
        self.page = None
        self.s: Settings | None = None
        self.sel = load_selectors()
        self.ops: list[dict] = []          # video đang chờ
        self.captured: list[dict] = []     # phản hồi mạng đã bắt
        self.first_seen: dict[str, float] = {}
        self.claimed: set[str] = set()
        self.used_errors: set[str] = set()
        self.bad_urls: set[str] = set()
        self.history: list[dict] = []      # mọi cảnh đã gửi (kể cả đã xong) để biết video/lỗi là của ai
        self.url_fail: dict[str, int] = {}
        self._ids = itertools.count(1)
        self._refresh_lock = threading.Lock()
        self.identified: dict = {}
        self.identify_tries: dict = {}         # link /asb/ → cảnh (đã mở ô video để đọc prompt)
        self.batch_prompts: list[str] = []   # mọi prompt của lượt đang chạy (để chọn đoạn nhận diện không trùng)
        self.last_abandon = 0.0
        self.data_owner: dict[str, int] = {}   # mã băm video đã nhận → id cảnh (chặn 2 cảnh cùng 1 video)
        self._last_collect = 0.0
        self._last_refresh = 0.0

    # ----- kết nối (chạy trên luồng worker) -----
    def _connect(self):
        if self.browser is not None:
            try:
                if self.browser.is_connected() and self.page and not self.page.is_closed():
                    return
            except Exception:
                pass
        from playwright.sync_api import sync_playwright
        if self.pw is None:
            self.pw = sync_playwright().start()
        launch_browser(self.s)
        port = int(self.s.flow_port or 9333)
        self.browser = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30000)
        ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
        try:
            ctx.add_init_script(_CAPTURE_JS)
        except Exception:
            pass
        url = self.s.flow_url or DEFAULT_FLOW_URL
        host = re.sub(r"^https?://", "", url).split("/")[0]
        pages = [p for p in ctx.pages if host in p.url or "flow" in p.url]
        proj = [p for p in pages if "/project" in p.url]
        self.page = (proj or pages or [None])[0]
        if self.page is None:
            self.page = ctx.new_page()
            self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        elif not any(h in self.page.url for h in self.sel["login_hosts"]):
            # tải lại 1 lần để bắt được cả danh sách video cũ (tránh nhận nhầm video cũ cùng prompt)
            try:
                self.page.reload(wait_until="domcontentloaded", timeout=60000)
            except Exception:
                pass
        self.page.wait_for_timeout(3000)
        try:  # máy chậm: đợi trang tải xong danh sách video cũ, để không nhận nhầm video cũ cùng prompt
            self.page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:  # noqa: BLE001 - Flow thật có thể giữ kết nối mở mãi: bỏ qua
            pass
        self.page.evaluate(_CAPTURE_JS)
        self._mark_old_errors()

    def _mark_old_errors(self):
        """Lỗi có sẵn trên trang từ trước (kể cả đang khuất) → không tính cho cảnh mới."""
        try:
            self.page.evaluate(_MARK_OLD_JS, self.sel["error_words"] + self.sel["policy_words"])
        except Exception:
            pass

    def _check_login(self):
        u = self.page.url
        if any(h in u for h in self.sel["login_hosts"]):
            raise NonRetryableError("Chưa đăng nhập Google trong trình duyệt Flow. Đăng nhập tài khoản Ultra/Pro "
                                    "của bạn trong cửa sổ Chrome vừa mở, mở 1 project Flow, rồi bấm BẮT ĐẦU lại.")

    def _ignored(self, el) -> bool:
        try:
            return bool(el.evaluate("(e, sels) => sels.some(s => { try { return !!e.closest(s); } catch (x) { return false; } })",
                                    self.sel.get("ignore_inside", [])))
        except Exception:
            return False

    def _first_visible(self, key: str, timeout: float = 0):
        end = time.time() + timeout
        while True:
            for css in self.sel[key]:
                try:
                    loc = self.page.locator(css)
                    for i in range(min(loc.count(), 12)):
                        el = loc.nth(i)
                        if el.is_visible() and not self._ignored(el):
                            return el
                except Exception:
                    continue
            if time.time() >= end:
                return None
            self.page.wait_for_timeout(500)

    def _ensure_project(self):
        self._check_login()
        in_project = "/project" in self.page.url
        box = self._first_visible("prompt_box", 8) if in_project else None  # ô ở trang chủ KHÔNG phải ô của project
        if box:
            self.project_url = self.page.url  # nhớ project đang dùng để tự quay lại
            return box
        # trang Flow đã bị chuyển đi (vd trang nâng cấp gói, trang chủ) → tự quay lại project đang làm
        if getattr(self, "project_url", "") and self.page.url != self.project_url:
            try:
                self.page.goto(self.project_url, wait_until="domcontentloaded", timeout=60000)
                self.page.wait_for_timeout(4000)
                self.page.evaluate(_CAPTURE_JS)
                self._mark_old_errors()
                self._check_login()
                box = self._first_visible("prompt_box", 20)
                if box:
                    return box
            except Exception:
                pass
        btn = self._first_visible("new_project_button", 3)
        if btn is None:
            tab = self._first_visible("projects_tab", 3)
            if tab is not None:
                try:
                    tab.click(timeout=5000)
                    self.page.wait_for_timeout(2000)
                except Exception:  # noqa: BLE001
                    pass
                btn = self._first_visible("new_project_button", 5)
        if btn:
            btn.click()
            self.page.wait_for_timeout(4000)
            self.page.evaluate(_CAPTURE_JS)
            self._mark_old_errors()
            self._check_login()
            box = self._first_visible("prompt_box", 20) if "/project" in self.page.url else None
            if box:
                self.project_url = self.page.url
                return box
        raise NonRetryableError(
            "Không thấy ô nhập prompt trên Flow. Hãy mở (hoặc tạo) 1 project trong cửa sổ Flow rồi bấm BẮT ĐẦU lại. "
            "Nếu đã mở project mà vẫn báo lỗi này thì Flow đã đổi giao diện: bấm '🔍 Ghi lại trang Flow' và gửi thư mục "
            "đó để sửa.")

    def _approve(self) -> bool:
        """Tự bấm nút xác nhận trừ credit của Flow. Chỉ bấm đúng chữ Phê duyệt / Luôn phê duyệt (không bao giờ Từ chối)."""
        if not getattr(self.s, "flow_auto_approve", True):
            return False
        texts = (self.sel.get("approve_always_texts", []) if getattr(self.s, "flow_always_approve", True) else []) \
            + self.sel.get("approve_texts", [])
        if not texts:
            return False
        try:
            return bool(self.page.evaluate(_APPROVE_JS, {"texts": texts, "ignore": self.sel.get("ignore_inside", [])}))
        except Exception:
            return False

    def _video_srcs(self) -> set[str]:
        try:
            return {v["src"] for v in self.page.evaluate(_SCAN_JS, [])["videos"]}
        except Exception:
            return set()

    def _upload_image(self, path: str):
        page = self.page
        inp = None
        for css in self.sel["file_input"]:
            loc = page.locator(css)
            ok = [loc.nth(i) for i in range(loc.count()) if not self._ignored(loc.nth(i))]
            if ok:
                inp = ok[-1]
                break
        if inp is None:  # thử mở khung thêm ảnh
            for key in ("add_image_button", "upload_button"):
                b = self._first_visible(key, 2)
                if b:
                    try:
                        with page.expect_file_chooser(timeout=4000) as fc:
                            b.click()
                        fc.value.set_files(path)
                        inp = True
                        break
                    except Exception:
                        page.wait_for_timeout(800)
                        up = self._first_visible("upload_button", 2)  # menu "+" → "Tải lên"
                        if up:
                            try:
                                with page.expect_file_chooser(timeout=4000) as fc:
                                    up.click()
                                fc.value.set_files(path)
                                inp = True
                                break
                            except Exception:
                                pass
                        for css in self.sel["file_input"]:
                            loc = page.locator(css)
                            ok = [loc.nth(i) for i in range(loc.count()) if not self._ignored(loc.nth(i))]
                            if ok:
                                inp = ok[-1]
                                break
                        if inp is not None:
                            break
        if inp is None:
            raise NonRetryableError(
                "Không tìm thấy chỗ tải ảnh lên Flow. Trên Flow hãy chuyển sang chế độ 'Frames to Video' (Ảnh thành video) "
                "rồi bấm BẮT ĐẦU lại. Vẫn lỗi thì bấm '🔍 Ghi lại trang Flow' và gửi để sửa.")
        if inp is not True:
            inp.set_input_files(path)
        page.wait_for_timeout(1500)
        b = self._first_visible("after_upload_buttons", 6)
        if b:
            b.click()
        page.wait_for_timeout(2500)

    def _fill_prompt(self, box, text: str):
        # Ô nhập có thể tạm bận (Flow đang trả lời cảnh trước khi chạy nhiều luồng) hoặc bị hộp thoại che:
        # chờ tối đa ~90 giây, bấm Esc để đóng hộp thoại, rồi mới báo lỗi (lỗi này tool tự thử lại).
        end = time.time() + 90
        tries = 0
        while True:
            tries += 1
            try:
                box.click(timeout=5000, force=tries > 3)
                break
            except Exception:
                if time.time() > end:
                    raise RuntimeError("Ô nhập prompt trên Flow đang bận hoặc bị che quá lâu. Tool sẽ thử lại; "
                                       "nếu vẫn lỗi hãy giảm số luồng xuống 2 hoặc đóng hộp thoại trong cửa sổ Flow.")
                if tries % 2 == 0:
                    self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(2000)
                box = self._first_visible("prompt_box", 5) or self._ensure_project()
        try:
            box.fill(text)
        except Exception:
            self.page.keyboard.press("Control+A")
            self.page.keyboard.insert_text(text)
        got = norm(box.input_value() if box.evaluate("e => 'value' in e") else box.inner_text())
        if snippet(text[-60:], 30) not in got:
            self.page.keyboard.press("Control+A")
            self.page.keyboard.press("Delete")
            self.page.keyboard.insert_text(text)

    def _press_send(self, box):
        btn = self._first_visible("submit_button", 3)
        if btn is not None:
            try:
                btn.click(timeout=5000)
                return
            except Exception:  # noqa: BLE001
                pass
        box.press("Enter")

    def _box_has(self, box, snip: str) -> bool:
        try:
            got = box.input_value() if box.evaluate("e => 'value' in e") else box.inner_text()
            return snip in norm(got)
        except Exception:  # noqa: BLE001 - ô đã bị thay (Flow vẽ lại) → coi như đã rời ô
            return False

    def _sent_count(self, snip: str, box) -> int:
        """Số lần prompt hiện trên trang NGOÀI ô nhập."""
        n = norm(self.page.inner_text("body")).count(snip)
        if box is not None and self._box_has(box, snip):
            n -= 1
        return n

    def _do_submit(self, req: VideoRequest, op: dict):
        self._connect()
        box = self._ensure_project()
        self.page.evaluate(_CAPTURE_JS)
        op["baseline"] = self._video_srcs()
        sel = self.sel
        pre = self.page.evaluate(_SCAN_JS, sel["error_words"] + sel["policy_words"] + sel["quota_words"])
        op["base_errors"] = {e["id"] for e in pre["errors"]}
        self._absorb_capture()
        op["net_baseline"] = set().union(*[c.setdefault("ids", all_ids(c["text"])) for c in self.captured
                                           if op["snip"] in c["norm"]]) if self.captured else set()
        if req.image:
            self._upload_image(req.image)
            box = self._first_visible("prompt_box", 10) or box
        prefix = getattr(self.s, "flow_prompt_prefix", None)
        if prefix is None or prefix == DEFAULT_SELECTORS["prompt_prefix"]:
            prefix = self.sel.get("prompt_prefix", "")  # sửa được trong flow_selectors.json
        sent_before = self._sent_count(op["snip"], None)
        self._fill_prompt(box, (prefix or "") + req.prompt)
        self.page.wait_for_timeout(400)
        self._press_send(box)
        # Kiểm tra đã gửi thật: prompt phải rời ô nhập (hiện thành tin nhắn mới). Flow đôi khi bỏ qua cú bấm
        # khi đang bận → bấm lại; chỉ bấm lại khi chắc chắn chưa gửi (tránh trừ credit 2 lần).
        for attempt in range(4):
            self.page.wait_for_timeout(1500 + attempt * 1500)
            if self._sent_count(op["snip"], box) > sent_before:
                break
            if not self._box_has(box, op["snip"]):
                break  # ô đã trống: Flow đã nhận lệnh (dù chưa hiện tin nhắn)
            if attempt == 3:
                raise RuntimeError("Đã bấm Gửi nhưng Flow chưa nhận prompt (prompt vẫn nằm trong ô nhập). Tool sẽ thử lại.")
            self._press_send(box)
        op["t"] = time.time()
        self.page.wait_for_timeout(2500)
        # Flow hỏi xác nhận credit → tự bấm Phê duyệt (đợi tối đa ~20 giây cho câu hỏi hiện ra)
        end = time.time() + 20
        while time.time() < end:
            if self._approve():
                op["approved"] = True
                self.page.wait_for_timeout(1500)
                break
            if self._video_srcs() - op["baseline"]:
                break
            self.page.wait_for_timeout(1000)
        # Flow có hiện thông báo lỗi ngay (hết credit, quá nhiều yêu cầu…)?
        scan = self.page.evaluate(_SCAN_JS, self.sel["quota_words"])
        new_err = [e for e in scan["errors"] if e["id"] not in op["base_errors"]]
        if new_err:
            msg = new_err[0]["text"][:200]
            # đã bấm Tạo rồi: KHÔNG tự gửi lại (Flow có thể đã nhận lệnh → trừ credit 2 lần)
            raise NonRetryableError(f"Flow báo: {msg}. Đã bấm Tạo nên tool không tự gửi lại (tránh trừ credit 2 lần). "
                                    "Xem cửa sổ Flow: chưa có video thì bấm Tạo lại video lỗi; hãy giảm số luồng.")
        self.ops.append(op)
        self.history = (self.history + [op])[-300:]
        return op

    def _absorb_capture(self):
        try:
            cap = self.page.evaluate("() => (window.__veoCap || []).splice(0)")
        except Exception:
            cap = []
        now = time.time()
        for c in cap:
            c["t"] = c.get("t", now * 1000) / 1000.0
            c["norm"] = norm(unescape_text(c["text"]))
            self.captured.append(c)
        self.captured = [c for c in self.captured if now - c["t"] < 3600][-300:]

    def _refresh(self):
        """Đọc trang + phản hồi mạng, gán video/lỗi cho các cảnh đang chờ."""
        self._connect()
        self.page.wait_for_timeout(300)
        if any(o["state"] == "running" for o in self.ops):
            self._approve()  # câu hỏi xác nhận hiện muộn
        self._absorb_capture()
        now = time.time()
        sel = self.sel
        scan = self.page.evaluate(_SCAN_JS, sel["error_words"] + sel["policy_words"])
        for v in scan["videos"]:
            self.first_seen.setdefault(v["src"], now)
        pending = [o for o in self.ops if o["state"] == "running"]
        # 1) khớp theo prompt trong phản hồi mạng (bản ghi JSON nhỏ nhất chứa prompt + link video)
        for o in pending:
            for c in self.captured:
                if c["t"] < o["t"] - 2 or o["snip"] not in c["norm"]:
                    continue
                for rec in find_records(c["text"], o["snip"]):
                    if rec["ids"] and rec["ids"] <= o["net_baseline"]:
                        continue  # bản ghi cũ (video tạo trước đó cùng prompt)
                    urls = [u for u in rec["urls"] if u not in self.claimed and u not in self.bad_urls]
                    if urls and self._accept(o, urls):
                        break
                    if rec["failed"] and rec["ids"]:
                        o["state"] = "error"
                        o["error"] = "Flow báo tạo video thất bại" + (
                            " (bị bộ lọc an toàn chặn, vi phạm chính sách)" if rec["policy"] else "")
                        break
                if o["state"] != "running":
                    break
        # 2) khớp theo chữ trên trang: prompt nằm trong ô của video, hoặc là prompt gần nhất đứng trước nó
        for v in scan["videos"]:
            if v["src"] in self.claimed or v["src"] in self.bad_urls:
                continue
            o = self._owner(v)
            if o is not None and o["state"] == "running" and v["src"] not in o["baseline"]:
                self._accept(o, [v["src"]])
        for e in scan["errors"]:
            if e["id"] in self.used_errors:
                continue
            o = self._owner(e)
            if o is not None and o["state"] == "running" and e["id"] not in o["base_errors"]:
                self.used_errors.add(e["id"])
                o["state"], o["error"] = "error", f"Flow báo: {e['text'].splitlines()[0][:200]}"
        # 3) không khớp được theo chữ: video mới (đã hiện > 8 giây, không thuộc cảnh nào) giao cho cảnh gửi sớm nhất
        pending = sorted([o for o in self.ops if o["state"] == "running"], key=lambda o: o["t"])
        # chỉ đoán khi đúng 1 cảnh đang chờ và không có cảnh nào vừa bị bỏ dở (tránh nhận video của cảnh khác)
        if len(pending) == 1 and time.time() - self.last_abandon > 1800:
            fresh = sorted([v for v in scan["videos"] if not v.get("asb")
                            and v["src"] not in self.claimed and v["src"] not in self.bad_urls
                            and v["src"] not in pending[0]["baseline"]
                            and (self._owner(v) or {}).get("state") != "running"
                            and self.first_seen.get(v["src"], now) >= pending[0]["t"] - 1
                            and now - self.first_seen.get(v["src"], now) > 8],
                           key=lambda v: self.first_seen[v["src"]])
            for v in fresh:
                waiting = [o for o in pending if o["state"] == "running"]
                if not waiting:
                    break
                self._accept(waiting[0], [v["src"]])
        # 3b) Flow mới: ô video dạng ảnh /asb/ không kèm chữ → mở ô đọc prompt gốc để biết của cảnh nào
        pending = [o for o in self.ops if o["state"] == "running"]
        if pending:
            t_first = min(o["t"] for o in pending)
            for v in scan["videos"]:
                if not v.get("asb") or v["src"] in self.claimed or v["src"] in self.bad_urls:
                    continue
                if all(v["src"] in o["baseline"] for o in pending):
                    continue  # video có từ trước khi gửi
                if self.first_seen.get(v["src"], now) < t_first - 1 or now - self.first_seen.get(v["src"], now) < 5:
                    continue
                if (self._owner(v) or {}).get("state") == "running":
                    continue  # bước 2 sẽ nhận
                o = self._identify_open(v["src"])
                if o is not None and o["state"] == "running":
                    self._accept(o, [v["src"]])
        # 3c) cảnh chờ quá lâu: Flow có thể đã gom video vào "Bộ sưu tập chưa có tên" → mở bộ sưu tập tìm
        late = [o for o in self.ops if o["state"] == "running" and now - o["t"] > self.COLLECT_AFTER]
        if late and now - self._last_collect > 120:
            self._last_collect = now
            try:
                self._look_in_collections()
            except Exception:  # noqa: BLE001
                self._back_to_project()
        # 4) chỉ còn 1 cảnh chờ và trang hiện thông báo lỗi MỚI không rõ của ai → của cảnh này
        still = [o for o in self.ops if o["state"] == "running"]
        if len(still) == 1 and time.time() - still[0]["t"] > 15:
            o = still[0]
            errs = [e for e in scan["errors"] if e["id"] not in o["base_errors"] and e["id"] not in self.used_errors
                    and self._owner(e) in (None, o)]
            if errs:
                self.used_errors.add(errs[0]["id"])
                o["state"], o["error"] = "error", f"Flow báo: {errs[0]['text'].splitlines()[0][:200]}"

    def _owner(self, item: dict):
        """Video/lỗi này thuộc cảnh nào? 1) ô của nó chứa đúng 1 prompt; 2) prompt gần nhất đứng trước nó."""
        if not self.history:
            return None
        tile = norm(item.get("text") or item.get("ctx") or "")
        hits = {o["snip"] for o in self.history if o["snip"] and o["snip"] in tile}
        if item.get("asb"):
            return None  # Flow mới: chỉ nhận khi bảng prompt của trình xem ghi đúng prompt (bước 3b)
        if len(hits) == 1:
            snip = hits.pop()
        else:
            b = norm(item.get("before") or "")
            best, snip = -1, None
            for o in self.history:
                k = o["snip"]
                pos = b.rfind(k) if k else -1
                if pos > best:
                    best, snip = pos, k
            if snip is None:
                return None
        same = [o for o in self.history if o["snip"] == snip]
        running = [o for o in same if o["state"] == "running"]
        return (running or same)[-1] if (running or same) else None

    def _fetch_video(self, src: str, o: dict | None = None) -> bytes:
        if src.startswith("blob:"):
            return base64.b64decode(self.page.evaluate(_FETCH_BLOB_JS, src))
        data = b""
        try:  # /asb/ của Flow chuyển hướng sang googlevideo.com (cần cookie đăng nhập → dùng context của trình duyệt)
            r = self.page.context.request.get(src, timeout=180000, headers={"Accept": "video/mp4,video/*;q=0.9,*/*;q=0.5"})
            if r.ok:
                data = r.body()
            elif "/asb/" not in src:
                raise RuntimeError(f"HTTP {r.status}")
        except Exception:
            if "/asb/" not in src:
                raise
        if "/asb/" in src and not is_mp4(data):
            data = self._ui_download(src, o)  # tải bằng nút "Tải xuống" của Flow như người dùng
        return data

    def _back_to_project(self):
        if getattr(self, "project_url", "") and self.page.url != self.project_url:
            try:
                self.page.goto(self.project_url, wait_until="domcontentloaded", timeout=60000)
                self.page.wait_for_timeout(3000)
                self.page.evaluate(_CAPTURE_JS)
            except Exception:  # noqa: BLE001
                pass

    def _look_in_collections(self):
        names = self.sel.get("collection_names") or []
        n = self.page.evaluate("""(names) => { let k = 0;
          document.querySelectorAll('[data-veo-coll]').forEach(e => e.removeAttribute('data-veo-coll'));
          const want = names.map(s => s.toLowerCase());
          for (const e of document.querySelectorAll('body *')) {
            const t = (e.innerText || '').trim().toLowerCase();
            if (!t || !want.includes(t)) continue;
            if (Array.from(e.children).some(c => (c.innerText || '').trim().toLowerCase() === t)) continue;
            const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
            e.setAttribute('data-veo-coll', String(k++)); if (k >= 4) break; }
          return k; }""", names)
        for i in range(n):
            loc = self.page.locator(f'[data-veo-coll="{i}"]')
            if not loc.count():
                continue
            loc.first.click(timeout=8000)
            self.page.wait_for_timeout(3500)
            scan = self.page.evaluate(_SCAN_JS, [])
            for v in scan["videos"]:
                if not v.get("asb") or v["src"] in self.claimed or v["src"] in self.bad_urls:
                    continue
                if not any(o["state"] == "running" for o in self.ops):
                    break
                self.identify_tries.pop(v["src"], None)
                o = self._identify_open(v["src"])
                if o is not None and o["state"] == "running":
                    self._accept(o, [v["src"]])
            self._close_viewer()
            self._back_to_project()
            if not any(o["state"] == "running" for o in self.ops):
                return

    def _viewer_open(self) -> bool:
        return self._first_visible("download_button", 0) is not None

    def _ensure_closed(self):
        """Trình xem video đang mở (của video khác) → đóng; không đóng được thì quay về trang project."""
        if not self._viewer_open():
            return
        self._close_viewer()
        if self._viewer_open() and getattr(self, "project_url", ""):
            try:
                self.page.goto(self.project_url, wait_until="domcontentloaded", timeout=60000)
                self.page.wait_for_timeout(3000)
                self.page.evaluate(_CAPTURE_JS)
            except Exception:  # noqa: BLE001
                pass

    def _viewer_text(self) -> str:
        """Chữ CHỈ trong trình xem video đang mở (bảng prompt bên phải), KHÔNG gồm khung trò chuyện:
        đi từ nút Tải xuống lên các khối cha, dừng trước khối chứa ô nhập prompt (khối đó có cả lịch sử chat)."""
        btn = self._first_visible("download_button", 0)
        if btn is None:
            return ""
        try:
            return norm(btn.evaluate("""(el) => {
              const boxes = Array.from(document.querySelectorAll('[contenteditable=true], textarea'));
              let a = el;
              while (a.parentElement && a.parentElement !== document.body && a.parentElement !== document.documentElement) {
                const p = a.parentElement;
                if (boxes.some(b => p.contains(b))) break;
                a = p;
              }
              return a.innerText || ''; }"""))
        except Exception:  # noqa: BLE001
            return ""

    def _viewer_owner(self, secs: float = 8):
        """Chờ bảng prompt của trình xem hiện; trả cảnh (đang chờ) có đoạn nhận diện nằm trong đó, đúng 1 cảnh."""
        end = time.time() + secs
        while True:
            txt = self._viewer_text()
            hits = [o for o in self.history if o["snip"] and o["snip"] in txt] if txt else []
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1 or time.time() > end:
                return None
            self.page.wait_for_timeout(700)

    def _wait_snip(self, o: dict, before: str = "", secs: float = 8) -> bool:
        """Sau khi mở ô: trình xem phải hiện đúng prompt của cảnh o."""
        return self._viewer_owner(secs) is o

    def _open_tile(self, src: str) -> bool:
        self._ensure_closed()
        # thuộc tính src có thể là link tương đối → so bằng link đầy đủ trong JS rồi gắn dấu để bấm
        n = self.page.evaluate("""(src) => { let k = 0;
          document.querySelectorAll('[data-veo-open]').forEach(e => e.removeAttribute('data-veo-open'));
          document.querySelectorAll('img, video').forEach(e => {
            if ((e.currentSrc || e.src) === src) e.setAttribute('data-veo-open', String(k++)); });
          return k; }""", src)
        loc = self.page.locator("[data-veo-open]")
        for i in range(min(n, 4)):
            el = loc.nth(i)
            try:
                if el.is_visible():
                    el.scroll_into_view_if_needed(timeout=5000)
                    el.click(timeout=8000)
                    self.page.wait_for_timeout(3000)
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    def _close_viewer(self):
        for _ in range(2):
            try:
                self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(800)
            except Exception:  # noqa: BLE001
                pass
        if self._first_visible("download_button", 0) is not None:
            b = self._first_visible("close_viewer", 0)
            if b is not None:
                try:
                    b.click(timeout=5000)
                    self.page.wait_for_timeout(1000)
                except Exception:  # noqa: BLE001
                    pass

    def _ui_download(self, src: str, o: dict | None = None) -> bytes:
        if not self._open_tile(src):
            raise RuntimeError("không mở được ô video trên Flow để tải")
        try:
            if o is not None and o.get("snip") and not self._wait_snip(o):
                raise RuntimeError("ô video mở ra không hiện prompt của cảnh này (Flow mở nhầm ô?)")
            btn = self._first_visible("download_button", 8)
            if btn is None:
                raise RuntimeError("không thấy nút Tải xuống trong Flow")
            btn.click(timeout=8000)
            self.page.wait_for_timeout(1200)
            q = self._first_visible("download_quality", 5)
            with self.page.expect_download(timeout=180000) as dl:
                (q or btn).click(timeout=8000)
            path = dl.value.path()
            return Path(path).read_bytes()
        finally:
            self._close_viewer()

    def _identify_open(self, src: str):
        """Video chưa biết của cảnh nào: mở ô video, đọc prompt gốc Flow hiện bên phải rồi đóng lại."""
        if src in self.identified:
            return self.identified[src]
        tries = self.identify_tries.get(src, (0, 0.0))
        if time.time() - tries[1] < 45:
            return None  # vừa thử, chờ chút (Flow có thể chưa tải xong)
        self.identify_tries[src] = (tries[0] + 1, time.time())
        owner = None
        if self._open_tile(src):
            try:
                # chỉ đọc bảng prompt của trình xem (không đọc cả trang: khung chat chứa mọi prompt)
                owner = self._viewer_owner()
            finally:
                self._close_viewer()
        if owner is not None or tries[0] + 1 >= 3:
            self.identified[src] = owner  # thử 3 lần không ra thì thôi (video của người khác / tạo tay)
        return owner

    def _accept(self, o: dict, urls: list[str]) -> bool:
        """Tải thử từng link: link nào đúng là video thì nhận cho cảnh này. Ảnh/thumbnail thì ghi nhớ để bỏ qua."""
        for u in urls[:8]:
            if u in self.claimed or u in self.bad_urls:
                continue
            try:
                data = self._fetch_video(u, o)
            except Exception as e:  # noqa: BLE001 - link chưa sẵn sàng: thử lại lần sau, tối đa 3 lần
                self.url_fail[u] = self.url_fail.get(u, 0) + 1
                if self.url_fail[u] >= 3:
                    self.bad_urls.add(u)
                o["last_error"] = str(e)[:200]
                continue
            if is_mp4(data):
                h = hashlib.sha256(data).hexdigest()
                if self.data_owner.get(h, o["id"]) != o["id"]:
                    # đúng y file đã giao cho cảnh khác → Flow mở nhầm ô; không nhận, lần sau thử lại
                    self.url_fail[u] = self.url_fail.get(u, 0) + 1
                    if self.url_fail[u] >= 3:
                        self.bad_urls.add(u)
                    o["last_error"] = "file tải về trùng video của cảnh khác"
                    continue
                self.data_owner[h] = o["id"]
                o["data"], o["candidates"], o["state"] = data, [u], "done"
                self.claimed.add(u)
                return True
            self.bad_urls.add(u)
        return False

    def _download(self, op: dict) -> bytes:
        if op.get("data"):
            return op.pop("data")
        self._connect()
        last = "không có link video"
        for src in op.get("candidates", []):
            try:
                if src.startswith("blob:"):
                    data = base64.b64decode(self.page.evaluate(_FETCH_BLOB_JS, src))
                else:
                    r = self.page.context.request.get(src, timeout=180000)
                    if not r.ok:
                        last = f"HTTP {r.status}"
                        continue
                    data = r.body()
                if is_mp4(data):
                    return data
                last = f"file tải về không phải video ({len(data)} byte)"
            except Exception as e:  # noqa: BLE001
                last = str(e)[:200]
        raise RuntimeError(f"Không tải được video từ Flow: {last}")

    def _snapshot(self, folder: str) -> str:
        """Ghi lại trang Flow để gửi cho người sửa tool khi giao diện đổi."""
        self._connect()
        d = Path(folder) / f"_flow_debug_{time.strftime('%Y%m%d_%H%M%S')}"
        d.mkdir(parents=True, exist_ok=True)
        page = self.page
        page.screenshot(path=str(d / "man_hinh.png"), full_page=False)
        info = page.evaluate(r"""() => {
          const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
          const pick = (sel) => Array.from(document.querySelectorAll(sel)).filter(vis).slice(0, 120).map(e => ({
            tag: e.tagName.toLowerCase(), text: (e.innerText || '').trim().slice(0, 80),
            aria: e.getAttribute('aria-label'), type: e.getAttribute('type'), role: e.getAttribute('role'),
            placeholder: e.getAttribute('placeholder'), cls: (e.className && e.className.baseVal === undefined ? e.className : '').slice(0, 80)}));
          return {url: location.href, title: document.title,
                  buttons: pick('button, [role=button], a[href]'),
                  inputs: pick('textarea, input, [contenteditable=true], [role=textbox]'),
                  files: Array.from(document.querySelectorAll('input[type=file]')).length,
                  videos: Array.from(document.querySelectorAll('video')).map(v => (v.currentSrc || v.src || '').slice(0, 200)),
                  images: document.querySelectorAll('img').length,
                  page_text_end: (document.body.innerText || '').slice(-3000)};
        }""")
        nets = [{"url": c.get("url", "")[:200], "video_links": extract_video_urls(c["text"])[:5],
                 "dau": c["text"][:300]}
                for c in self.captured[-40:]]
        info["network"] = nets
        info["ops"] = [{k: (list(v) if isinstance(v, set) else v) for k, v in o.items() if k not in ("baseline", "data")}
                       for o in self.history[-10:]]
        info["link_khong_phai_video"] = list(self.bad_urls)[:20]
        (d / "thong_tin.json").write_text(json.dumps(info, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return str(d)

    # ----- API cho các luồng khác -----
    def submit(self, req: VideoRequest) -> dict:
        others = list(self.batch_prompts) + [o["prompt"] for o in self.history[-300:]]
        op = {"id": next(self._ids), "prompt": req.prompt, "snip": unique_snippet(req.prompt, others), "state": "running",
              "t": time.time(), "baseline": set(), "candidates": [],
              "base_errors": set(), "net_baseline": set()}
        # đã bắt đầu gửi thì CHỜ TỚI XONG, không báo lỗi giữa chừng (tránh gửi lại → trừ credit 2 lần)
        return self.w.call(self._do_submit, req, op, timeout=600, wait_if_started=True)

    def refresh(self):
        # nhiều cảnh cùng chờ: 1 lần đọc trang dùng chung cho tất cả trong 2 giây (đỡ tải, nhanh hơn)
        with self._refresh_lock:
            if time.time() - self._last_refresh < 2:
                return None
            r = self.w.call(self._refresh, timeout=180)
            self._last_refresh = time.time()
            return r

    def download(self, op) -> bytes:
        return self.w.call(self._download, op, timeout=1200, wait_if_started=True, what="tải video")

    def snapshot(self, folder: str) -> str:
        return self.w.call(self._snapshot, folder, timeout=120)

    def forget(self, op):
        if op.get("state") == "running":
            self.last_abandon = time.time()  # cảnh bị bỏ dở: video của nó có thể hiện ra sau
        op.pop("data", None)  # giải phóng RAM
        try:
            self.ops.remove(op)
        except ValueError:
            pass

    def prepare_batch(self, prompts: list[str]):
        self.batch_prompts = list(prompts)


_session: FlowSession | None = None
_session_lock = threading.Lock()


def get_session(s: Settings) -> FlowSession:
    global _session
    with _session_lock:
        if _session is None:
            _session = FlowSession()
        _session.s = s
        _session.sel = load_selectors()
        return _session


class FlowClient:
    """Cùng giao diện với VeoClient (submit/done/poll/result) để dùng lại toàn bộ hàng đợi, thử lại, đặt tên file."""

    def __init__(self, s: Settings):
        try:
            import playwright  # noqa: F401
        except ImportError:
            raise NonRetryableError("Thiếu thư viện playwright. Tắt tool rồi bấm đúp run_dev.bat để cài tự động.")
        self.s = s
        self.sess = get_session(s)

    def submit(self, req: VideoRequest):
        if req.last_frame or req.references:
            raise NonRetryableError("Chế độ Flow hiện mới hỗ trợ Text to Video và Image to Video. "
                                    "Start-End và Nhân vật hãy dùng nguồn Google Cloud API.")
        return self.sess.submit(req)

    def prepare_batch(self, prompts: list[str]):
        self.sess.prepare_batch(prompts)

    def cancel_pending(self):
        self.sess.w.cancel_pending()

    @staticmethod
    def done(op) -> bool:
        return op["state"] != "running"

    def poll(self, op):
        self.sess.refresh()
        return op

    def abandon(self, op):
        self.sess.forget(op)

    def result(self, op) -> bytes:
        try:
            if op["state"] == "error":
                msg = op.get("error") or "Flow báo lỗi"
                if is_policy_error(norm(msg)) or "chinh sach" in norm(msg) or "vi pham" in norm(msg):
                    raise BlockedError(msg)
                raise RuntimeError(msg)
            # Video ĐÃ tạo xong trên Flow: lỗi tải về thì chỉ tải lại, KHÔNG BAO GIỜ gửi lại prompt (mất credit)
            last = ""
            for i in range(3):
                try:
                    return self.sess.download(op)
                except NonRetryableError:
                    raise
                except Exception as e:  # noqa: BLE001
                    last = str(e)[:200]
                    time.sleep(5 * (i + 1))
            raise NonRetryableError(f"Video đã tạo xong trên Flow nhưng tải về lỗi ({last}). "
                                    "Mở cửa sổ Flow để tải tay (không tự tạo lại để khỏi trừ credit 2 lần).")
        finally:
            self.sess.forget(op)


def open_flow_browser(s: Settings) -> str:
    """Nút '🌐 MỞ FLOW': chỉ mở Chrome thường (chưa điều khiển) để bạn đăng nhập thoải mái."""
    return launch_browser(s, s.flow_url or DEFAULT_FLOW_URL)


def snapshot_flow(s: Settings, folder: str) -> str:
    return get_session(s).snapshot(folder)
