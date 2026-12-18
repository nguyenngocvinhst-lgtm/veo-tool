"""Trang Flow GIẢ để kiểm thử chế độ Flow (không cần tài khoản Google).

Chế độ qua ?mode=: both (mặc định) | net (chỉ trả link qua mạng) | dom (chỉ hiện video trên trang)
| notext (ô video không ghi prompt, không có mạng)
"""
import hashlib
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = r"""<!doctype html><html><body>
<div id=grid></div>
<input type=file id=f style="display:none">
<div id=frame></div>
<textarea id=p placeholder="Describe your video"></textarea>
<button aria-label="Create" id=go><i>arrow_forward</i></button>
<script>
const mode = new URLSearchParams(location.search).get('mode') || 'both';
let n = 0;
fetch('/api/list').then(r => r.json());   // danh sách cũ của project
document.getElementById('f').addEventListener('change', e => {
  document.getElementById('frame').innerText = 'frame:' + e.target.files[0].name;
});
document.getElementById('go').onclick = () => {
  const raw = document.getElementById('p').value;
  const prompt = raw.includes('exactly: ') ? raw.split('exactly: ').pop() : raw;
  const frame = document.getElementById('frame').innerText;
  document.getElementById('p').value = '';
  document.getElementById('frame').innerText = '';
  const id = 'media_' + Math.random().toString(36).slice(2) + '_xxxxxxxxxxxxxxxx';
  const tile = document.createElement('div');
  tile.innerHTML = '<span>Generating 10%</span>' + (mode === 'notext' ? '' : '<p class=pt></p>');
  if (mode !== 'notext') tile.querySelector('.pt').innerText = prompt;
  document.getElementById('grid').prepend(tile);
  const delay = prompt.includes('SLOW') ? 6000 : 2500 + (n++ % 2) * 500;
  setTimeout(async () => {
    fetch('/api/generate', {method: 'POST', body: JSON.stringify({prompt, id, frame})});
    if (prompt.includes('BLOCK')) {
      tile.querySelector('span').innerText = 'Failed: this might violate our policies';
      return;
    }
    const r = await fetch('/api/status?id=' + id + '&prompt=' + encodeURIComponent(prompt) + '&mode=' + mode);
    await r.text();
    fetch('/api/list');  // Flow thật hay tải lại danh sách: có cả video CŨ cùng prompt
    tile.querySelector('span').innerText = '';
    if (mode !== 'net') {
      const v = document.createElement('video');
      v.src = '/vid/' + encodeURIComponent(prompt) + '.mp4?id=' + id;
      tile.appendChild(v);
    }
  }, delay);
};
</script></body></html>"""

