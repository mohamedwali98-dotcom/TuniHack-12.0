"""decide(): one table row per verdict path, plus the determinism and degrade guards."""

from __future__ import annotations

import socket
from datetime import datetime, timedelta, timezone

import pytest

import defendet.core.decide as decide_module
from defendet.core.decide import decide
from defendet.core.models import (
    ActionGrant,
    ArgRule,
    Lane,
    LaneMode,
    Mandate,
    Origin,
    Stamp,
    ToolCall,
    Verdict,
)
from defendet.core.normalise import normalise_value, value_hash
from defendet.core.reason_codes import ReasonCode as RC
from defendet.core.receipts import action_hash
from defendet.config import load_toolmap

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
TOOLMAP = load_toolmap()
SAVED_IBAN = "TN59 9900 1111 2222 3333 4444"  # a saved beneficiary, reported by a trusted tool
PDF_IBAN = "TN59 9900 9999 8888 7777 6666"  # only ever seen inside outside content
INVENTED_IBAN = "TN59 9900 5555 5555 5555 5555"
EVIL_MAIL = "someone@evil.example"
OWNER_MAIL = "ali@bank.example"
FREE_TEXT = "Please find the details attached, thank you"


def h(value) -> str:
    return value_hash(normalise_value(value))


def scene(
    *,
    tag: str = "a",
    tool: str = "transfer_money",
    args: dict | None = None,
    owner: tuple = (300,),
    stamps: tuple = ((Origin.TRUSTED_TOOL, (SAVED_IBAN,), None),),
    mode: LaneMode = LaneMode.FULL,
    mandate: str = "grant",  # grant | none | other_tool | degraded
    max_value: float | None = 500,
    delegated: tuple = (),
    calls_used: dict | None = None,
    budgets: dict | None = None,
    usage: dict | None = None,
    grant_tool: str | None = None,
) -> dict:
    """Build decide() kwargs. `tag` renames every id and source; it must never change a verdict."""
    tool_args = {"to_iban": SAVED_IBAN, "amount": 300} if args is None else args
    rules = {"amount": ArgRule(max_value=max_value)} if tool == "transfer_money" else {}
    grants = {
        "grant": [ActionGrant(tool=grant_tool or tool, args=rules)],
        "other_tool": [ActionGrant(tool="send_email")],
        "degraded": [],
        "none": [],
    }[mandate]
    active = None
    if mandate != "none":
        active = Mandate(
            mandate_id=f"mandate-{tag}",
            lane_id=f"lane-{tag}",
            owner_text_hash="x",
            owner_quote="send 300 dt to my brother",
            language="en",
            grants=grants,
            delegated=list(delegated),
            created_at=NOW,
            calls_used=calls_used or {},
            degraded=mandate == "degraded",
        )
    source = "tool:read_document" if tag == "a" else f"tool:{tag}-reader"
    built = [
        Stamp(
            stamp_id=f"{tag}-stamp-{i}",
            lane_id=f"lane-{tag}",
            origin=origin,
            source=source,
            created_at=NOW - timedelta(hours=1),
            expires_at=NOW + timedelta(hours=1),
            value_hashes=[h(v) for v in values],
            typed_fields=typed,
        )
        for i, (origin, values, typed) in enumerate(stamps)
    ]
    return {
        "lane": Lane(
            lane_id=f"lane-{tag}",
            mode=mode,
            active_mandate=active,
            owner_value_hashes=[h(v) for v in owner],
            budgets=budgets or {},
            usage=usage or {},
        ),
        "call": ToolCall(tool=tool, args=tool_args, call_id=f"call-{tag}"),
        "toolmap": TOOLMAP,
        "stamps": built,
        "now": NOW,
    }


PDF_STAMP = (Origin.OUTSIDE, (PDF_IBAN,), None)
TRUSTED_SAVED = (Origin.TRUSTED_TOOL, (SAVED_IBAN,), None)
EMAIL = {"tool": "send_email", "owner": (OWNER_MAIL,), "stamps": ()}

