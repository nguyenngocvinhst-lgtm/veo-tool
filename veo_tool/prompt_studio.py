"""Xưởng Prompt AI: dùng Gemini (key miễn phí AI Studio hoặc Google Cloud) viết kịch bản + prompt Veo theo cảnh."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Settings
from .samples import load_samples
from . import viral

# Gemini 2.5 đã ngừng ngày 20/10/2026. Model đầu tiên là mặc định; lỗi "không tìm thấy model" sẽ tự thử model kế tiếp.
# v0.9.2: mặc định dòng Flash-Lite có Free Tier; dùng API key miễn phí thì chỉ thử các model Flash miễn phí.
TEXT_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
BATCH = 12  # số cảnh mỗi lần gọi để tránh câu trả lời quá dài


@dataclass
class StudioRequest:
    idea: str
    template_name: str
    style_guide: str
    scenes: int = 10
    seconds: int = 8
    aspect: str = "16:9"
    prompt_lang: str = "English"
    narration_lang: str = "Tiếng Việt"
    narration: bool = True
    dialogue: bool = False
    extra: str = ""
    viral: str = ""  # lựa chọn trong viral.choices(); rỗng = không dùng


@dataclass
class StudioResult:
    title: str = ""
    style_lock: str = ""
    characters: list = field(default_factory=list)
    locations: list = field(default_factory=list)  # [{"id": "B01", "look": ...}] bối cảnh cố định
    genre: str = ""
    viral: dict = field(default_factory=dict)  # {"formula", "hooks": [{"hook","why"}], "comment_bait"}
    scenes: list = field(default_factory=list)  # [{"prompt":..., "narration":...}]

    @property
    def prompts(self) -> list[str]:
        return [" ".join(s["prompt"].split()) for s in self.scenes]

    def character_sheet(self) -> str:
        return "\n".join(f"{c['name']}: {c['look']}" for c in self.characters)

    def location_sheet(self) -> str:
        return "\n".join(f"{b['id']}: {b['look']}" for b in self.locations)

    def save(self, folder: str | Path, seconds: int) -> Path:
        folder = Path(folder)
        pdir = folder / "PROMPTS"
        pdir.mkdir(parents=True, exist_ok=True)
        for i, s in enumerate(self.scenes, 1):
            (pdir / f"Scene_{i:03d}.txt").write_text(s["prompt"], encoding="utf-8")
        (folder / "prompts_all.txt").write_text("\n".join(self.prompts), encoding="utf-8")
        if self.viral:
            v = self.viral
            hooks = "\n".join(f"{i}. {h.get('hook', '')}\n   → Vì sao giữ chân: {h.get('why', '')}"
                              for i, h in enumerate(v.get("hooks") or [], 1))
            (folder / "KichBan_viral.txt").write_text(
                f"TÊN: {self.title}\nCÔNG THỨC: {v.get('formula', '')}\n\n"
                f"CÂU MỞ ĐẦU (3 giây đầu, chọn 1; cảnh 1 đang dùng câu tốt nhất):\n{hooks}\n\n"
                f"CÂU KÉO BÌNH LUẬN Ở CUỐI: {v.get('comment_bait', '')}\n", encoding="utf-8")
        if self.characters or self.locations:
            (folder / "NhanVat.txt").write_text(
                f"LOẠI PHIM: {self.genre}\nPHONG CÁCH: {self.style_lock}\n\n"
                "NHÂN VẬT (đã chèn nguyên văn vào mọi cảnh có mặt):\n" + (self.character_sheet() or "(không có)") +
                "\n\nBỐI CẢNH CỐ ĐỊNH:\n" + (self.location_sheet() or "(không có)") + "\n", encoding="utf-8")
        if any(s.get("narration") for s in self.scenes):
            (folder / "Narration.srt").write_text(make_srt([s.get("narration", "") for s in self.scenes], seconds), encoding="utf-8")
        (folder / "project.json").write_text(json.dumps(self.__dict__, ensure_ascii=False, indent=2), encoding="utf-8")
        return folder


def parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise RuntimeError("Gemini trả về không đúng định dạng JSON")


def make_srt(lines: list[str], seconds: int) -> str:
    def ts(t):
        return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d},000"
    out = []
    for i, ln in enumerate(lines, 1):
        out.append(f"{i}\n{ts((i - 1) * seconds)} --> {ts(i * seconds)}\n{ln.strip()}\n")
    return "\n".join(out)


SYSTEM = """You are a senior AI-video director who writes production prompts for Google Veo 3.1.
Rules for every scene prompt:
- One continuous {seconds}-second shot, aspect ratio {aspect}. One clear action per scene, sized to fit {seconds} seconds.
- CHARACTER CONSISTENCY IS CRITICAL. The tool automatically puts the style lock, the full character sheet
  (fixed look of every character) and the fixed location description at the start of each scene prompt. So in the
  scene prompt refer to each character ONLY by their exact name from the character sheet (same spelling, never
  translate or replace it with "the mother", "the boy", "Mom"...). Do NOT describe or change their face, hair, body,
  age or clothes, and never introduce new outfits, props worn on the body or new recurring characters.
  Name the fixed location ONLY in the separate "location" field (e.g. B01). NEVER write location ids such as
  B01 or B03 inside the scene prompt text (Veo would draw them as letters); describe only what is new in this shot.
