"""Xưởng Prompt AI: dùng Gemini (key miễn phí AI Studio hoặc Google Cloud) viết kịch bản + prompt Veo theo cảnh."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Settings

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


@dataclass
class StudioResult:
    title: str = ""
    style_lock: str = ""
    characters: list = field(default_factory=list)
    scenes: list = field(default_factory=list)  # [{"prompt":..., "narration":...}]

    @property
    def prompts(self) -> list[str]:
        return [" ".join(s["prompt"].split()) for s in self.scenes]

    def save(self, folder: str | Path, seconds: int) -> Path:
        folder = Path(folder)
        pdir = folder / "PROMPTS"
        pdir.mkdir(parents=True, exist_ok=True)
        for i, s in enumerate(self.scenes, 1):
            (pdir / f"Scene_{i:03d}.txt").write_text(s["prompt"], encoding="utf-8")
        (folder / "prompts_all.txt").write_text("\n".join(self.prompts), encoding="utf-8")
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
- One continuous {seconds}-second shot, aspect ratio {aspect}. One clear action per scene.
- Structure: STYLE · SETTING · SUBJECTS (re-describe recurring characters with the SAME exact visual description every time) · ACTION · CAMERA (shot size + movement) · LIGHTING/MOOD · AUDIO (ambient sounds/music{dialogue_rule}).
- End each prompt with: no subtitles, no on-screen text, no logos, no watermark.
- Keep visual style identical across all scenes: {style_lock_hint}
- Write scene prompts in {prompt_lang}. Write narration in {narration_lang}, about {words} words per scene so it can be read within {seconds} seconds.
- Avoid real celebrities, brands, gore and anything unsafe; Veo will block them."""


def _schema_outline():
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "style_lock": {"type": "string", "description": "One paragraph describing the fixed visual style for all scenes"},
            "characters": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "look": {"type": "string"}}, "required": ["name", "look"]}},
            "beats": {"type": "array", "items": {"type": "string"}, "description": "One short line per scene"},
        },
        "required": ["title", "style_lock", "characters", "beats"],
    }


def _schema_scenes():
    return {
        "type": "object",
        "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
            "prompt": {"type": "string"}, "narration": {"type": "string"}}, "required": ["prompt", "narration"]}}},
        "required": ["scenes"],
    }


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
        system = SYSTEM.format(
            seconds=req.seconds, aspect=req.aspect, prompt_lang=req.prompt_lang, narration_lang=req.narration_lang,
            words=words, style_lock_hint=req.style_guide or "decide one and keep it",
            dialogue_rule="; characters may speak ONE short line in quotes" if req.dialogue else "; NO dialogue, no lip-sync")
        log("Bước 1: viết dàn ý, nhân vật, phong cách…")
        outline = self._ask(system, (
            f"Video niche: {req.template_name}. Style guide: {req.style_guide}\n"
            f"Idea / topic: {req.idea}\nExtra requirements: {req.extra or '-'}\n"
            f"Create a title, a style_lock paragraph, the recurring characters (0-4, each with a precise visual look), "
            f"and exactly {req.scenes} story beats with a strong hook in beat 1 and a satisfying ending."), _schema_outline(), log)
        beats = (outline.get("beats") or [])[:req.scenes]
        while len(beats) < req.scenes:
            beats.append(f"Continue the story naturally (scene {len(beats) + 1})")
        res = StudioResult(title=outline.get("title", ""), style_lock=outline.get("style_lock", ""),
                           characters=outline.get("characters", []))
        chars = "\n".join(f"- {c['name']}: {c['look']}" for c in res.characters) or "- (none)"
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
                prev = (got[-1]["prompt"] if got else res.scenes[-1]["prompt"] if res.scenes else "(this is the beginning)")
                data = self._ask(system, (
                    f"Title: {res.title}\nSTYLE LOCK (copy into every prompt): {res.style_lock}\nCHARACTERS:\n{chars}\n"
                    f"Previous scene prompt for continuity: {prev}\n"
                    f"Write exactly {len(todo)} scene prompts for these beats, in order:\n" +
                    "\n".join(f"{k0 + i + 1}. {b}" for i, b in enumerate(todo)) +
                    ("" if req.narration else "\nSet narration to an empty string.")), _schema_scenes(), log)
                got += [g for g in data.get("scenes", []) if isinstance(g, dict) and str(g.get("prompt", "")).strip()][:len(todo)]
            if len(got) < len(part):
                raise RuntimeError(f"Gemini chỉ trả {len(got)}/{len(part)} cảnh cho đoạn {start + 1}-{start + len(part)}")
            res.scenes.extend({"prompt": " ".join(str(g["prompt"]).split()),
                               "narration": str(g.get("narration", "")).strip() if req.narration else ""} for g in got)
        log(f"Xong: {len(res.scenes)} prompt")
        return res

    def _fake(self, user: str, schema: dict) -> dict:
        import re, time
        time.sleep(0.3)
        if "beats" in schema["properties"]:
            n = int(re.search(r"exactly (\d+) story beats", user).group(1))
            return {"title": "Demo", "style_lock": "2D flat cartoon", "characters": [{"name": "Milo", "look": "orange cat, blue scarf"}],
                    "beats": [f"beat {i + 1}" for i in range(n)]}
        nums = re.findall(r"^(\d+)\. ", user, re.M)
        return {"scenes": [{"prompt": f"[demo] Scene {k}: Milo the orange cat with blue scarf ... no subtitles.",
                            "narration": f"Lời thuyết minh cảnh {k}."} for k in nums]}