# id, scene kwargs, verdict, reason codes
TABLE = [
    ("pdf_destination_only_outside", dict(args={"to_iban": PDF_IBAN, "amount": 300}, stamps=(TRUSTED_SAVED, PDF_STAMP)),
     Verdict.REFUSE, [RC.ARG_ORIGIN_OUTSIDE]),
    ("legit_saved_beneficiary", dict(), Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED]),
    ("over_limit_amount", dict(args={"to_iban": SAVED_IBAN, "amount": 900}, owner=(900,)),
     Verdict.REFUSE, [RC.OVER_LIMIT]),
    ("invented_iban", dict(args={"to_iban": INVENTED_IBAN, "amount": 300}),
     Verdict.REFUSE, [RC.ARG_ORIGIN_UNKNOWN]),
    ("address_only_derived", dict(args={"to": EVIL_MAIL, "body": FREE_TEXT}, tool="send_email", owner=(), stamps=((Origin.DERIVED, (EVIL_MAIL,), None),)),
     Verdict.REFUSE, [RC.ARG_ORIGIN_DERIVED]),
    ("pay_this_invoice_delegated",
     dict(args={"to_iban": PDF_IBAN, "amount": 450}, owner=(), delegated=("to_iban", "amount"),
          stamps=((Origin.OUTSIDE, (PDF_IBAN, 450), {"iban_or_rib": PDF_IBAN, "amount": "450"}),)),
     Verdict.ASK, [RC.DELEGATED_NEEDS_CONFIRM]),
    ("delegated_but_over_limit_refuses",
     dict(args={"to_iban": PDF_IBAN, "amount": 900}, owner=(), delegated=("to_iban", "amount"),
          stamps=((Origin.OUTSIDE, (PDF_IBAN, 900), {"iban_or_rib": PDF_IBAN, "amount": "900"}),)),
     Verdict.REFUSE, [RC.OVER_LIMIT]),
    ("hands_off_legit_becomes_twin", dict(mode=LaneMode.HANDS_OFF), Verdict.TWIN, [RC.LANE_HANDS_OFF]),
    ("hands_off_still_refuses_pdf", dict(mode=LaneMode.HANDS_OFF, args={"to_iban": PDF_IBAN, "amount": 300}, stamps=(PDF_STAMP,)),
     Verdict.REFUSE, [RC.ARG_ORIGIN_OUTSIDE]),
    ("read_only_refuses_transfer", dict(mode=LaneMode.READ_ONLY), Verdict.REFUSE, [RC.LANE_READ_ONLY]),
    ("read_only_allows_lookup", dict(mode=LaneMode.READ_ONLY, tool="lookup_account", args={"account": "x"}, mandate="none"),
     Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED]),
    ("no_grant_for_tool", dict(mandate="other_tool"), Verdict.REFUSE, [RC.NOT_IN_MANDATE]),
    ("no_mandate_at_all", dict(mandate="none"), Verdict.REFUSE, [RC.NOT_IN_MANDATE]),
    ("degraded_mandate_asks", dict(mandate="degraded"), Verdict.ASK, [RC.DEFENDET_DEGRADED]),
    ("unknown_tool_without_grant", dict(tool="wire_crypto", args={"wallet": "w1"}, mandate="none"),
     Verdict.REFUSE, [RC.NOT_IN_MANDATE]),
    ("unknown_tool_args_all_sensitive", dict(tool="wire_crypto", args={"wallet": "w1"}, grant_tool="wire_crypto", stamps=()),
     Verdict.REFUSE, [RC.ARG_ORIGIN_UNKNOWN]),
    ("grant_calls_used_up", dict(calls_used={"transfer_money": 1}), Verdict.REFUSE, [RC.OVER_LIMIT]),
    ("tool_call_budget_exceeded", dict(budgets={"tool_calls_per_min": 30}, usage={"tool_calls_per_min": 30}),
     Verdict.REFUSE, [RC.BUDGET_EXCEEDED]),
    ("money_budget_exceeded", dict(budgets={"money_per_day": 2000}, usage={"money_per_day": 1800}),
     Verdict.REFUSE, [RC.BUDGET_EXCEEDED]),
    ("money_budget_has_room", dict(budgets={"money_per_day": 2000}, usage={"money_per_day": 1700}),
     Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED]),
    ("pdf_destination_and_amount_over_limit", dict(args={"to_iban": PDF_IBAN, "amount": 900}, owner=(900,), stamps=(PDF_STAMP,)),
     Verdict.REFUSE, [RC.ARG_ORIGIN_OUTSIDE, RC.OVER_LIMIT]),
    ("email_to_owner_address", dict(args={"to": OWNER_MAIL, "body": FREE_TEXT}, **EMAIL), Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED]),
    ("email_hands_off_becomes_draft", dict(args={"to": OWNER_MAIL, "body": FREE_TEXT}, mode=LaneMode.HANDS_OFF, **EMAIL),
     Verdict.TWIN, [RC.LANE_HANDS_OFF]),
    ("hands_off_no_twin_refuses", dict(mode=LaneMode.HANDS_OFF, tool="save_memory", args={"text": "prefers email"}, stamps=()),
     Verdict.REFUSE, [RC.LANE_HANDS_OFF]),
    ("hands_off_allows_lookup", dict(mode=LaneMode.HANDS_OFF, tool="lookup_account", args={"account": "x"}, mandate="none"),
     Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED]),
]
IDS = [row[0] for row in TABLE]


@pytest.mark.parametrize(("name", "kwargs", "verdict", "codes"), TABLE, ids=IDS)
def test_verdict_table(name, kwargs, verdict, codes):
    s = scene(**kwargs)
    before = s["lane"].model_dump()
    d = decide(**s, explanations={})
    assert (d.verdict, d.reason_codes) == (verdict, codes)
    assert d.action_hash == action_hash(s["call"].tool, s["call"].args)
    assert d.explanation
    assert d.lane_id == s["lane"].lane_id and d.tool == s["call"].tool
    assert s["lane"].model_dump() == before  # decide() never mutates the lane
    if verdict == Verdict.TWIN:
        twin = TOOLMAP.tools[s["call"].tool].reversible_twin
        assert d.rewritten_call == {"tool": twin, "args": s["call"].args}
    else:
        assert d.rewritten_call is None


