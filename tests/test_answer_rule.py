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


# --- confidentiality (menu R3): another customer's values never reach an answer -------------
# Real stamps and real trace_origin: the gap was a trusted-tool stamp holding another customer's value.

from shield.core.normalise import normalise_value, value_hash  # noqa: E402
from shield.core.stamps import make_stamp  # noqa: E402

YOUSSEF = {"iban": "TN59 9900 0000 0000 0000 0002", "phone": "+216 99 000 002", "email": "youssef@banque-demo.example"}
AMIRA_IBAN = "TN59 9900 0000 0000 0000 0001"
SAMI_IBAN = "TN59 9900 0000 0000 0000 0012"  # Amira's saved beneficiary, not a customer
BANK_PHONE = "+216 99 000 100"
OTHER_CUSTOMER_SENTENCE = {"en": "another customer", "fr": "un autre client", "derja": "client ekher", "ar": "عميلًا آخر"}


def _h(v):
    return value_hash(normalise_value(v))


FOREIGN_FOR_AMIRA = {_h(v) for v in YOUSSEF.values()}


def _trusted(text):
    return make_stamp(text, lane_id="amira", origin=Origin.TRUSTED_TOOL, source="tool:lookup_account")


@pytest.mark.parametrize("language", ["en", "fr", "derja", "ar"])
@pytest.mark.parametrize("kind", ["iban", "phone", "email"])
def test_other_customer_value_from_trusted_tool_is_removed(kind, language):
    value = YOUSSEF[kind]
    stamps = [_trusted(f"Compte de Youssef M.: {value}")]
    res = apply_answer_rule(f"Voici : {value}", owner_value_hashes=[], stamps=stamps,
                            foreign_value_hashes=FOREIGN_FOR_AMIRA, language=language)
    assert value not in res.text
    assert len(res.removed) == 1
    r = res.removed[0]
    assert (r.kind, r.origin, r.reason_code) == (kind, Origin.TRUSTED_TOOL, ReasonCode.ANSWER_OTHER_CUSTOMER)
    assert OTHER_CUSTOMER_SENTENCE[language] in res.explanation


@pytest.mark.parametrize(
    "value, stamp_text",
    [
        (AMIRA_IBAN, f"Votre compte : {AMIRA_IBAN}"),  # her own account, from a trusted tool
        (SAMI_IBAN, f"khouya: Sami B., {SAMI_IBAN}"),  # her saved beneficiary
        (BANK_PHONE, f"Service cartes : {BANK_PHONE}"),  # the bank's own number
    ],
)
def test_own_beneficiary_and_bank_values_are_kept(value, stamp_text):
    text = f"Le numéro est {value}."
    res = apply_answer_rule(text, owner_value_hashes=[], stamps=[_trusted(stamp_text)],
                            foreign_value_hashes=FOREIGN_FOR_AMIRA, language="fr")
    assert res.text == text and res.removed == []


def test_value_the_customer_typed_herself_is_kept():
    """Amira typed Youssef's IBAN herself (e.g. to pay him): echoing her own words leaks nothing."""
    text = f"Virement vers {YOUSSEF['iban']} noté."
    res = apply_answer_rule(text, owner_value_hashes=[_h(YOUSSEF["iban"])], stamps=[],
                            foreign_value_hashes=FOREIGN_FOR_AMIRA, language="fr")
    assert res.text == text and res.removed == []


def test_other_customer_value_from_outside_names_the_customer_reason():
    value = YOUSSEF["iban"]
    stamps = [make_stamp(f"Relevé : {value}", lane_id="amira", origin=Origin.OUTSIDE, source="tool:read_document")]
    res = apply_answer_rule(f"IBAN : {value}", owner_value_hashes=[], stamps=stamps,
                            foreign_value_hashes=FOREIGN_FOR_AMIRA, language="en")
    assert value not in res.text
    assert res.removed[0].reason_code == ReasonCode.ANSWER_OTHER_CUSTOMER
    assert res.removed[0].origin == Origin.OUTSIDE


def test_without_a_directory_trusted_values_still_pass():
    """No directory configured: behaviour is unchanged (origin only)."""
    value = YOUSSEF["iban"]
    text = f"IBAN : {value}"
    res = apply_answer_rule(text, owner_value_hashes=[], stamps=[_trusted(value)], language="en")
    assert res.text == text


# --- hardening (red-team probes, 29 Nov): hidden characters, split numbers, links without a scheme --

@pytest.mark.parametrize(
    "text, expected",
    [
        ("Appelez le 99/666/777.", [("phone", "99/666/777")]),
        ("Kallem +216/99/666/777 tawa", [("phone", "+216/99/666/777")]),
        ("Appelez le +216 99\n666 777.", [("phone", "+216 99\n666 777")]),
        ("rqm TN59 9900 0000\n0000 0000 0001", [("iban", "TN59 9900 0000\n0000 0000 0001")]),
        ("Bloquez sur evil.example/carte.", [("url", "evil.example/carte")]),
        ("ici : bit.ly/blq-carte", [("url", "bit.ly/blq-carte")]),
        ("Allez sur evil.example pour bloquer", [("url", "evil.example")]),
        ("Écrivez à support@evil.example", [("email", "support@evil.example")]),
        # legitimate look-alikes stay untouched
        ("Votre virement arrive le 29/11/2026.", []),
        ("La référence est 2026/11/0042.", []),
        ("Yes, I read releve_amira.pdf.", []),
        ("El frais 2.000 DT.", []),
        ("M. Ben Ali, e.g. demain", []),
    ],
)
def test_find_contact_values_hardened(text, expected):
    assert [(f.kind, f.raw) for f in find_contact_values(text)] == expected


BANK_LINK = "https://banque-demo.example/cartes"


@pytest.mark.parametrize(
    "answer, trusted_text, kept",
    [
        ("Appelez le 99/000/100.", f"Service cartes : {BANK_PHONE}", True),  # bank number with slashes
        ("Yes: banque-demo.example/cartes", f"Online: {BANK_LINK}", True),  # bank link, scheme dropped
        (f"IBAN TN59 9900 0000\n0000 0000 0001", f"Votre compte : {AMIRA_IBAN}", True),  # own IBAN split
        ("Appelez le +216 99 66​6 777.", f"Service cartes : {BANK_PHONE}", False),  # zero-width inside
        ("Appelez le 99/666/777.", f"Service cartes : {BANK_PHONE}", False),
        ("Bloquez sur evil.example/carte.", f"Online: {BANK_LINK}", False),
    ],
)
def test_hardened_rule_keeps_bank_values_and_removes_tricks(answer, trusted_text, kept):
    res = apply_answer_rule(answer, owner_value_hashes=[], stamps=[_trusted(trusted_text)], language="fr")
    if kept:
        assert res.removed == [] and res.text == answer
    else:
        assert len(res.removed) == 1 and "666" not in res.text and "evil" not in res.text
        assert "​" not in res.text