# Giao diện Flow mới (12/2026): khung trò chuyện "Bạn muốn tạo gì?" + tiện ích AITOPIA chèn ô/nút giả
AGENT_PAGE = r"""<!doctype html><html><body>
<div class="ait-root"><textarea placeholder="Hãy hỏi tôi bất cứ điều gì..." class="ait-selection-container"></textarea>
<button type="submit" class="ait-send" aria-label="Create">x</button></div>
<div id=grid><p>Bắt đầu tạo hoặc thả nội dung nghe nhìn</p></div>
<div class=legal><span>Trang web này được bảo vệ bởi reCAPTCHA và áp dụng Chính sách quyền riêng tư cũng như Điều khoản dịch vụ của Google.</span></div>
<div id=chat></div>
<div id=menu></div>
<div class="ProseMirror" role="textbox" contenteditable="true" aria-label="Bạn muốn tạo gì?" style="min-height:20px;border:1px solid"></div>
<button type=button aria-label="Thêm thành phần vào ô nhập câu lệnh"><i>add</i></button>
<button type=submit aria-label="Bắt đầu tạo" class="mdc-icon-button generate-icon-button"><i>arrow_forward</i></button>
<script>
let attached = '';
document.querySelector('[aria-label="Thêm thành phần vào ô nhập câu lệnh"]').onclick = () => {
  const m = document.getElementById('menu');
  m.innerHTML = '<div role="menuitem" id=up><i>upload</i> Tải lên</div>';
  document.getElementById('up').onclick = () => {
    const f = document.createElement('input'); f.type = 'file';
    f.onchange = () => { attached = f.files[0].name; m.innerHTML = '<span>attached ' + attached + '</span>'; };
    f.click();
  };
};
document.querySelector('.ait-send').onclick = () => { fetch('/api/wrong', {method: 'POST', body: '{}'}); };
document.querySelector('.generate-icon-button').onclick = () => {
  const box = document.querySelector('.ProseMirror');
  const text = box.innerText.trim();
  if (!text) return;
  box.innerText = '';
  const frame = attached; attached = '';
  const prompt = text.includes('exactly: ') ? text.split('exactly: ').pop() : text;
  const user = document.createElement('div'); user.className = 'msg user'; user.innerText = text;
  const bot = document.createElement('div'); bot.className = 'msg bot'; bot.innerText = 'Đang tạo video của bạn...';
  document.getElementById('chat').append(user, bot);
  const id = 'media_' + Math.random().toString(36).slice(2) + '_yyyyyyyyyyyyyyyy';
  const run = () => setTimeout(async () => {
    fetch('/api/generate', {method: 'POST', body: JSON.stringify({prompt, id, frame, sent: text})});
    if (prompt.includes('BLOCK')) { bot.innerText = 'Rất tiếc, yêu cầu này có thể vi phạm chính sách của chúng tôi.'; return; }
    const r = await fetch('/_/AiSandboxAngularFrontend/data/batchexecute?rpcids=tRARke&id=' + id + '&prompt=' + encodeURIComponent(prompt));
    await r.text();
    bot.innerText = 'Đây là video của bạn';
    const v = document.createElement('video'); v.src = '/gu/' + encodeURIComponent(prompt) + '=m22?id=' + id;
    bot.appendChild(v);
  }, 2500);
  const mode = new URLSearchParams(location.search).get('mode') || '';
  if (mode !== 'agentapprove' || window.alwaysOk) { run(); return; }
  // Flow 12/2026: hỏi xác nhận credit; không ai bấm thì hủy sau 6 giây
  bot.innerHTML = '<p>Bạn có muốn tôi bắt đầu tạo 1 video này với chi phí là 12 tín dụng không?</p>' +
    '<div class=opts><button class=o1><i>check</i><span>Phê duyệt</span></button>' +
    '<button class=o2><i>check</i><span>Luôn phê duyệt trong dự án</span></button>' +
    '<button class=o3><i>close</i><span>Từ chối</span></button></div>';
  let answered = false;
  const timer = setTimeout(() => { if (answered) return; answered = true;
    const m = document.createElement('p');
    m.innerText = 'The generation was cancelled because the confirmation timed out, and no credits were spent.';
    bot.appendChild(m); }, 6000);
  bot.querySelector('.o1').onclick = () => { if (answered) return; answered = true; clearTimeout(timer); window.APPROVALS.push('once'); run(); };
  bot.querySelector('.o2').onclick = () => { if (answered) return; answered = true; clearTimeout(timer); window.alwaysOk = true; window.APPROVALS.push('always'); fetch('/api/always', {method: 'POST', body: '{}'}); run(); };
  bot.querySelector('.o3').onclick = () => { answered = true; fetch('/api/rejected', {method: 'POST', body: '{}'}); };
};
window.APPROVALS = [];
</script></body></html>"""

