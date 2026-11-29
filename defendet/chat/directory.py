"""Customer directory for the answer rule's confidentiality check (menu R3). Owner: Faouzi.

The answer rule decides by origin, so a trusted bank tool that returns another customer's record
would let that customer's IBAN, phone or email reach this lane's answer. The directory closes that
gap by ownership: the bank's system of record lists each customer's own contact values, held here
as value hashes only. A value owned by another customer, and not by this lane's customer, never
appears in this lane's answer, whatever its origin.

Input: a JSON list of records, each with `customer_id` (the lane id) and any other fields; every
contact value found in a string field (IBAN/RIB, phone, email, link) counts as that customer's.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from defendet.chat.answer_rule import find_contact_values
from defendet.core.normalise import normalise_value, value_hash


class CustomerDirectory:
    """Customer id -> hashes of that customer's own contact values. Never holds the values."""

    def __init__(self, owned: Mapping[str, frozenset[str]]) -> None:
        self._owned = dict(owned)
        self._all = frozenset().union(*self._owned.values()) if self._owned else frozenset()

    @classmethod
    def from_records(cls, records: Iterable[Mapping[str, Any]]) -> CustomerDirectory:
        owned: dict[str, set[str]] = {}
        for record in records:
            if not isinstance(record, Mapping) or not isinstance(record.get("customer_id"), str):
                raise ValueError("every directory record needs a customer_id")
            hashes = owned.setdefault(record["customer_id"], set())
            for key, field in record.items():
                if key != "customer_id" and isinstance(field, str):
                    hashes.update(value_hash(normalise_value(fv.raw)) for fv in find_contact_values(field))
        return cls({cid: frozenset(h) for cid, h in owned.items()})

    def foreign_for(self, lane_id: str) -> frozenset[str]:
        """Hashes this lane may not see: other customers' values minus this lane's own.
        A lane that is no customer (anonymous, API key) gets every customer's values."""
        return self._all - self._owned.get(lane_id, frozenset())


def load_directory(path: str | Path) -> CustomerDirectory:
    """Read the directory file. Raises ValueError when it is not a JSON list of customer records."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("the customer directory must be a JSON list of records")
    return CustomerDirectory.from_records(data)
