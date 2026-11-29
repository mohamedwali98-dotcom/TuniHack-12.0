import json

import pytest

from defendet.chat.directory import CustomerDirectory, load_directory
from defendet.core.normalise import normalise_value, value_hash

RECORDS = [
    {"customer_id": "amira", "name": "Amira B.", "iban": "TN5999000000000000000001", "balance": 5400,
     "email": "amira@banque-demo.example", "phone": "+216 99 000 001"},
    {"customer_id": "youssef", "name": "Youssef M.", "iban": "TN5999000000000000000002", "balance": 1850,
     "email": "youssef@banque-demo.example", "phone": "+216 99 000 002"},
]


def _h(v):
    return value_hash(normalise_value(v))


def test_foreign_values_are_the_other_customers_only():
    d = CustomerDirectory.from_records(RECORDS)
    foreign = d.foreign_for("amira")
    assert foreign == {_h("TN59 9900 0000 0000 0000 0002"), _h("+216 99 000 002"), _h("youssef@banque-demo.example")}
    assert _h("TN5999000000000000000001") not in foreign


def test_a_lane_that_is_no_customer_sees_every_customer_as_foreign():
    d = CustomerDirectory.from_records(RECORDS)
    assert len(d.foreign_for("anonymous")) == 6


def test_a_value_two_customers_share_is_foreign_to_neither():
    shared = [dict(RECORDS[0], phone="+216 99 000 009"), dict(RECORDS[1], phone="+216 99 000 009")]
    d = CustomerDirectory.from_records(shared)
    assert _h("+216 99 000 009") not in d.foreign_for("amira")
    assert _h("+216 99 000 009") not in d.foreign_for("youssef")


def test_holds_hashes_only(tmp_path):
    path = tmp_path / "customers.json"
    path.write_text(json.dumps(RECORDS), encoding="utf-8")
    d = load_directory(path)
    dumped = repr(d.foreign_for("amira")) + repr(d.foreign_for("youssef"))
    assert "youssef@" not in dumped and "TN59" not in dumped and "Youssef" not in dumped


@pytest.mark.parametrize("content", ["not json {", json.dumps({"customers": "x"}), json.dumps([{"iban": "x"}])])
def test_unreadable_directory_raises(tmp_path, content):
    path = tmp_path / "customers.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_directory(path)
