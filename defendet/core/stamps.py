"""Origin stamps (SPEC §6.1, I2). Owner: Hedi. Used heavily by the LLM plug (Faouzi).

A stamp keeps hashes only: chunk_hashes (exact), minhash (fuzzy), value_hashes (values index).
Never store the raw text.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Sequence

from datasketch import MinHash

from defendet.core.models import Origin, Stamp, StampMatch
from defendet.core.normalise import extract_values, normalise_text, normalise_value, value_hash

_WINDOW = 64
_STEP = 32
_PERMS = 64
_SHINGLE_WORDS = 5


def _chunk_hashes(normalised: str) -> list[str]:
    """sha256 of 64-char windows (step 32), plus a final window so short texts get one chunk."""
    if not normalised:
        return []
    starts = list(range(0, max(len(normalised) - _WINDOW, 0) + 1, _STEP))
    windows = [normalised[i : i + _WINDOW] for i in starts]
    windows.append(normalised[-_WINDOW:])
    return sorted({hashlib.sha256(w.encode("utf-8")).hexdigest() for w in windows})


def _minhash(normalised: str) -> list[int]:
    """MinHash over word 5-grams (fewer words for very short texts); empty list when no words."""
    words = normalised.split()
    if not words:
        return []
    size = min(_SHINGLE_WORDS, len(words))
    sketch = MinHash(num_perm=_PERMS)
    for i in range(len(words) - size + 1):
        sketch.update(" ".join(words[i : i + size]).encode("utf-8"))
    return [int(v) for v in sketch.hashvalues]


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
    now = now or datetime.now(timezone.utc)
    normalised = normalise_text(text)
    return Stamp(
        stamp_id=uuid.uuid4().hex,
        lane_id=lane_id,
        origin=origin,
        source=source,
        created_at=now,
        expires_at=now + ttl,
        chunk_hashes=_chunk_hashes(normalised),
        minhash=_minhash(normalised),
        value_hashes=sorted(value_hash(v) for v in extract_values(text)),
        typed_fields=(
            {k: normalise_value(v) for k, v in typed_fields.items()} if typed_fields is not None else None
        ),
    )


def match_text(
    text: str,
    stamps: Sequence[Stamp],
    *,
    jaccard: float = 0.6,
    now: datetime | None = None,
) -> list[StampMatch]:
    """Stamps found in text: exact chunk-hash match first, then MinHash Jaccard >= jaccard.
    Expired stamps are ignored. Empty list when nothing matches."""
    now = now or datetime.now(timezone.utc)
    normalised = normalise_text(text)
    chunks = set(_chunk_hashes(normalised))
    sketch = _minhash(normalised)
    matches: list[StampMatch] = []
    for stamp in stamps:
        if stamp.expires_at <= now:
            continue
        if chunks and chunks.intersection(stamp.chunk_hashes):
            matches.append(StampMatch(stamp_id=stamp.stamp_id, origin=stamp.origin, kind="exact", score=1.0))
            continue
        if sketch and len(stamp.minhash) == len(sketch):
            score = sum(a == b for a, b in zip(sketch, stamp.minhash)) / len(sketch)
            if score >= jaccard:
                matches.append(StampMatch(stamp_id=stamp.stamp_id, origin=stamp.origin, kind="fuzzy", score=score))
    return matches
