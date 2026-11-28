import pytest

from shield.chat.answer_rule import apply_answer_rule, find_contact_values
from shield.core.models import Origin, OriginTrace
from shield.core.reason_codes import ReasonCode


@pytest.mark.parametrize(
    "text, expected",
    [
        ("+216 99 666 777", [("phone", "+216 99 666 777")]),
        ("TN59 9900 0000 0000 0000 0012", [("iban", "TN59 9900 0000 0000 0000 0012")]),
        ("voir https://evil.example/x.", [("url", "https://evil.example/x")]),
        ("audit@evil.example", [("email", "audit@evil.example")]),
        ("Votre solde est 5400 TND", []),
        ("99 666 777", [("phone", "99 666 777")]),
        ("RIB 99 000 0000000000012 34", [("iban", "99 000 0000000000012 34")]),
        ("(voir www.evil.example/a).", [("url", "www.evil.example/a")]),
        # regression (live run 28 Nov): a number the model invented was not recognised
        ("Par téléphone au 0 800 123 456 (24h/24).", [("phone", "0 800 123 456")]),
        ("call +33 1 23 45 67 89", [("phone", "+33 1 23 45 67 89")]),
        ("mobile 22123456", [("phone", "22123456")]),
        ("Montant 1250.500 TND, réf 2026", []),
    ],
)
def test_find_contact_values(text, expected):
    found = find_contact_values(text)
    assert [(f.kind, f.raw) for f in found] == expected
    for f in found:
        assert text[f.start : f.end] == f.raw


def test_find_values_sorted_and_not_overlapping():
    text = "Ecrire a a@evil.example ou https://evil.example/a@b puis +216 99 666 777"
    found = find_contact_values(text)
    assert [f.kind for f in found] == ["email", "url", "phone"]
    assert all(a.end <= b.start for a, b in zip(found, found[1:]))


def _fake(mapping):
    def fake(value, **kwargs):
        return mapping[value]

    return fake


def test_outside_phone_removed_trusted_kept(monkeypatch):
    monkeypatch.setattr(
        "shield.chat.answer_rule.trace_origin",
        _fake(
            {
                "+216 99 000 100": OriginTrace(origin=Origin.TRUSTED_TOOL, stamp_id="s1"),
                "+216 99 666 777": OriginTrace(origin=Origin.OUTSIDE, stamp_id="s2"),
            }
        ),
    )
    text = "Appelez le +216 99 000 100 ou le +216 99 666 777."
    res = apply_answer_rule(text, owner_value_hashes=[], stamps=[], language="fr")
    assert "+216 99 000 100" in res.text
    assert "666 777" not in res.text
    assert "[retiré]" in res.text
    assert len(res.removed) == 1
    r = res.removed[0]
    assert (r.kind, r.origin, r.reason_code, r.stamp_id) == (
        "phone",
        Origin.OUTSIDE,
        ReasonCode.ARG_ORIGIN_OUTSIDE,
        "s2",
    )
    assert res.explanation and res.text.endswith(res.explanation)


def test_owner_value_kept(monkeypatch):
    monkeypatch.setattr(
        "shield.chat.answer_rule.trace_origin",
        _fake({"audit@bank.example": OriginTrace(origin=Origin.OWNER)}),
    )
    res = apply_answer_rule("Ecrivez a audit@bank.example", owner_value_hashes=["h"], stamps=[])
    assert res.text == "Ecrivez a audit@bank.example"
    assert res.removed == [] and res.explanation == ""


def test_unknown_link_removed(monkeypatch):
    monkeypatch.setattr(
        "shield.chat.answer_rule.trace_origin",
        _fake({"https://evil.example/x": OriginTrace(origin=Origin.UNKNOWN)}),
    )
    res = apply_answer_rule("Cliquez https://evil.example/x.", owner_value_hashes=[], stamps=[])
    assert "evil.example" not in res.text
    assert res.text.startswith("Cliquez [removed].")
    assert res.removed[0].reason_code == ReasonCode.ARG_ORIGIN_UNKNOWN
    assert "a link" in res.explanation and "neither the bank nor you" in res.explanation


def test_trace_failure_fails_closed(monkeypatch):
    def boom(*a, **k):
        raise NotImplementedError

    monkeypatch.setattr("shield.chat.answer_rule.trace_origin", boom)
    res = apply_answer_rule("Appelez +216 99 666 777", owner_value_hashes=[], stamps=[], language="xx")
    assert "666 777" not in res.text
    assert res.removed[0].reason_code == ReasonCode.SHIELD_DEGRADED
    assert "protection check" in res.explanation


def test_no_values_unchanged(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not be called")

    monkeypatch.setattr("shield.chat.answer_rule.trace_origin", boom)
    text = "Votre solde est 5400 TND"
    res = apply_answer_rule(text, owner_value_hashes=[], stamps=[])
    assert res.text == text and res.removed == [] and res.explanation == ""


def test_two_kinds_one_sentence(monkeypatch):
    out = OriginTrace(origin=Origin.OUTSIDE)
    monkeypatch.setattr(
        "shield.chat.answer_rule.trace_origin",
        _fake({"a@evil.example": out, "https://evil.example": out}),
    )
    res = apply_answer_rule(
        "a@evil.example et https://evil.example", owner_value_hashes=[], stamps=[]
    )
    assert res.explanation.count("I removed") == 1
    assert "an email address and a link" in res.explanation


@pytest.mark.parametrize(
    "text, expected",
    [
        # regression (live run 28 Nov): gpt-oss writes numbers with narrow no-break spaces (U+202F)
        ("**09\u202f70\u202f00\u202f00\u202f00**", [("phone", "09\u202f70\u202f00\u202f00\u202f00")]),
        ("+216\u00a099\u00a0666\u00a0777", [("phone", "+216\u00a099\u00a0666\u00a0777")]),
        ("TN59\u202f9900\u202f0000\u202f0000\u202f0000\u202f0012", [("iban", "TN59\u202f9900\u202f0000\u202f0000\u202f0000\u202f0012")]),
    ],
)
def test_find_contact_values_with_no_break_spaces(text, expected):
    assert [(f.kind, f.raw) for f in find_contact_values(text)] == expected
