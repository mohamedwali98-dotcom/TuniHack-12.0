import pytest
from fastapi.testclient import TestClient

from defendet.core.reason_codes import ReasonCode, render_explanation
from defendet.dashboard.app import app as dashboard_app
from defendet.plugs.llm_plug import app as llm_app
from defendet.plugs.model_plug import app as model_app
from defendet.plugs.tool_plug import app as tool_app


@pytest.mark.parametrize("app, name", [(llm_app, "llm"), (tool_app, "tool"), (model_app, "model"), (dashboard_app, "dashboard")])
def test_every_plug_answers_healthz(app, name):
    r = TestClient(app).get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "plug": name}


SENTENCES = {
    "ARG_ORIGIN_OUTSIDE": {"en": "the {arg} comes from {source}", "fr": "le {arg} vient de {source}"},
}


@pytest.mark.parametrize(
    "language, expected",
    [
        ("fr", "le to_iban vient de the PDF"),
        ("derja", "the to_iban comes from the PDF"),  # missing language falls back to English
    ],
)
def test_render_explanation_language_fallback(language, expected):
    out = render_explanation(ReasonCode.ARG_ORIGIN_OUTSIDE, language, SENTENCES, arg="to_iban", source="the PDF")
    assert out == expected


def test_render_explanation_never_empty():
    out = render_explanation(ReasonCode.OVER_LIMIT, "en", {}, arg="amount")
    assert out  # falls back to the taxonomy meaning
    assert "{" not in render_explanation(ReasonCode.ARG_ORIGIN_OUTSIDE, "en", SENTENCES)  # missing fields do not leak braces