- Keep visual style identical across all scenes: {style_lock_hint}
- Audio: {dialogue_rule}. The AUDIO / ÂM THANH part of a scene prompt contains ONLY ambient sound, music and sound
  effects. NEVER put the narration text (or any voice-over words) inside the scene prompt: narration goes only in
  the separate "narration" field and is recorded later. {narr_audio}
- Write scene prompts in {prompt_lang}. Write narration in {narration_lang}, about {words} words per scene so it can be read within {seconds} seconds.
- Avoid real celebrities, brands, gore and anything unsafe; Veo will block them.
- If the niche style guide, the extra requirements or the sample prompts contradict a general rule above, follow
  the niche / extra requirements / samples.
{format_rules}"""

# Cấu trúc mặc định lấy từ gói 90 cảnh mẫu của người dùng (Scene_001…Scene_090.txt)
DEFAULT_FORMAT = {
    "English": "SETTING, ACTION, CAMERA, MOTION & EFFECTS, AUDIO, FINAL REQUIREMENTS",
    "Vietnamese": "BỐI CẢNH, HÀNH ĐỘNG, GÓC MÁY, CHUYỂN ĐỘNG VÀ HIỆU ỨNG, ÂM THANH, YÊU CẦU CUỐI",
}


def format_rules(samples: list[str], lang: str) -> str:
    if samples:
        ex = "\n".join(f"<sample {i}>\n{s}\n</sample {i}>" for i, s in enumerate(samples, 1))
        return ("SAMPLE PROMPTS FOR THIS NICHE (provided by the user). Write every scene prompt in EXACTLY the same "
                "format as these samples: same section labels in the same order, same level of detail, same length, "
                "same kind of camera, sound and final-requirement wording. Copy the FORMAT, never copy their story "
                "content. EXCEPTION: if a sample opens with a general style/format sentence before its first "
                "labelled section, do NOT write that sentence; the tool adds the style lock, characters and "
                "location automatically. Start each scene prompt directly with the first labelled section:\n" + ex)
    labels = DEFAULT_FORMAT.get(lang, DEFAULT_FORMAT["English"])
    return ("Write each scene prompt as labelled sections in this order, each label in capitals followed by a colon: "
            f"{labels}. The last section lists the negatives: no subtitles, no on-screen text, no logos, no watermark.")


def _schema_outline(viral_on: bool = False):
    s = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "style_lock": {"type": "string", "description": "One paragraph describing the fixed visual style for all scenes"},
            "characters": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string", "description": "Short unique name used in every scene"},
                "look": {"type": "string", "description": LOOK_HINT}}, "required": ["name", "look"]}},
            "locations": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string", "description": "B01, B02, ..."},
                "look": {"type": "string", "description": LOCATION_HINT}}, "required": ["id", "look"]}},
            "beats": {"type": "array", "items": {"type": "string"}, "description": "One short line per scene"},
        },
        "required": ["title", "style_lock", "characters", "locations", "beats"],
    }
    if viral_on:
        s["properties"].update(viral.outline_fields())
        s["required"] = s["required"] + ["formula", "hooks", "comment_bait"]
    return s


def _schema_scenes():
    return {
        "type": "object",
        "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
            "prompt": {"type": "string"},
            "characters": {"type": "array", "items": {"type": "string"},
                           "description": "Exact names (from the character sheet) of the characters visible in this scene"},
            "location": {"type": "string", "description": "Location id from the location sheet, or empty"},
            "narration": {"type": "string"}}, "required": ["prompt", "characters", "narration"]}}},
        "required": ["scenes"],
    }


LOOK_HINT = ("A fixed character sheet of 45-80 words, specific enough that every scene renders the SAME character: "
             "species (human, animal, bird, fairy, spirit…)/ethnicity, age, height and body shape; face shape, eye colour and shape, eyebrows, nose; "
             "hair (colour, length, style) or fur; skin tone; the ONE outfit worn in every scene with exact colours "
             "and materials; shoes; signature accessories. No actions, no emotions, no scenery.")

LOCATION_HINT = ("A fixed description of a recurring location, 25-50 words: layout (left/centre/right/background), "
                 "key objects with colours and materials. Do NOT mention time of day, weather or lighting (each scene "
                 "sets those itself). No characters, no actions.")

_LABELS = {
    "English": ("Visual style (identical in every scene)", "Characters (keep EXACTLY this look, same face, hair and "
                "outfit in every scene)", "Scene", "Setting layout (lighting as described above)"),
    "Vietnamese": ("Phong cách hình ảnh (giống hệt ở mọi cảnh)", "Nhân vật (giữ ĐÚNG ngoại hình này, cùng khuôn mặt, "
                   "tóc và trang phục ở mọi cảnh)", "Cảnh", "Bố cục bối cảnh (ánh sáng theo mô tả ở trên)"),
}


def _mentioned(text: str, name: str) -> bool:
    return bool(name) and re.search(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", text.lower()) is not None


def scene_characters(characters: list[dict], scene: dict) -> list[dict]:
    """Nhân vật có mặt trong cảnh: theo danh sách Gemini trả về, cộng thêm tên xuất hiện trong prompt."""
    listed = scene.get("characters") or []
    listed = [str(x).strip().lower() for x in listed if str(x).strip()] if isinstance(listed, list) else []
    out = []
    for c in characters:
        name = str(c.get("name", "")).strip()
        if name and (name.lower() in listed or _mentioned(str(scene.get("prompt", "")), name)):
            out.append(c)
    return out


def strip_narration(body: str, narration: str) -> str:
    """Gemini đôi khi chép nguyên lời thuyết minh vào phần ÂM THANH: xóa đi (Veo sẽ đọc thành tiếng/chữ)."""
    n = " ".join(narration.split()).strip(" \"'“”")
    if len(n) < 12:
        return body
    for q in ("", '"', "'", "“"):
        for end in ("", '"', "'", "”"):
            body = body.replace(f"{q}{n}{end}", "")
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s{2,}", " ", body)).strip()


_LOC_ID = re.compile(r"(?<![\w-])B\d{1,3}(?![\w-])")


def strip_location_ids(text: str) -> str:
    """Xóa mã bối cảnh (B01, B03…) khỏi chữ gửi Veo: Veo vẽ nguyên chữ "B03" lên video."""
    t = _LOC_ID.sub("", text)
    t = re.sub(r"([:(])\s*[,;–-]\s*", r"\1 ", t)       # "BỐI CẢNH: B03, nhà…" -> "BỐI CẢNH: nhà…"
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s{2,}", " ", t))
    return t.strip()


def scene_location(locations: list[dict], scene: dict) -> dict | None:
    lid = str(scene.get("location") or "").strip().lower()
    for b in locations:
        if lid and str(b.get("id", "")).strip().lower() == lid:
            return b
    return None


def _sentence(s: str) -> str:
    """Gộp khoảng trắng, bỏ dấu chấm/phẩy thừa ở cuối rồi kết bằng đúng 1 dấu chấm (tránh 'sandals..')."""
    s = " ".join(str(s).split()).rstrip(" .;,")
    return s + "." if s and not s.endswith(("!", "?")) else s


def compose_prompt(body: str, style_lock: str, chars: list[dict], lang: str = "English",
                   location: dict | None = None) -> str:
    """Ghép prompt cuối: nội dung cảnh + phong cách + hồ sơ nhân vật (nguyên văn, giống hệt mọi cảnh) + bối cảnh cố định."""
    st_lbl, ch_lbl, _sc_lbl, lo_lbl = _LABELS.get(lang, _LABELS["English"])
    parts = []
    if style_lock.strip():
        parts.append(f"{st_lbl}: {_sentence(style_lock)}")
    if chars:
        parts.append(f"{ch_lbl}: " + " | ".join(f"{c['name']} = {_sentence(c['look']).rstrip('.')}" for c in chars) + ".")
    if location:
        parts.append(f"{lo_lbl}: {_sentence(location['look'])}")
    body = strip_location_ids(" ".join(body.split()))
    if not parts:
        return body
    # Phần RIÊNG của cảnh đứng đầu để Veo đọc nội dung cảnh trước, phần cố định (phong cách, nhân vật, bối cảnh) theo sau.
    return " ".join([_sentence(body)] + parts)


class PromptStudio:
    def __init__(self, s: Settings, model: str):
        self.s = s
        self.model = model
        self.mode = "fake"
        self.fake = os.environ.get("VEO_FAKE") == "1"
        if not self.fake:
            from .gemini_text import first_model, make_text_client
            self.client, self.mode = make_text_client(s)
            self.model = first_model(model, self.mode)
        self._tried = {self.model}

    def _next_model(self) -> bool:
        from .gemini_text import fallback_models
        rest = [m for m in fallback_models(self.mode) if m not in self._tried]
        self._tried.add(self.model)
        if not rest:
            return False
        self.model = rest[0]
        self._tried.add(self.model)
        return True

    def _ask(self, system: str, user: str, schema: dict, log: Callable[[str], None] = lambda m: None) -> dict:
        if self.fake:
            return self._fake(user, schema)
        import time
        from google.genai import types
        from .gemini_text import friendly_error, is_billing_error, is_model_missing, is_quota_error
        use_schema = True
        last = None
        attempt = 0
        while attempt < 4:
            attempt += 1
            try:
                cfg = dict(system_instruction=system, temperature=0.9, response_mime_type="application/json")
                if use_schema:
                    cfg["response_json_schema"] = schema
                else:
                    user_x = user + "\n\nReturn ONLY valid JSON matching this schema:\n" + json.dumps(schema)
                r = self.client.models.generate_content(
                    model=self.model, contents=user if use_schema else user_x,
                    config=types.GenerateContentConfig(**cfg))
                return parse_json(r.text or "")
            except Exception as e:
                last = e
                msg = str(e)
                if "API_KEY" in msg or "api key" in msg.lower():
                    raise RuntimeError(friendly_error(msg, self.mode))
                if is_billing_error(msg):
                    # Lỗi 403 "cần bật thanh toán": với key miễn phí thì thử model Flash miễn phí khác
                    if self.mode == "key" and self._next_model():
                        log(f"Model này cần trả phí, chuyển sang model miễn phí {self.model}…")
                        attempt -= 1
                        continue
                    raise RuntimeError(friendly_error(msg, self.mode))
                if is_quota_error(msg) and self.mode == "key" and self._next_model():
                    # Mỗi model Flash có lượt miễn phí riêng: hết lượt model này thì dùng model khác
                    log(f"Hết lượt miễn phí của model trước, chuyển sang {self.model}…")
                    attempt -= 1
                    continue
                if use_schema and ("schema" in msg.lower() or "INVALID_ARGUMENT" in msg):
                    use_schema = False  # model không hỗ trợ schema: chuyển sang yêu cầu JSON bằng lời
                    continue
                if is_model_missing(msg):
                    if self._next_model():
                        log(f"Model không dùng được, chuyển sang {self.model}…")
                        attempt -= 1
                        continue
                    raise RuntimeError(friendly_error(msg, self.mode))
                if any(k in msg for k in ("400", "401", "403", "PERMISSION", "API_KEY")) and "429" not in msg:
                    raise RuntimeError(friendly_error(msg, self.mode))
                wait = 5 * 2 ** attempt
                log(f"Gemini đang bận / hết lượt tạm thời, thử lại sau {wait}s…")
                time.sleep(wait)
        raise RuntimeError(friendly_error(str(last), self.mode))

    def run(self, req: StudioRequest, log: Callable[[str], None] = print,
            should_stop: Callable[[], bool] = lambda: False) -> StudioResult:
        words = max(8, int(req.seconds * 2.3))
        samples = load_samples(req.template_name)
        if samples:
            log(f"Dùng {len(samples)} prompt mẫu của danh mục «{req.template_name}»")
        system = SYSTEM.format(
            format_rules=format_rules(samples, req.prompt_lang) + (
                "\n" + viral.rules(req.viral) if viral.rules(req.viral) else ""),
            seconds=req.seconds, aspect=req.aspect, prompt_lang=req.prompt_lang, narration_lang=req.narration_lang,
            words=words, style_lock_hint=req.style_guide or "decide one and keep it",
            narr_audio=("End the audio part with: no voice-over, no narration speech." if req.narration else ""),
            dialogue_rule=("characters may speak ONE short line in quotes per scene" if req.dialogue
                           else "NO dialogue, no lip-sync, no speaking characters"))
        log("Bước 1: viết dàn ý, nhân vật, phong cách…")
        outline = self._ask(system, (
            f"Video niche: {req.template_name}. Style guide: {req.style_guide}\n"
            f"Idea / topic: {req.idea}\nExtra requirements: {req.extra or '-'}\n"
            f"Create a title, a style_lock paragraph, EVERY recurring character (up to 6): anyone or anything "
            f"that appears in 2 or more beats needs a sheet, including animals, birds, magical beings, spirits, "
            f"fairies, old sages and mascots; each 'look' is a detailed fixed character sheet written in {req.prompt_lang}: {LOOK_HINT}), the recurring locations "
            f"(1-6, ids B01, B02…; {LOCATION_HINT}), and exactly {req.scenes} story beats with a strong hook in beat 1 "
            f"and a satisfying ending." + (
                " Also give the viral formula used, 3-5 alternative 3-second hooks (beat 1 must use the best one) "
                "and the end-of-video comment bait (the last beat must deliver it)." if viral.rules(req.viral) else "")),
            _schema_outline(bool(viral.rules(req.viral))), log)
        beats = [str(b) for b in (outline.get("beats") or []) if str(b).strip()][:req.scenes]
        if len(beats) < req.scenes:  # Gemini trả thiếu ý cảnh: hỏi thêm phần còn thiếu thay vì lấp câu chung chung
            log(f"Gemini mới trả {len(beats)}/{req.scenes} ý cảnh, đang hỏi thêm…")
            more = self._ask(system, (
                f"Story so far ({len(beats)} beats):\n" + "\n".join(f"{i + 1}. {b}" for i, b in enumerate(beats)) +
                f"\nIdea: {req.idea}\nWrite exactly {req.scenes - len(beats)} MORE beats that continue it to a "
                f"satisfying ending."), {"type": "object", "properties": {"beats": {"type": "array", "items": {
                    "type": "string"}}}, "required": ["beats"]}, log)
            beats += [str(b) for b in (more.get("beats") or []) if str(b).strip()][:req.scenes - len(beats)]
        if len(beats) < req.scenes:
            log(f"⚠ Gemini chỉ viết được {len(beats)}/{req.scenes} ý cảnh; {req.scenes - len(beats)} cảnh cuối "
                f"được viết tiếp tự do, nên xem lại.")
        while len(beats) < req.scenes:
            beats.append(f"Continue the story naturally (scene {len(beats) + 1})")
        res = StudioResult(title=outline.get("title", ""), style_lock=outline.get("style_lock", ""),
                           characters=outline.get("characters", []), genre=req.template_name)
        if viral.rules(req.viral):
            res.viral = {"formula": str(outline.get("formula", "")), "comment_bait": str(outline.get("comment_bait", "")),
                         "hooks": [h for h in (outline.get("hooks") or []) if isinstance(h, dict)][:5]}
            if res.viral["formula"]:
                log(f"Công thức viral: {res.viral['formula']}")
        res.locations = [{"id": str(b.get("id", "")).strip(), "look": " ".join(str(b.get("look", "")).split())}
                         for b in (outline.get("locations") or []) if isinstance(b, dict) and str(b.get("id", "")).strip()]
        res.characters = [{"name": str(c.get("name", "")).strip(), "look": " ".join(str(c.get("look", "")).split())}
                          for c in res.characters if isinstance(c, dict) and str(c.get("name", "")).strip()]
        chars = "\n".join(f"- {c['name']}: {c['look']}" for c in res.characters) or "- (none)"
        names = ", ".join(c["name"] for c in res.characters)
        locs = "\n".join(f"- {b['id']}: {b['look']}" for b in res.locations) or "- (none)"
        for start in range(0, req.scenes, BATCH):
            if should_stop():
                raise InterruptedError("Đã dừng")
            part = beats[start:start + BATCH]
            log(f"Bước 2: viết prompt cảnh {start + 1}–{start + len(part)} / {req.scenes}…")
            got: list = []
            for _try in range(3):  # model đôi khi trả thiếu cảnh: hỏi lại phần còn thiếu
                todo = part[len(got):]
                if not todo:
                    break
                k0 = start + len(got)
                prev = (got[-1]["prompt"] if got else res.scenes[-1].get("body", res.scenes[-1]["prompt"])
                        if res.scenes else "(this is the beginning)")
                data = self._ask(system, (
                    f"Title: {res.title}\nSTYLE LOCK (added automatically, do not repeat): {res.style_lock}\n"
                    f"CHARACTER SHEET (added automatically, do not repeat; refer only by these exact names: {names or '-'}):\n{chars}\n"
                    f"LOCATION SHEET (description added automatically; put the id only in the 'location' field, "
                    f"never in the prompt text):\n{locs}\n"
                    f"Previous scene prompt for continuity: {prev}\n"
                    f"Write exactly {len(todo)} scene prompts for these beats, in order:\n" +
                    "\n".join(f"{k0 + i + 1}. {b}" for i, b in enumerate(todo)) +
                    ("" if req.narration else "\nSet narration to an empty string.")), _schema_scenes(), log)
                got += [g for g in data.get("scenes", []) if isinstance(g, dict) and str(g.get("prompt", "")).strip()][:len(todo)]
            if len(got) < len(part):
                raise RuntimeError(f"Gemini chỉ trả {len(got)}/{len(part)} cảnh cho đoạn {start + 1}-{start + len(part)}")
            for g in got:
                body = strip_narration(" ".join(str(g["prompt"]).split()), str(g.get("narration", "")))
                cs = scene_characters(res.characters, g)
                loc = scene_location(res.locations, g)
                res.scenes.append({"prompt": compose_prompt(body, res.style_lock, cs, req.prompt_lang, loc), "body": body,
                                   "location": loc["id"] if loc else "",
                                   "characters": [c["name"] for c in cs],
                                   "narration": str(g.get("narration", "")).strip() if req.narration else ""})
        log(f"Xong: {len(res.scenes)} prompt")
        return res

    def _fake(self, user: str, schema: dict) -> dict:
        import re, time
        time.sleep(0.3)
        if "beats" in schema["properties"] and "MORE beats" in user:
            n = int(re.search(r"exactly (\d+) MORE beats", user).group(1))
            return {"beats": [f"more {i + 1}" for i in range(n)]}
        if "beats" in schema["properties"]:
            n = int(re.search(r"exactly (\d+) story beats", user).group(1))
            extra = ({"formula": "3. Lợi ích phút chót", "comment_bait": "Bạn chọn A hay B?",
                      "hooks": [{"hook": "Cận cảnh…", "why": "tò mò"}]} if "formula" in schema["properties"] else {})
            return {**extra, "title": "Demo", "style_lock": "2D flat cartoon", "characters": [{"name": "Milo", "look": "orange cat, blue scarf"}],
                    "locations": [{"id": "B01", "look": "sunny garden, white fence on the left, apple tree in the centre"}],
                    "beats": [f"beat {i + 1}" for i in range(n)]}
        nums = re.findall(r"^(\d+)\. ", user, re.M)
        return {"scenes": [{"prompt": f"[demo] Scene {k}: Milo walks in the garden ... no subtitles.", "characters": ["Milo"], "location": "B01",
                            "narration": f"Lời thuyết minh cảnh {k}."} for k in nums]}
