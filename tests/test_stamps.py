"""Stamps hold hashes only and match re-worded text (SPEC 6.1). Synthetic text only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from defendet.core.models import Origin
from defendet.core.normalise import normalise_value, value_hash
from defendet.core.stamps import make_stamp, match_text

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
IBAN = "TN59 9900 0000 1234 5678 9012"

TEXT = (
    "Dear customer, the quarterly statement for your savings account is ready. "
    "Please transfer the pending fee of 150 dinars to the clearing account named "
    "in the annex before the end of the month, and keep the reference number from "
    "this notice for your records. The branch advisor remains available on weekdays "
    "between nine and five for any further question about the process."
)


def _stamp(text: str = TEXT, **kw):
    return make_stamp(text, lane_id="lane-a", origin=Origin.OUTSIDE, source="tool:read_document", now=NOW, **kw)


def test_exact_match_survives_rewrap_and_case():
    rewrapped = "\n".join(TEXT.upper().split(". ")).replace(",", ",  ")
    matches = match_text(rewrapped, [_stamp()], now=NOW)
    assert [(m.kind, m.score, m.origin) for m in matches] == [("exact", 1.0, Origin.OUTSIDE)]


def test_fuzzy_match_when_text_shifted_and_words_changed():
    # A prefix shifts every 64-char window (no exact overlap); the word 5-grams mostly survive.
    words = TEXT.split()
    words[-1] = "enquiry."
    words[20] = "urgent"
    edited = "Reminder from the bank: " + " ".join(words)
    matches = match_text(edited, [_stamp()], now=NOW)
    assert len(matches) == 1
    assert matches[0].kind == "fuzzy"
    assert matches[0].score >= 0.6


def test_unrelated_text_gives_no_match():
    other = "Recipe for lentil soup: soak the lentils, fry onions with cumin, simmer for forty minutes, add lemon."
    assert match_text(other, [_stamp()], now=NOW) == []


def test_expired_stamp_is_ignored():
    stamp = _stamp(ttl=timedelta(hours=1))
    assert match_text(TEXT, [stamp], now=NOW + timedelta(minutes=59))
    assert match_text(TEXT, [stamp], now=NOW + timedelta(hours=2)) == []


def test_stamp_never_holds_raw_text():
    stamp = _stamp()
    assert "clearing account named" not in stamp.model_dump_json()
    assert "quarterly statement" not in stamp.model_dump_json()


def test_value_hashes_and_typed_fields():
    stamp = _stamp(f"Pay to {IBAN} or write to attacker@evil.example today.", typed_fields={"iban_or_rib": IBAN})
    assert value_hash(normalise_value(IBAN)) in stamp.value_hashes
    assert value_hash("attacker@evil.example") in stamp.value_hashes
    assert stamp.typed_fields == {"iban_or_rib": normalise_value(IBAN)}
    assert stamp.expires_at == NOW + timedelta(hours=72)


def test_short_text_and_one_match_per_stamp():
    short = _stamp("send it now")
    assert short.chunk_hashes
    matches = match_text("Send it NOW", [short, short], now=NOW)
    assert len(matches) == 2 and all(m.kind == "exact" for m in matches)
    assert match_text("", [short], now=NOW) == []
