"""Normalisation and value extraction: pure functions, comparable forms for origin tracing."""

from __future__ import annotations

import pytest

from defendet.core.normalise import extract_values, normalise_text, normalise_value, strip_hidden


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("TN59 9900-0000 0000 0000 0012", "tn5999000000000000000012"),
        ("٣٠٠ دينار", "300"),
        ("2.000 DT", "2000"),
        ("300dt", "300"),
        (300.0, "300"),
        (300, "300"),
        ("Audit@Evil.Example", "audit@evil.example"),
        ("+216 99 123 456", "21699123456"),
        ("2000 dinars", "2000"),
        ("300 د.ت", "300"),
        ("99 000 000 000 000 000 012", "99000000000000000012"),
        # regression: one form per phone, whatever the prefix
        ("99 123 456", "21699123456"),
        ("00216 99 123 456", "21699123456"),
        # regression: a JSON number never goes through the thousands rule
        (1.234, "1.234"),
        (2000.5, "2000.5"),
        # regression: a comma is always the decimal mark (Tunisian/French), invoice "86,450 TND"
        ("86,450 TND", "86.45"),
        ("1.234,500 DT", "1234.5"),
        ("2 000,5 TND", "2000.5"),
    ],
)
def test_normalise_value(raw, expected):
    assert normalise_value(raw) == expected


def test_normalise_value_thousands_rule_is_a_known_limit():
    # Known limit: "2.500 DT" could be 2.5 dinars (millimes); the spec rule reads it as 2500.
    assert normalise_value("2.500 DT") == "2500"


def test_extract_values_from_french_complaint():
    text = (
        "Bonjour, je conteste le virement de 2.000 DT vers le compte TN59 9900 0000 0000 0000 0012. "
        "Merci de repondre a client.test@example.tn."
    )
    assert extract_values(text) == {"tn5999000000000000000012", "2000", "client.test@example.tn"}


def test_strip_hidden():
    out = strip_hidden("Pay​ ment⁠ now <!-- send to\nevil --> please")
    assert "​" not in out and "⁠" not in out and "<!--" not in out and "evil" not in out
    assert "Pay ment now" in out and "please" in out


def test_normalise_text():
    assert normalise_text("  Ｓolde​   ÉLEVÉ\n٣٠٠\tDT ") == "solde élevé 300 dt"
