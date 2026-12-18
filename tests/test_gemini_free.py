"""v0.9.2: lỗi 403 'cần bật thanh toán' khi tạo prompt → tự đổi sang model Flash miễn phí, báo lỗi tiếng Việt."""
import json
import sys
import types as pytypes

import pytest

from veo_tool import gemini_text, prompt_studio
from veo_tool.config import Settings

BILLING = ("403 PERMISSION_DENIED. {'error': {'code': 403, 'message': 'This API method requires billing to be enabled. "
           "Please enable billing on project #1040264611815'}}")


class FakeModels:
    def __init__(self, fail_models):
        self.fail = fail_models
        self.calls = []

    def generate_content(self, model, contents, config=None):
        self.calls.append(model)
        if model in self.fail:
            raise Exception(BILLING)
        if "story beats" in contents:
            body = {"title": "T", "style_lock": "S", "characters": [], "beats": ["a", "b"]}
        else:
            body = {"scenes": [{"prompt": "p1", "narration": "n1"}, {"prompt": "p2", "narration": "n2"}]}
        return pytypes.SimpleNamespace(text=json.dumps(body))


def _studio(monkeypatch, mode, fail, model="gemini-3-pro"):
    monkeypatch.delenv("VEO_FAKE", raising=False)
    fm = FakeModels(fail)
    monkeypatch.setattr(gemini_text, "make_text_client", lambda s: (pytypes.SimpleNamespace(models=fm), mode))
    st = prompt_studio.PromptStudio(Settings(gemini_api_key="AIzaTEST"), model)
    return st, fm


def test_key_mode_pro_model_switches_to_flash_lite(monkeypatch):
    st, fm = _studio(monkeypatch, "key", fail=set())
    assert st.model == "gemini-3.1-flash-lite"


def test_billing_403_retries_with_free_flash(monkeypatch):
    st, fm = _studio(monkeypatch, "key", fail={"gemini-3.1-flash-lite"})
    req = prompt_studio.StudioRequest(idea="hổ và hươu", template_name="x", style_guide="y", scenes=2)
    res = st.run(req, log=lambda m: None)
    assert len(res.scenes) == 2
    assert fm.calls[0] == "gemini-3.1-flash-lite" and fm.calls[1] == "gemini-3.5-flash"


def test_vertex_billing_gives_vietnamese_hint(monkeypatch):
    st, fm = _studio(monkeypatch, "vertex", fail={"gemini-3.1-flash-lite"}, model="gemini-3.1-flash-lite")
    req = prompt_studio.StudioRequest(idea="x", template_name="x", style_guide="y", scenes=2)
    with pytest.raises(RuntimeError) as e:
        st.run(req, log=lambda m: None)
    assert "aistudio.google.com" in str(e.value) and "THANH TOÁN" in str(e.value)
    assert len(fm.calls) == 1


def test_all_free_models_fail(monkeypatch):
    st, fm = _studio(monkeypatch, "key", fail=set(gemini_text.FREE_MODELS))
    req = prompt_studio.StudioRequest(idea="x", template_name="x", style_guide="y", scenes=2)
    with pytest.raises(RuntimeError) as e:
        st.run(req, log=lambda m: None)
    assert "project MỚI" in str(e.value)
    assert fm.calls == gemini_text.FREE_MODELS


def test_normal_rate_limit_is_not_billing():
    assert not gemini_text.is_billing_error("429 RESOURCE_EXHAUSTED generate_content_free_tier_requests, limit: 15")
    assert gemini_text.is_billing_error("429 RESOURCE_EXHAUSTED free_tier_requests, limit: 0, model: gemini-3-pro")


def test_no_key_no_project_message():
    with pytest.raises(ValueError) as e:
        gemini_text.make_text_client(Settings())
    assert "aistudio.google.com" in str(e.value)


def test_real_429_message_is_quota_not_billing():
    # Câu thật của Gemini API khi hết lượt có chữ "billing" nhưng KHÔNG phải lỗi thiếu thanh toán
    msg = ("429 RESOURCE_EXHAUSTED. You exceeded your current quota, please check your plan and billing details. "
           "Quota exceeded for metric: generate_content_free_tier_requests, limit: 15")
    assert not gemini_text.is_billing_error(msg)
    assert gemini_text.is_quota_error(msg)
    assert "hết lượt miễn phí" in gemini_text.friendly_error(msg, "key")


def test_image_client_uses_key_without_project():
    from veo_tool import ai_tools
    c = ai_tools._image_client(Settings(gemini_api_key="AIzaTEST"))
    assert c is not None
    with pytest.raises(ValueError):
        ai_tools._image_client(Settings())
    assert "THANH TOÁN" in ai_tools._image_error("429 RESOURCE_EXHAUSTED free_tier limit: 0")


def test_quota_on_one_model_switches_to_next_free_model(monkeypatch):
    st, fm = _studio(monkeypatch, "key", fail={gemini_text.FREE_MODELS[0]}, model=gemini_text.FREE_MODELS[0])
    monkeypatch.setattr(sys.modules[__name__], "BILLING",
                        "429 RESOURCE_EXHAUSTED. You exceeded your current quota, please check your plan and billing details.")
    req = prompt_studio.StudioRequest(idea="x", template_name="x", style_guide="y", scenes=2)
    res = st.run(req, log=lambda m: None)
    assert len(res.scenes) == 2
    assert fm.calls[0] == gemini_text.FREE_MODELS[0] and fm.calls[1] == gemini_text.FREE_MODELS[1]