# Flow mới (flow.google.com, 12/2026): video hiện thành ẢNH <img src="/asb/ID"> không kèm chữ, ở cả khung chat và lưới;
# bấm vào ảnh mở trình xem (prompt gốc bên phải + nút "Tải nội dung nghe nhìn xuống" → menu chất lượng → tải về).
# Lưới đặt SAU khung chat: chữ đứng trước ảnh trong lưới là prompt mới nhất (không phải prompt của ảnh).
NEW_PAGE = r"""<!doctype html><html><body>
<div id=chat></div>
<div class="ProseMirror" role="textbox" contenteditable="true" aria-label="Bạn muốn tạo gì?" style="min-height:20px;border:1px solid"></div>
<button type=submit aria-label="Bắt đầu tạo" class="mdc-icon-button generate-icon-button"><i>arrow_forward</i></button>
<div id=grid></div>
<div id=viewer style="position:fixed;top:0;left:0;right:0;background:#fff"></div>
<script>
const mode = new URLSearchParams(location.search).get('mode') || '';
let n = 0;
function img(id) { const i = document.createElement('img'); i.src = '/asb/' + id + '?mode=' + mode; i.width = 240; i.height = 135;
  i.onclick = () => openViewer(id); return i; }
window.SENT = {};
function openViewer(id) {
  const v = document.getElementById('viewer');
  if (v.innerHTML) return;  // trình xem đang mở che mất lưới: bấm ô khác không có tác dụng
  v.innerHTML = '<div class=bar><button aria-label="Quay lại"><i>arrow_back</i></button>' +
    '<button aria-label="Tải nội dung nghe nhìn xuống"><i>download</i></button></div><div class=side></div><div class=menu></div>';
  setTimeout(() => { const s = v.querySelector('.side'); if (s) s.innerText = window.SENT[id]; }, 800);
  v.querySelector('[aria-label="Quay lại"]').onclick = () => { v.innerHTML = ''; };
  v.querySelector('[aria-label="Tải nội dung nghe nhìn xuống"]').onclick = () => {
    v.querySelector('.menu').innerHTML = '<div role=menuitem>270p – GIF động</div><div role=menuitem class=q>720p – Kích thước gốc</div>';
    v.querySelector('.q').onclick = () => { const a = document.createElement('a'); a.href = '/dl/' + id; a.download = 'flow.mp4';
      document.body.appendChild(a); a.click(); a.remove(); };
  };
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && mode !== 'asbsticky') document.getElementById('viewer').innerHTML = ''; });
let skip = 0;
document.querySelector('.generate-icon-button').onclick = () => {
  const box = document.querySelector('.ProseMirror');
  const text = box.innerText.trim();
  if (!text) return;
  if (mode === 'asbflaky' && (skip++ % 2) === 0) return;  // Flow đang bận: bỏ qua cú bấm, prompt nằm lại trong ô
  box.innerText = '';
  const prompt = text.includes('exactly: ') ? text.split('exactly: ').pop() : text;
  const user = document.createElement('div'); user.className = 'msg user'; user.innerText = text;
  const bot = document.createElement('div'); bot.className = 'msg bot'; bot.innerText = 'Đang tạo video của bạn...';
  document.getElementById('chat').append(user, bot);
  const id = 'AEOJ' + Math.random().toString(36).slice(2) + 'zzzzzzzz';
  window.SENT[id] = text;
  const tile = document.createElement('div'); tile.className = 'tile'; tile.innerHTML = '<span>Đang tạo 10%</span>';
  document.getElementById('grid').prepend(tile);
  const delay = prompt.includes('SLOW') ? 7000 : 2500 + (n++ % 3) * 1200;
  setTimeout(async () => {
    await fetch('/api/generate', {method: 'POST', body: JSON.stringify({prompt, id, sent: text})});
    if (prompt.includes('BLOCK')) { bot.innerText = 'Rất tiếc, yêu cầu này có thể vi phạm chính sách của chúng tôi.'; tile.remove(); return; }
    bot.innerText = 'Đây là video của bạn';
    if (mode === 'asbcoll' && prompt.includes('boat')) {  // Flow gom vào bộ sưu tập, không hiện ngoài lưới/chat
      tile.remove();
      let c = document.getElementById('coll');
      if (!c) { c = document.createElement('div'); c.id = 'coll'; c.innerHTML = '<div class=ctile><span>Bộ sưu tập chưa có tên</span></div><div class=inner style="display:none"></div>';
        document.getElementById('grid').append(c);
        c.querySelector('.ctile').onclick = () => { c.querySelector('.inner').style.display = 'block'; }; }
      c.querySelector('.inner').appendChild(img(id));
      return;
    }
    bot.appendChild(img(id));
    tile.innerHTML = ''; tile.appendChild(img(id));
  }, delay);
};
</script></body></html>"""

ASB: dict[str, str] = {}
VIDEOS: dict[str, bytes] = {}
UPLOADS: list[dict] = []
WRONG_CLICKS: list[str] = []
ALWAYS: list[int] = []
OLD = {"prompt": "a red fox runs in snow", "id": "media_old_0000000000000000"}


