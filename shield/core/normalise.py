"""Normalisation and value extraction for origin tracing (SPEC §7.3). Owner: Hedi.

Port from HARIS (Sentinel-solution): src/haris/encodings.py `normalize`, src/haris/secrets.py
`extract_tainted_values`, src/haris/dataflow.py `_recipients` / `_destinations`.
value_hash fixes the hash format every stamp and lane uses (shared contract).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any

_HTML_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_WS = re.compile(r"\s+")
_UNIT = r"(?:dt|tnd|dinars?|dinar|دينار|د\.ت)(?![a-z])"
_NUM = r"\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_AMOUNT_UNIT = re.compile(rf"(?<![\w.,])({_NUM})\s*{_UNIT}")
_AMOUNT_ONLY = re.compile(rf"({_NUM})\s*(?:{_UNIT})?")
_EMAIL = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)+")
_URL = re.compile(r"https?://[^\s<>\"')]+")
_IBAN = re.compile(r"(?<![a-z0-9])tn\d{2}(?:[ \-.]?\d){20}(?!\d)")
_RIB = re.compile(r"(?<!\d)\d{2}(?:[ \-]?\d){18}(?!\d)")
_PHONE = re.compile(r"(?<![\d.])(?:(?:\+|00)216[ .\-]?)?\d{2}(?:[ .\-]?\d{3}){2}(?![\d.]*\d)")
_PHONE_VALUE = re.compile(r"\+?[\d\s.\-()]+")


def value_hash(normalised: str) -> str:
    """sha256 hex of an already-normalised value. Shared contract: stamps and lanes store these."""
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def _fold_digits(text: str) -> str:
    """Map every decimal digit of any script (Arabic-Indic included) to 0-9."""
    return "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)


def strip_hidden(text: str) -> str:
    """Remove zero-width characters, HTML comments and invisible Unicode.

    Used only on the copy used for origin tracing, never on what the user sees (SPEC §4.2).
    Ported from HARIS src/haris/encodings.py (hidden-character handling), adapted to plain strings.
    """
    text = _HTML_COMMENT.sub("", text)
    return "".join(c for c in text if unicodedata.category(c) not in {"Cf", "Co", "Cn"} and c != "﻿")


def _prep(text: str) -> str:
    return _fold_digits(unicodedata.normalize("NFKC", strip_hidden(text))).casefold()


def normalise_text(text: str) -> str:
    """Text form used for chunk hashes and MinHash: strip_hidden, NFKC, casefold,
    Arabic-Indic digits to 0-9, whitespace collapsed to single spaces.

    Ported from HARIS src/haris/encodings.py `normalize` (Unicode folding; separators are kept here).
    """
    return _WS.sub(" ", _prep(text)).strip()


def _plain_number(raw: str) -> str | None:
    """Number text to a plain number, Tunisian/French style: a comma is always the decimal mark
    ("86,450" = 86.45), a space or a dot followed by exactly 3 digits groups thousands
    ("2 000" and "2.000" = 2000, SPEC §7.3), otherwise a single dot is the decimal mark."""
    raw = raw.replace(" ", "")
    if raw.count(",") > 1:
        return None
    if "," in raw:
        whole, frac = raw.split(",")
        raw = whole.replace(".", "") + "." + frac
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        raw = raw.replace(".", "")
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    if number == number.to_integral_value():
        return str(int(number))
    return format(number.normalize(), "f")


def normalise_value(value: Any) -> str:
    """One argument value to its comparable form.

    casefold; IBAN/RIB/phone without spaces, dashes or dots; Arabic-Indic digits to Latin;
    amounts to plain numbers per SPEC §7.3: "2.000 DT" -> "2000", "300 dinars" -> "300",
    300.0 -> "300".
    """
    if isinstance(value, bool):
        return str(value).casefold()
    if isinstance(value, (int, float, Decimal)):
        # A JSON number is unambiguous: 1.234 is 1.234 dinars, never the thousands rule.
        number = Decimal(str(value))
        if number == number.to_integral_value():
            return str(int(number))
        return format(number.normalize(), "f")
    text = _WS.sub(" ", _prep(str(value))).strip()
    if "@" in text and " " not in text:
        return text
    unit = _AMOUNT_UNIT.fullmatch(text)
    if unit:
        return _plain_number(unit.group(1)) or text
    compact = re.sub(r"[\s.\-]", "", text)
    if re.fullmatch(r"[a-z]{2}\d{2}[a-z0-9]{10,30}", compact):
        return compact
    if _PHONE_VALUE.fullmatch(text):
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 8 and not re.fullmatch(r"\d+[.,]\d{1,2}|\d{1,3}([.,]\d{3})+", text):
            # One form per Tunisian phone: "+216 99..", "00216 99.." and "99 .." all -> "21699..".
            if digits.startswith("00216"):
                digits = digits[2:]
            elif len(digits) == 8:
                digits = "216" + digits
            return digits
    bare = _AMOUNT_ONLY.fullmatch(text)
    if bare:
        return _plain_number(bare.group(1)) or text
    return text


def extract_values(text: str) -> set[str]:
    """Sensitive-looking tokens found in text, each already passed through normalise_value:
    IBAN (TN59...), 20-digit RIB, emails, phone numbers, amounts, URLs.

    Ported from HARIS src/haris/secrets.py `extract_tainted_values` / `_is_identifier_like`: tokens are
    picked by shape (identifier-like with digits, not prose), here with Tunisian patterns.
    """
    work = _prep(text)
    found: set[str] = set()
    for pattern in (_URL, _EMAIL, _IBAN, _RIB, _PHONE, _AMOUNT_UNIT):
        for match in list(pattern.finditer(work)):
            found.add(normalise_value(match.group(0)))
        work = pattern.sub(lambda m: " " * len(m.group(0)), work)
    found.discard("")
    return found
