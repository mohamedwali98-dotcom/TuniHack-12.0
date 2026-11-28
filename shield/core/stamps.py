"""Origin stamps (SPEC §6.1, I2). Owner: Hedi. Used heavily by the LLM plug (Faouzi).

A stamp keeps hashes only: chunk_hashes (exact), minhash (fuzzy), value_hashes (values index).
Never store the raw text.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Sequence

from shield.core.models import Origin, Stamp, StampMatch


def make_stamp(
    text: str,
    *,
    lane_id: str,
    origin: Origin,
    source: str,
    ttl: timedelta = timedelta(hours=72),
    typed_fields: dict[str, str] | None = None,
    now: datetime | None = None,
) -> Stamp:
    """Stamp text: normalise_text, sha256 of 64-char shingled chunks, MinHash(num_perm=64) of
    word 5-gram shingles, value_hash of every token from extract_values(text)."""
    raise NotImplementedError("Hedi")


def match_text(
    text: str,
    stamps: Sequence[Stamp],
    *,
    jaccard: float = 0.6,
    now: datetime | None = None,
) -> list[StampMatch]:
    """Stamps found in text: exact chunk-hash match first, then MinHash Jaccard >= jaccard.
    Expired stamps are ignored. Empty list when nothing matches."""
    raise NotImplementedError("Hedi")
