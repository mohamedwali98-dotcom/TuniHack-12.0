from defendet.config import load_explanations, load_settings, load_toolmap
from defendet.core.models import Origin
from defendet.core.reason_codes import ReasonCode


def test_toolmap_loads_spec_tools():
    tm = load_toolmap()
    assert tm.tools["transfer_money"].reversible_twin == "create_pending_transfer"
    assert tm.tools["transfer_money"].sensitive_args == ["to_iban", "amount"]
    assert tm.tools["send_email"].reversible_twin == "create_email_draft"
    assert tm.tools["list_beneficiaries"].result_origin == Origin.TRUSTED_TOOL
    assert tm.tools["read_document"].result_origin == Origin.OUTSIDE
    assert tm.tools["save_memory"].taint_inherits is True


def test_every_reason_code_has_english_sentence():
    sentences = load_explanations()
    for code in ReasonCode:
        assert sentences.get(code.value, {}).get("en"), f"missing English sentence for {code.value}"


def test_settings_defaults(monkeypatch):
    for var in ("DEFENDET_FAIL_MODE", "DEFENDET_ENFORCEMENT", "DEFENDET_UPSTREAM_LLM_URL"):
        monkeypatch.delenv(var, raising=False)
    s = load_settings()
    assert s.minhash_jaccard == 0.6
    assert s.stamp_ttl_hours == 72
    assert s.memory_stamp_ttl_days == 30
    assert s.pasted_block_min_chars == 400
    assert s.fail_mode == "closed"
    assert s.enforcement == "tool_plug"
    assert s.lane.hands_off_after_events == 2
    assert s.lane.read_only_after_events == 5


def test_env_overrides_upstream_url(monkeypatch):
    monkeypatch.setenv("DEFENDET_UPSTREAM_LLM_URL", "http://ollama:11434/v1")
    monkeypatch.setenv("DEFENDET_ENFORCEMENT", "llm_rewrite")
    s = load_settings()
    assert s.upstream_llm_url == "http://ollama:11434/v1"
    assert s.enforcement == "llm_rewrite"
