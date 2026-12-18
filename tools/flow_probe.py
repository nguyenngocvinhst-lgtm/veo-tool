"""Dò giao diện Google Flow để sửa chế độ Flow (KHÔNG tạo video, không tốn credit).

Cách chạy (cửa sổ Flow của tool đang mở, đã vào project có sẵn video):
    .venv\\Scripts\\python.exe tools\\flow_probe.py --port 9333 --out D:\\flow_probe
Ghi ra thư mục --out: buoc_*.png (ảnh chụp từng bước) và probe.json (cấu trúc ô video, link, phản hồi mạng).
Script chỉ di chuột, bấm mở 1 video và bấm Tải xuống (tải video về thư mục --out), không bấm Tạo.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

DUMP_TILES = r"""
() => {
  const out = [];
  const imgs = Array.from(document.querySelectorAll('img')).filter(i => /\/asb\/|googleusercontent|media/.test(i.src || ''));
  for (const img of imgs.slice(0, 6)) {
    let a = img, chain = [];
    for (let i = 0; i < 8 && a; i++, a = a.parentElement) {
      chain.push({tag: a.tagName.toLowerCase(), cls: String(a.className || '').slice(0, 120),
                  role: a.getAttribute && a.getAttribute('role'), aria: a.getAttribute && a.getAttribute('aria-label'),
                  href: a.getAttribute && a.getAttribute('href'),
                  data: a.dataset ? JSON.stringify(a.dataset).slice(0, 300) : ''});
    }
    const tile = img.closest('[role=button], a, mat-card, [class*=tile], [class*=card], [class*=item]') || img.parentElement;
    const r = img.getBoundingClientRect();
    out.push({src: img.src, alt: img.alt, w: r.width, h: r.height, x: r.x, y: r.y, chain,
              tileText: (tile.innerText || '').slice(0, 500), tileHTML: tile.outerHTML.slice(0, 6000)});
  }
  return {url: location.href, nVideo: document.querySelectorAll('video').length,
          videos: Array.from(document.querySelectorAll('video')).map(v => ({src: v.currentSrc || v.src,
             sources: Array.from(v.querySelectorAll('source')).map(s => s.src), poster: v.poster})),
          nImg: document.querySelectorAll('img').length, tiles: out,
          links: Array.from(document.querySelectorAll('a[href]')).map(a => a.href).filter(h => /asb|media|video|download|edit/.test(h)).slice(0, 40)};
}
"""

BUTTONS = r"""
() => Array.from(document.querySelectorAll('button, [role=button], [role=menuitem], a')).filter(e => {
  const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).map(e => ({
  text: (e.innerText || '').trim().slice(0, 60), aria: e.getAttribute('aria-label'),
  cls: String(e.className || '').slice(0, 100), tag: e.tagName.toLowerCase()})).slice(0, 200)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9333)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    res: dict = {"steps": [], "net": [], "downloads": [], "errors": []}
    pw = sync_playwright().start()
    br = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{a.port}", timeout=30000)
    ctx = br.contexts[0]
    pages = [p for p in ctx.pages if "flow" in p.url or "labs.google" in p.url]
    if not pages:
        print("Không thấy tab Flow. Mở project Flow trong cửa sổ Chrome của tool rồi chạy lại.")
        return 1
    page = ([p for p in pages if "/project" in p.url] or pages)[0]
    page.bring_to_front()

    def on_resp(r):
        try:
            u = r.url
            ct = r.headers.get("content-type", "")
            item = {"url": u[:400], "status": r.status, "ct": ct[:80], "t": time.time()}
            if "video" in ct or u.endswith(".mp4"):
                item["video"] = True
            elif "json" in ct or "batchexecute" in u or "protobuf" in ct or "text" in ct:
                body = r.text()
                if re.search(r"asb|mp4|video|media|fife|storage\.googleapis", body, re.I):
                    item["body"] = body[:20000]
            res["net"].append(item)
        except Exception as e:  # noqa: BLE001
            res["errors"].append(f"resp {e}")
    page.on("response", on_resp)

    def step(name):
        try:
            page.screenshot(path=str(out / f"buoc_{len(res['steps']):02d}_{name}.png"))
            d = page.evaluate(DUMP_TILES)
            d["name"] = name
            d["buttons"] = page.evaluate(BUTTONS)
            res["steps"].append(d)
            print(f"[{name}] video={d['nVideo']} o_anh={len(d['tiles'])}")
        except Exception as e:  # noqa: BLE001
            res["errors"].append(f"{name}: {e}")

    print("1) Tải lại trang, ghi phản hồi mạng 15 giây...")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(15000)
    step("sau_tai_lai")
    tiles = page.locator("img[src*='/asb/'], img[src*='googleusercontent']")
    n = tiles.count()
    print(f"   thấy {n} ảnh video")
    if n:
        t0 = tiles.nth(0)
        print("2) Di chuột lên ô video đầu tiên...")
        try:
            t0.hover(timeout=10000); page.wait_for_timeout(3000); step("di_chuot")
        except Exception as e:  # noqa: BLE001
            res["errors"].append(f"hover {e}")
        print("3) Bấm mở ô video...")
        try:
            t0.click(timeout=10000); page.wait_for_timeout(5000); step("mo_video")
        except Exception as e:  # noqa: BLE001
            res["errors"].append(f"click {e}")
        print("4) Thử nút Tải xuống...")
        for css in ["button[aria-label*='Tải xuống' i]", "button[aria-label*='Download' i]",
                    "button:has(i:text-is('download'))", "[role=menuitem]:has-text('Tải xuống')",
                    "[role=menuitem]:has-text('Download')"]:
            try:
                b = page.locator(css).first
                if not b.count() or not b.is_visible():
                    continue
                b.click(timeout=5000); page.wait_for_timeout(1500); step("bam_tai_xuong")
                # có thể hiện menu chọn chất lượng
                for css2 in ["[role=menuitem]", "button:has-text('720')", "button:has-text('1080')",
                             "button:has-text('Kích thước gốc')", "button:has-text('Original')"]:
                    m = page.locator(css2)
                    if m.count() and m.first.is_visible():
                        try:
                            with page.expect_download(timeout=60000) as dl:
                                m.first.click()
                            d = dl.value
                            p = out / (d.suggested_filename or "video.mp4")
                            d.save_as(str(p))
                            res["downloads"].append({"url": d.url[:500], "file": str(p), "size": p.stat().st_size,
                                                     "via": css + " > " + css2})
                            print(f"   ĐÃ TẢI: {p.name} ({p.stat().st_size} byte)")
                        except Exception as e:  # noqa: BLE001
                            res["errors"].append(f"download {css2}: {e}")
                        break
                break
            except Exception as e:  # noqa: BLE001
                res["errors"].append(f"btn {css}: {e}")
        page.keyboard.press("Escape"); page.wait_for_timeout(1500); step("sau_esc")
    (out / "probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Xong. Gửi lại toàn bộ thư mục: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
