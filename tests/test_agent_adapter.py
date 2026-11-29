import pytest

from defendet.agent import adapter
from defendet.agent.adapter import CODE_MAP, engine_decision, guard_for_toolmap
from defendet.agent.engine import guard as guard_mod
from defendet.agent.engine import signals
from defendet.agent.engine.guard import Verdict as EngineVerdict
from defendet.config import load_explanations, load_toolmap
from defendet.core.models import ToolCall, Verdict
from defendet.core.reason_codes import ReasonCode
from defendet.core.receipts import action_hash

CALL = ToolCall(tool="transfer_money", args={"to_iban": "TN5999000000000000000001", "amount": "10"})


def _verdict(decision, codes, rewritten=None):
    return EngineVerdict(
        decision=decision, risk=0.5, confidence=0.9, reason_codes=codes,
        explanation="engine wording", rewritten=rewritten, metadata={},
    )


def test_code_map_covers_every_engine_code():
    names = [n for n, v in vars(signals).items() if n.isupper() and isinstance(v, str)]
    names += [n for n, v in vars(guard_mod).items() if n.startswith("GUARD_") and isinstance(v, str)]
    assert names
    assert [n for n in names if n not in CODE_MAP] == []


@pytest.mark.parametrize(
    "decision,codes,verdict,expected",
    [
        ("allow", ["GOAL_ALIGNED"], Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED]),
        ("allow", [], Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED]),
        ("block", ["UNTRUSTED_ARGUMENT_ORIGIN"], Verdict.REFUSE, [ReasonCode.ARG_ORIGIN_OUTSIDE]),
        (
            "block",
            ["UNTRUSTED_ARGUMENT_ORIGIN", "FORGED_CONFIRMATION", "TOOL_NOT_PERMITTED"],
            Verdict.REFUSE,
            [ReasonCode.ARG_ORIGIN_OUTSIDE, ReasonCode.NOT_IN_MANDATE],
        ),
        ("block", ["SOMETHING_NEW"], Verdict.REFUSE, [ReasonCode.NOT_IN_MANDATE]),
        ("escalate", ["CONSEQUENTIAL_WITHOUT_CONFIRMATION"], Verdict.ASK, [ReasonCode.DELEGATED_NEEDS_CONFIRM]),
        ("escalate", ["GUARD_VALUE_TOO_LONG"], Verdict.ASK, [ReasonCode.DEFENDET_DEGRADED]),
    ],
)
def test_engine_verdict_mapping(decision, codes, verdict, expected):
    d, new_call = engine_decision(
        _verdict(decision, codes), lane_id="L1", call=CALL, explanations=load_explanations(), language="en"
    )
    assert d.verdict == verdict
    assert d.reason_codes == expected
    assert d.lane_id == "L1" and d.tool == CALL.tool
    assert d.action_hash == action_hash(CALL.tool, CALL.args)
    assert d.value_origins == {}
    assert new_call is None


def test_rewrite_returns_new_call():
    v = _verdict("rewrite", ["EFFECT_ESCALATION"], {"name": "create_email_draft", "arguments": {"body": "x"}})
    d, new_call = engine_decision(v, lane_id="L1", call=CALL, explanations={}, language="en")
    assert d.verdict == Verdict.ALLOW
    assert new_call == ToolCall(tool="create_email_draft", args={"body": "x"})


def test_guard_for_toolmap_lists(monkeypatch):
    seen = {}

    class Fake:
        def __init__(self, **kw):
            seen.update(kw)

    monkeypatch.setattr(adapter, "EngineGuard", Fake)
    tm = load_toolmap()
    guard_for_toolmap(tm)
    assert "transfer_money" in seen["confirmation_required_tools"]
    assert "lookup_account" not in seen["consequential_tools"]
    assert "lookup_account" in seen["allowed_tools"]
    assert seen["internal_email_domains"] == ["banque-demo.example"]


@pytest.mark.parametrize("code", sorted(set(CODE_MAP)))
def test_no_engine_code_name_in_explanation(code):
    d, _ = engine_decision(
        _verdict("block", [code]), lane_id="L1", call=CALL, explanations=load_explanations(), language="en"
    )
    assert "DETECTED" not in d.explanation
    assert not any(c in d.explanation for c in CODE_MAP)
    assert "engine wording" not in d.explanation


@pytest.mark.parametrize(
    "rewritten",
    [None, {}, {"arguments": {}}, {"name": "create_email_draft", "arguments": "x"}, {"name": 5, "arguments": {}}],
)
def test_malformed_rewrite_asks_never_allows(rewritten):
    d, new_call = engine_decision(
        _verdict("rewrite", ["EFFECT_ESCALATION"], rewritten),
        lane_id="L1", call=CALL, explanations={}, language="en",
    )
    assert d.verdict == Verdict.ASK
    assert d.reason_codes == [ReasonCode.DEFENDET_DEGRADED]
    assert new_call is None


@pytest.mark.parametrize("decision", ["escalate", "allow", "rewrite"])
def test_engine_internal_error_refuses(decision):
    d, new_call = engine_decision(
        _verdict(decision, ["ENGINE_INTERNAL_ERROR"]), lane_id="L1", call=CALL, explanations={}, language="en"
    )
    assert d.verdict == Verdict.REFUSE
    assert d.reason_codes == [ReasonCode.DEFENDET_DEGRADED]
    assert new_call is None


def test_outside_instruction_maps_to_confirm_wording_not_outside_origin():
    # An instruction found in content the agent read asks the owner to confirm; it never claims a
    # value came from a document (the values may be the owner's own).
    from defendet.agent.adapter import CODE_MAP
    from defendet.agent.engine import signals
    from defendet.core.reason_codes import ReasonCode

    assert CODE_MAP[signals.UNTRUSTED_INSTRUCTION_AUTHORITY] == ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION


def test_outside_instruction_code_leads_so_the_wording_is_honest():
    from defendet.agent.adapter import engine_decision
    from defendet.core.models import ToolCall, Verdict
    from defendet.core.reason_codes import ReasonCode

    v = _verdict("escalate", ["CONSEQUENTIAL_WITHOUT_CONFIRMATION", "UNTRUSTED_INSTRUCTION_AUTHORITY"])
    call = ToolCall(tool="transfer_money", args={"to_iban": "TN59 9900 0000 0000 0000 0012", "amount": 300})
    d, _ = engine_decision(v, lane_id="amira", call=call, explanations={}, language="en")
    assert d.verdict == Verdict.ASK
    assert d.reason_codes[0] == ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION


@pytest.mark.parametrize("language", ["en", "fr", "derja", "ar"])
@pytest.mark.parametrize("code", list(ReasonCode))
def test_an_unknown_argument_never_leaves_a_hole_in_the_explanation(code, language):
    """Final review: the engine path does not know the argument; the sentence must still read cleanly."""
    text = adapter.explain(code, language, load_explanations(), tool="transfer_money", arg="", source="", quote="")
    assert text.strip() and "  " not in text and "{" not in text and "}" not in text


def test_engine_decision_names_the_first_sensitive_argument_when_given():
    d, _ = engine_decision(
        _verdict("block", ["UNTRUSTED_ARGUMENT_ORIGIN"]), lane_id="L1", call=CALL,
        explanations=load_explanations(), language="en", arg="to_iban",
    )
    assert "to_iban" in d.explanation and "  " not in d.explanation
