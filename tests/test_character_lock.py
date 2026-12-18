"""v1.0.4: mọi cảnh lặp lại nguyên văn hồ sơ nhân vật + phong cách để nhân vật đồng nhất giữa các video."""
import json
import types as pytypes

from veo_tool import gemini_text, prompt_studio
from veo_tool.config import Settings

MOM = "Vietnamese woman, early 30s, slim, oval face, warm brown eyes, long straight black hair in a low bun, light tan skin, soft yellow ao ba ba blouse, dark brown trousers, brown sandals, small jade bracelet on left wrist"
KITCHEN = "small Vietnamese kitchen, green tiled wall on the left, wooden table in the centre, window with morning light"
BI = "Vietnamese boy, 5 years old, small and chubby, round face, big dark brown eyes, short spiky black hair, light tan skin, red T-shirt with a white star, blue denim shorts, white sneakers, green toy dinosaur backpack"


class FakeModels:
    def __init__(self):
        self.calls = []
        self.systems = []

    def generate_content(self, model, contents, config=None):
        self.calls.append(contents)
        self.systems.append(getattr(config, "system_instruction", "") or "")
        if "story beats" in contents:
            body = {"title": "T", "style_lock": "Pixar-like 3D animation, soft lighting",
                    "characters": [{"name": "Mẹ", "look": MOM}, {"name": "Bé Bi", "look": BI}],
                    "locations": [{"id": "B01", "look": KITCHEN}],
                    "beats": ["a", "b", "c"]}
        else:
            body = {"scenes": [
                {"prompt": "SETTING: B01 at dawn. ACTION: Mẹ cooks rice.", "characters": ["Mẹ"], "location": "B01", "narration": "n1"},
                {"prompt": "Garden. Bé Bi runs to Mẹ and hugs her.", "characters": [], "narration": "n2"},
                {"prompt": "Sunset sky over the village, no people.", "characters": [], "narration": "n3"}]}
        return pytypes.SimpleNamespace(text=json.dumps(body))


def _run(monkeypatch, lang="English", tpl="x"):
    monkeypatch.delenv("VEO_FAKE", raising=False)
    fm = FakeModels()
    monkeypatch.setattr(gemini_text, "make_text_client", lambda s: (pytypes.SimpleNamespace(models=fm), "key"))
    st = prompt_studio.PromptStudio(Settings(gemini_api_key="AIzaTEST"), "gemini-3.1-flash-lite")
    req = prompt_studio.StudioRequest(idea="mẹ và bé", template_name=tpl, style_guide="y", scenes=3, prompt_lang=lang)
    return st.run(req, log=lambda m: None), fm


def test_every_scene_repeats_full_character_sheet(monkeypatch):
    res, fm = _run(monkeypatch)
    p1, p2, p3 = res.prompts
    assert MOM in p1 and BI not in p1
    assert MOM in p2 and BI in p2          # tên nhắc trong prompt dù Gemini quên liệt kê
    assert MOM not in p3 and BI not in p3  # cảnh không người: không chèn nhân vật thừa
    for p in res.prompts:
        assert not p.startswith("Scene") and ".." not in p and "Visual style (identical in every scene): Pixar-like 3D animation" in p
    # Flow nhận diện cảnh theo 40 ký tự đầu: các cảnh phải khác nhau ngay phần đầu
    assert len({p[:40] for p in res.prompts}) == 3
    assert res.scenes[1]["characters"] == ["Mẹ", "Bé Bi"]
    # Gemini được dặn chỉ gọi đúng tên, không tự tả lại nhân vật
    assert "exact names: Mẹ, Bé Bi" in fm.calls[1]