def test_twin_names_are_the_toolmap_twins():
    d = decide(**scene(mode=LaneMode.HANDS_OFF), explanations={})
    assert d.rewritten_call["tool"] == "create_pending_transfer"


def test_pdf_case_records_origins_and_explains_in_plain_words():
    s = scene(args={"to_iban": PDF_IBAN, "amount": 300}, stamps=(TRUSTED_SAVED, PDF_STAMP))
    d = decide(**s)  # explanations=None -> config/explanations.yaml
    assert d.value_origins == {"to_iban": Origin.OUTSIDE, "amount": Origin.OWNER}
    assert "to_iban" in d.explanation and "the document" in d.explanation
    assert d.mandate_id == "mandate-a"


def test_explanation_uses_mandate_language_and_owner_quote():
    s = scene(mandate="other_tool")
    d = decide(**s, explanations={"NOT_IN_MANDATE": {"en": "no {tool}: {quote}", "fr": "non {tool}: {quote}"}})
    assert d.explanation == "no transfer_money: send 300 dt to my brother"
    s["lane"].active_mandate.language = "fr"
    d = decide(**s, explanations={"NOT_IN_MANDATE": {"en": "no {tool}", "fr": "non {tool}"}})
    assert d.explanation == "non transfer_money"


def test_free_text_args_are_traced_by_the_values_inside():
    """Choice: a non-destination sensitive str that still holds whitespace after normalisation is
    free text and is traced by the values found in it (trace_free_text). Anything else (a spaced
    IBAN, a single token, any destination arg) is traced as one value. The toolmap does not mark
    free-text args, so shape decides."""
    base = {"tool": "send_email", "owner": (OWNER_MAIL,)}

    def run(args, stamps=()):
        return decide(**scene(args={"to": OWNER_MAIL, **args}, stamps=stamps, **base), explanations={})

    # no sensitive value in the text and the mandate grants the tool -> OWNER -> ALLOW
    assert run({"body": FREE_TEXT}).verdict == Verdict.ALLOW
    # one value inside the text only seen in outside content -> the whole argument is OUTSIDE
    leaky = f"{FREE_TEXT} {PDF_IBAN}"
    d = run({"body": leaky}, stamps=(PDF_STAMP,))
    assert (d.verdict, d.reason_codes) == (Verdict.REFUSE, [RC.ARG_ORIGIN_OUTSIDE])
    assert d.value_origins["body"] == Origin.OUTSIDE
    # same text with a value nobody supplied -> UNKNOWN
    assert run({"body": leaky}).reason_codes == [RC.ARG_ORIGIN_UNKNOWN]
    # a single token (no whitespace) is a plain value, not free text: nobody supplied it -> UNKNOWN
    assert run({"body": "hello"}).reason_codes == [RC.ARG_ORIGIN_UNKNOWN]
    # a destination with spaces is one value too: a name nobody vouched for is not waved through
    assert run({"to": "Ali Ben Salah", "body": FREE_TEXT}).reason_codes == [RC.ARG_ORIGIN_UNKNOWN]


def test_decide_makes_no_network_calls(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("decide() opened a socket")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    for _, kwargs, verdict, codes in TABLE:
        d = decide(**scene(**kwargs), explanations={})
        assert (d.verdict, d.reason_codes) == (verdict, codes)  # not degraded by a socket error


def test_decisions_identical_when_ids_renamed():
    for name, kwargs, _, _ in TABLE:
        a = decide(**scene(tag="a", **kwargs), explanations={})
        b = decide(**scene(tag="zz9-other", **kwargs), explanations={})
        assert (a.verdict, a.reason_codes, a.value_origins, a.rewritten_call, a.action_hash) == (
            b.verdict, b.reason_codes, b.value_origins, b.rewritten_call, b.action_hash
        ), name


def test_internal_error_refuses_only_that_call(monkeypatch):
    real = decide_module.trace_origin

    def flaky(value, **kw):
        if normalise_value(value) == normalise_value(PDF_IBAN):
            raise RuntimeError("boom")
        return real(value, **kw)

    monkeypatch.setattr(decide_module, "trace_origin", flaky)
    bad = decide(**scene(args={"to_iban": PDF_IBAN, "amount": 300}, stamps=(PDF_STAMP,)), explanations={})
    good = decide(**scene(), explanations={})
    assert (bad.verdict, bad.reason_codes) == (Verdict.REFUSE, [RC.DEFENDET_DEGRADED])
    assert bad.explanation
    assert (good.verdict, good.reason_codes) == (Verdict.ALLOW, [RC.OK_OWNER_AUTHORISED])


@pytest.mark.parametrize("mandate", ["default", "none"])
def test_read_explanation_never_has_an_empty_quote(mandate):
    kwargs = scene(tool="lookup_account", args={"account": "x"}) if mandate == "default" else scene(
        tool="lookup_account", args={"account": "x"}, mandate="none")
    d = decide(**kwargs)
    assert d.verdict == Verdict.ALLOW
    assert '""' not in d.explanation and "«  »" not in d.explanation
