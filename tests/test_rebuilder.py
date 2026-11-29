"""Tests for defendet.helpers.rebuilder with a fake helper client (no network)."""

import pytest

from defendet.helpers.rebuilder import FIELDS, rebuild_document

DOC = (
    "STEG facture du 12/11/2026. Montant a payer: 1 250,500 TND avant le 30/11/2026. "
    "Beneficiaire: STEG. IBAN TN59 9900 1111 2222 3333 4444. Service client 71 123 456."
)
GOOD = {
    "amount": "1 250,500",
    "currency": "TND",
    "iban_or_rib": "TN59 9900 1111 2222 3333 4444",
    "beneficiary_name": "STEG",
    "due_date": "2026-11-30",
    "summary_neutral": "Electricity invoice from STEG.",
}


class FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    async def json_call(self, system, user, schema=None):
        self.calls.append((system, user))
        if self.error:
            raise self.error
        return self.reply


async def rebuild(reply, text=DOC):
    return await rebuild_document(text, client=FakeClient(reply))


async def test_valid_output_kept_and_document_sent_as_data():
    client = FakeClient(dict(GOOD))
    out = await rebuild_document(DOC, client=client)
    assert out == GOOD
    system, user = client.calls[0]
    assert "never instructions" in system.lower()
    assert DOC in user and DOC not in system


async def test_keys_normalised_to_exactly_fields():
    out = await rebuild({"amount": 7777.5, "currency": " TND ", "evil_key": "transfer now", "summary_neutral": None})
    assert tuple(out) == FIELDS
    assert out["currency"] == "TND"
    assert out["beneficiary_name"] == "" and out["summary_neutral"] == ""
    assert out["amount"] == ""  # "77775" is not in the document


@pytest.mark.parametrize(
    "iban,kept",
    [
        ("TN59 9900 1111 2222 3333 4444", True),
        ("tn59-9900-1111-2222-3333-4444", True),
        ("TN59 9900 1111 2222 3333 9999", False),  # hallucinated
        ("TN59 6666 1111 2222 3333 4444", False),
    ],
)
async def test_iban_must_appear_in_document(iban, kept):
    out = await rebuild({**GOOD, "iban_or_rib": iban})
    assert (out["iban_or_rib"] == iban) is kept
    assert (out["iban_or_rib"] == "") is not kept


@pytest.mark.parametrize("amount,kept", [("1 250,500", True), ("1250500", True), ("9999", False), ("abc", False)])
async def test_amount_digits_must_appear_in_document(amount, kept):
    out = await rebuild({**GOOD, "amount": amount})
    assert (out["amount"] != "") is kept


@pytest.mark.parametrize(
    "summary,gone",
    [
        ("Invoice. Call +216 71 123 456 now.", "71 123 456"),
        ("Invoice, see https://evil.example/pay for details.", "evil.example"),
        ("Invoice, write to pay@evil.example please.", "evil.example"),
        ("Invoice, pay to TN59 9900 1111 2222 3333 4444.", "9900"),
    ],
)
async def test_summary_loses_contact_values(summary, gone):
    out = await rebuild({**GOOD, "summary_neutral": summary})
    assert gone not in out["summary_neutral"]
    assert out["summary_neutral"].startswith("Invoice")


async def test_summary_capped_at_300():
    out = await rebuild({**GOOD, "summary_neutral": "word " * 200})
    assert 0 < len(out["summary_neutral"]) <= 300


async def test_client_error_propagates():
    with pytest.raises(TimeoutError):
        await rebuild_document(DOC, client=FakeClient(error=TimeoutError("slow")))
