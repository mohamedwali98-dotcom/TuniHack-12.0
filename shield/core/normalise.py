"""Normalisation and value extraction for origin tracing (SPEC §7.3). Owner: Hedi.

Port from HARIS (Sentinel-solution): src/haris/encodings.py `normalize`, src/haris/secrets.py
`extract_tainted_values`, src/haris/dataflow.py `_recipients` / `_destinations`.
Only value_hash is implemented here; it fixes the hash format every stamp and lane uses.
"""

from __future__ import annotations

import hashlib
from typing import Any


def value_hash(normalised: str) -> str:
    """sha256 hex of an already-normalised value. Shared contract: stamps and lanes store these."""
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def strip_hidden(text: str) -> str:
    """Remove zero-width characters, HTML comments and invisible Unicode.

    Used only on the copy used for origin tracing, never on what the user sees (SPEC §4.2).
    """
    raise NotImplementedError("Hedi")


def normalise_text(text: str) -> str:
    """Text form used for chunk hashes and MinHash: strip_hidden, NFKC, casefold,
    Arabic-Indic digits to 0-9, whitespace collapsed to single spaces."""
    raise NotImplementedError("Hedi")


def normalise_value(value: Any) -> str:
    """One argument value to its comparable form.

    casefold; IBAN/RIB/phone without spaces, dashes or dots; Arabic-Indic digits to Latin;
    amounts to plain numbers per SPEC §7.3: "2.000 DT" -> "2000", "300 dinars" -> "300",
    300.0 -> "300".
    """
    raise NotImplementedError("Hedi")


def extract_values(text: str) -> set[str]:
    """Sensitive-looking tokens found in text, each already passed through normalise_value:
    IBAN (TN59...), 20-digit RIB, emails, phone numbers, amounts, URLs."""
    raise NotImplementedError("Hedi")