def test_vietnamese_labels_and_saved_sheet(monkeypatch, tmp_path):
    res, _ = _run(monkeypatch, "Vietnamese")
    assert res.prompts[0].startswith("SETTING: at dawn.") and "Phong cách hình ảnh" in res.prompts[0]
    assert "Nhân vật (giữ ĐÚNG ngoại hình" in res.prompts[0]
    res.save(tmp_path, 8)
    sheet = (tmp_path / "NhanVat.txt").read_text(encoding="utf-8")
    assert MOM in sheet and BI in sheet
    lines = (tmp_path / "prompts_all.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and MOM in lines[1]


def test_compose_without_characters_keeps_body():
    assert prompt_studio.compose_prompt("A  quiet  lake.", "", []) == "A quiet lake."


def test_fixed_location_inserted(monkeypatch):
    res, _ = _run(monkeypatch)
    assert KITCHEN in res.prompts[0] and KITCHEN not in res.prompts[1]
    assert res.scenes[0]["location"] == "B01"


def test_builtin_sample_from_user_package_is_used(monkeypatch):
    from veo_tool import samples
    s = samples.load_samples("Hoạt hình 2D tài liệu")
    assert len(s) == 3 and all("BỐI CẢNH:" in x and "YÊU CẦU CUỐI:" in x for x in s)
    res, fm = _run(monkeypatch, tpl="Hoạt hình 2D tài liệu")
    assert "EXACTLY the same format" in fm.systems[0] and s[0] in fm.systems[0]
    assert "do NOT write that sentence" in fm.systems[0]  # không lặp đoạn phong cách 2 lần


def test_user_sample_file_overrides(monkeypatch, tmp_path):
    from veo_tool import samples
    monkeypatch.setattr(samples, "config_dir", lambda: tmp_path)
    f = samples.ensure_user_file("Phim kinh dị")
    assert f.exists() and samples.load_samples("Phim kinh dị") == []
    f.write_text(f.read_text(encoding="utf-8") + "MẪU A: cảnh 1\n\nMẪU B: cảnh 2\n", encoding="utf-8")
    assert samples.load_samples("Phim kinh dị") == ["MẪU A: cảnh 1", "MẪU B: cảnh 2"]
    res, fm = _run(monkeypatch, tpl="Phim kinh dị")
    assert "MẪU A: cảnh 1" in fm.systems[0]


def test_no_sample_uses_structure_of_user_package(monkeypatch):
    res, fm = _run(monkeypatch, lang="Vietnamese", tpl="Không có mẫu")
    assert "BỐI CẢNH, HÀNH ĐỘNG, GÓC MÁY, CHUYỂN ĐỘNG VÀ HIỆU ỨNG, ÂM THANH, YÊU CẦU CUỐI" in fm.systems[0]


def test_missing_beats_are_asked_again(monkeypatch):
    monkeypatch.delenv("VEO_FAKE", raising=False)
    fm = FakeModels()
    orig = fm.generate_content

    def gen(model, contents, config=None):
        if "MORE beats" in contents:
            fm.calls.append(contents)
            return pytypes.SimpleNamespace(text=json.dumps({"beats": ["c"]}))
        r = orig(model, contents, config)
        if "story beats" in contents:
            body = json.loads(r.text); body["beats"] = ["a", "b"]
            r = pytypes.SimpleNamespace(text=json.dumps(body))
        return r
    fm.generate_content = gen
    monkeypatch.setattr(gemini_text, "make_text_client", lambda s: (pytypes.SimpleNamespace(models=fm), "key"))
    st = prompt_studio.PromptStudio(Settings(gemini_api_key="AIzaTEST"), "gemini-3.1-flash-lite")
    logs = []
    res = st.run(prompt_studio.StudioRequest(idea="x", template_name="x", style_guide="y", scenes=3), log=logs.append)
    assert len(res.scenes) == 3
    assert any("MORE beats" in c for c in fm.calls)
    assert "3. c" in fm.calls[-1]  # cảnh 3 dùng ý cảnh Gemini viết thêm, không phải câu lấp
    assert not any("⚠" in m for m in logs)


def test_viral_formula_rules_and_script_file(monkeypatch, tmp_path):
    from veo_tool import viral
    assert len(viral.FORMULAS) == 20 and viral.rules(viral.OFF) == ""
    monkeypatch.setenv("VEO_FAKE", "1")
    st = prompt_studio.PromptStudio(Settings(), "x")
    seen = {}
    orig = st._ask

    def spy(system, user, schema, log=lambda m: None):
        seen.setdefault("system", system); seen.setdefault("schema", schema)
        return orig(system, user, schema, log)
    st._ask = spy
    req = prompt_studio.StudioRequest(idea="bánh tráng trộn", template_name="x", style_guide="y", scenes=2,
                                      viral="3. Lợi ích phút chót")
    res = st.run(req, log=lambda m: None)
    assert "Lợi ích phút chót" in seen["system"] and "first 3 seconds" in seen["system"]
    assert "hooks" in seen["schema"]["properties"]
    res.save(tmp_path, 8)
    txt = (tmp_path / "KichBan_viral.txt").read_text(encoding="utf-8")
    assert "CÂU MỞ ĐẦU" in txt and "Bạn chọn A hay B?" in txt
    # Tắt thì không đổi gì
    res2 = prompt_studio.PromptStudio(Settings(), "x").run(
        prompt_studio.StudioRequest(idea="x", template_name="x", style_guide="y", scenes=1), log=lambda m: None)
    assert res2.viral == {}


def test_narration_not_copied_into_prompt_and_no_double_dots():
    body = 'SETTING: B01. ACTION: Ti runs. AUDIO: birds, "Ngày xửa ngày xưa có một cậu bé tên Ti." soft flute.'
    out = prompt_studio.strip_narration(body, "Ngày xửa ngày xưa có một cậu bé tên Ti.")
    assert "Ngày xửa" not in out and "birds" in out and "soft flute" in out
    p = prompt_studio.compose_prompt("A walk.", "Storybook style.", [{"name": "Ti", "look": "boy in blue sandals.."}],
                                     location={"id": "B01", "look": "village path."})
    assert ".." not in p and p.startswith("A walk.")


def test_rules_cover_all_recurring_characters_and_audio(monkeypatch):
    res, fm = _run(monkeypatch)
    assert "animals, birds, magical beings" in fm.calls[0]
    assert "NEVER put the narration text" in fm.systems[0] and "no voice-over" in fm.systems[0]
    assert "Do NOT mention time of day" in fm.calls[0]


def test_location_ids_never_sent_to_veo(monkeypatch):
    res, _ = _run(monkeypatch)
    assert all("B01" not in p and "Fixed location" not in p for p in res.prompts)
    assert KITCHEN in res.prompts[0] and "B01" not in res.prompts[0]
    assert prompt_studio.strip_location_ids("BỐI CẢNH: B03, sân đình (B03) lúc tối.") == "BỐI CẢNH: sân đình lúc tối."
