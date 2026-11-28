"""Document rebuilder (SPEC 7.7, I9-light). Owner: Faouzi.

One outside document -> typed fields. No tools. A fooled rebuilder can only produce wrong data,
never an order; delegated values still need one owner confirmation.
"""

from __future__ import annotations

from shield.helpers.client import HelperClient

FIELDS = ("amount", "currency", "iban_or_rib", "beneficiary_name", "due_date", "summary_neutral")


async def rebuild_document(text: str, *, client: HelperClient) -> dict[str, str]:
    """Return exactly the keys in FIELDS ("" when absent). The caller stamps the document
    outside with these typed_fields."""
    raise NotImplementedError("Faouzi")