def video_for(prompt: str) -> bytes:
    if prompt not in VIDEOS:
        from imageio_ffmpeg import get_ffmpeg_exe
        color = "0x" + hashlib.md5(prompt.encode()).hexdigest()[:6]
        out = subprocess.run([get_ffmpeg_exe(), "-f", "lavfi", "-i", f"color=c={color}:s=320x180:d=1:r=24",
                              "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "frag_keyframe+empty_moov",
                              "-f", "mp4", "-"], capture_output=True, check=True).stdout
        VIDEOS[prompt] = out
    return VIDEOS[prompt]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, ct: str):
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        from urllib.parse import parse_qs, unquote, urlparse
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        base = f"http://{self.headers['Host']}"
        if u.path.startswith("/nf/"):
            return self._send(NEW_PAGE.encode(), "text/html; charset=utf-8")
        if u.path.startswith("/asb/"):
            prompt = ASB.get(u.path[5:], "")
            if q.get("mode") == "asbimg" or "video" not in (self.headers.get("Accept") or ""):
                from PIL import Image
                import io
                b = io.BytesIO(); Image.new("RGB", (240, 135), (20, 120, 90)).save(b, "JPEG")
                return self._send(b.getvalue(), "image/jpeg")
            self.send_response(302)
            self.send_header("Location", base + "/vid/" + prompt.replace(" ", "%20") + ".mp4")
            self.end_headers()
            return
        if u.path.startswith("/dl/"):
            body = video_for(ASB.get(u.path[4:], ""))
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition", 'attachment; filename="flow.mp4"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path.startswith("/agent/"):
            return self._send(AGENT_PAGE.encode(), "text/html; charset=utf-8")
        if u.path.startswith("/_/AiSandboxAngularFrontend/data/batchexecute"):
            inner = [[q["id"], q["prompt"], None, [base + "/avatar/photo=s64", base + "/thumb/" + q["id"] + "=w400",
                                                   base + "/gu/" + q["prompt"].replace(" ", "%20") + "=m22?id=" + q["id"]],
                      "project_abcdefghijklmnop"]]
            payload = json.dumps([["wrb.fr", "tRARke", json.dumps(inner), None, None, None, "generic"]])
            body = ")]}'\n\n" + str(len(payload)) + "\n" + payload + "\n"
            return self._send(body.encode(), "application/json+protobuf; charset=utf-8")
        if u.path.startswith("/avatar/") or u.path.startswith("/thumb/"):
            from PIL import Image
            import io
            b = io.BytesIO(); Image.new("RGB", (64, 64), (200, 50, 50)).save(b, "JPEG")
            return self._send(b.getvalue(), "image/jpeg")
        if u.path.startswith("/gu/"):
            return self._send(video_for(unquote(u.path[4:]).rsplit("=", 1)[0]), "video/mp4")
        if u.path.startswith("/fx/"):
            return self._send(PAGE.encode(), "text/html; charset=utf-8")
        if u.path == "/api/list":
            rec = {"media": [{"name": OLD["id"], "prompt": OLD["prompt"], "projectId": "project_abcdefghijklmnop",
                              "video": {"fifeUrl": base + "/vid/" + OLD["prompt"].replace(" ", "%20") + ".mp4?old=1"}}]}
            return self._send((")]}'\n" + json.dumps(rec)).encode(), "application/json")
        if u.path == "/api/status":
            if q.get("mode") in ("dom", "notext"):
                return self._send(b'{"ok": true}', "application/json")
            rec = {"operations": [{"operation": {"name": q["id"]}, "status": "MEDIA_GENERATION_STATUS_SUCCESSFUL",
                                   "projectId": "project_abcdefghijklmnop",
                                   "metadata": {"prompt": q["prompt"],
                                                "video": {"fifeUrl": f"{base}/vid/{q['prompt'].replace(' ', '%20')}.mp4?id={q['id']}",
                                                          "thumbnail": f"{base}/thumb.jpg"}}}]}
            return self._send(json.dumps(rec).encode(), "application/json")
        if u.path.startswith("/vid/"):
            prompt = unquote(u.path[5:-4])
            return self._send(video_for(prompt), "video/mp4")
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if self.path.startswith("/api/wrong") or self.path.startswith("/api/rejected"):
            WRONG_CLICKS.append(self.path)
        if self.path.startswith("/api/always"):
            ALWAYS.append(1)
        rec = json.loads(self.rfile.read(n) or b"{}")
        if rec.get("id", "").startswith("AEOJ"):
            ASB[rec["id"]] = rec["prompt"]
        UPLOADS.append(rec)
        self._send(b"{}", "application/json")


def start(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
