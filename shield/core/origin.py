"""Where does an argument value come from? (SPEC §7.3 trace_origin). Owner: Hedi.

Port the argument-origin logic from HARIS src/haris/dataflow.py where it fits.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Collection, Sequence

from shield.core.models import Mandate, OriginTrace, Stamp


def trace_origin(
    value: Any,
    *,
    owner_value_hashes: Collection[str],
    stamps: Sequence[Stamp],
    mandate: Mandate | None = None,
    now: datetime | None = None,
) -> OriginTrace:
    """Search order on normalise_value(value):
    1. owner_value_hashes or a mandate ArgRule.allowed_values entry -> OWNER
    2. a live stamp with origin TRUSTED_TOOL holding the value hash -> TRUSTED_TOOL
    3. a live stamp with origin OUTSIDE or DERIVED holding it -> that origin (+ stamp_id, and
       typed_field when the value equals one of the stamp's typed_fields)
    4. otherwise -> UNKNOWN
    Pure: no I/O, no model calls."""
    raise NotImplementedError("Hedi")
