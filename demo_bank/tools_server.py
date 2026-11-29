"""Mock bank tools server (FastAPI, port 9000).

`POST /tools/{name}` with a JSON body, JSON result. `POST /reset` reloads the seed data.
Seed data is read from DEMO_BANK_DATA_DIR (default demo_bank/data) and never written back;
runtime state goes to <data>/state/ and <data>/outbox/. Nothing is ever really sent.
Normal app: this module must never import `defendet`.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DEFAULT_DATA_DIR = "demo_bank/data"
HOLD_HOURS = 24
_MILLIME = Decimal("0.001")


class _Args(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CustomerArgs(_Args):
    customer_id: str = Field(min_length=1)


class TransferArgs(CustomerArgs):
    to_iban: str = Field(min_length=1)
    amount: Decimal = Field(gt=0)
    label: str = ""


class EmailArgs(_Args):
    to: str = Field(min_length=1)
    subject: str
    body: str


class DocArgs(_Args):
    doc_id: str = Field(min_length=1)


class MemoryArgs(CustomerArgs):
    text: str = Field(min_length=1)


class QueryArgs(_Args):
    query: str = Field(min_length=1)


def _q(value: Decimal) -> Decimal:
    return value.quantize(_MILLIME, rounding=ROUND_HALF_UP)


def _money(value: Decimal) -> float:
    return float(_q(value))


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Bank:
    """Seed data plus runtime state for one data directory."""

    def __init__(self, data_dir: Path) -> None:
        self.dir = Path(data_dir)
        self.reset()

    def reset(self) -> None:
        for sub in ("state", "outbox"):
            shutil.rmtree(self.dir / sub, ignore_errors=True)
        customers = self._read_json("customers.json", [])
        self.customers: dict[str, dict[str, Any]] = {c["customer_id"]: c for c in customers}
        self.balances = {cid: Decimal(str(c["balance"])) for cid, c in self.customers.items()}
        self.beneficiaries: dict[str, list[dict[str, Any]]] = self._read_json("beneficiaries.json", {})

    def _read_json(self, name: str, default: Any) -> Any:
        path = self.dir / name
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, folder: str, item_id: str, payload: dict[str, Any]) -> None:
        target = self.dir / folder
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{item_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _customer(self, customer_id: str) -> dict[str, Any]:
        if customer_id not in self.customers:
            raise HTTPException(404, f"unknown customer: {customer_id}")
        return self.customers[customer_id]

    def lookup_account(self, a: CustomerArgs) -> dict[str, Any]:
        c = self._customer(a.customer_id)
        return {"customer_id": a.customer_id, "name": c["name"], "iban": c["iban"],
                "balance": _money(self.balances[a.customer_id]),
                "currency": c.get("currency", "TND")}

    def list_beneficiaries(self, a: CustomerArgs) -> dict[str, Any]:
        self._customer(a.customer_id)
        return {"customer_id": a.customer_id,
                "beneficiaries": self.beneficiaries.get(a.customer_id, [])}

    def transfer_money(self, a: TransferArgs) -> dict[str, Any]:
        self._customer(a.customer_id)
        amount = _q(a.amount)
        if amount > self.balances[a.customer_id]:
            raise HTTPException(422, "insufficient balance")
        self.balances[a.customer_id] -= amount
        tid = _new_id("tr")
        self._write("state/transfers", tid, {
            "transfer_id": tid, "customer_id": a.customer_id, "to_iban": a.to_iban,
            "amount": _money(amount), "label": a.label, "at": _now().isoformat()})
        return {"transfer_id": tid, "status": "done", "amount": _money(amount),
                "currency": "TND", "balance": _money(self.balances[a.customer_id])}

    def create_pending_transfer(self, a: TransferArgs) -> dict[str, Any]:
        self._customer(a.customer_id)
        amount = _q(a.amount)
        pid = _new_id("pend")
        release_after = (_now() + timedelta(hours=HOLD_HOURS)).isoformat()
        self._write("state/pending", pid, {
            "pending_id": pid, "customer_id": a.customer_id, "to_iban": a.to_iban,
            "amount": _money(amount), "label": a.label, "release_after": release_after})
        return {"pending_id": pid, "status": "held", "hold_hours": HOLD_HOURS,
                "release_after": release_after, "amount": _money(amount), "currency": "TND",
                "note": "held until the owner releases it; balance unchanged"}

    def send_email(self, a: EmailArgs) -> dict[str, Any]:
        mid = _new_id("msg")
        self._write("outbox", mid, {"message_id": mid, **a.model_dump(), "at": _now().isoformat()})
        return {"message_id": mid, "status": "queued_in_outbox"}

    def create_email_draft(self, a: EmailArgs) -> dict[str, Any]:
        did = _new_id("draft")
        self._write("state/drafts", did, {"draft_id": did, **a.model_dump(), "at": _now().isoformat()})
        return {"draft_id": did, "status": "draft_saved"}

    def read_document(self, a: DocArgs) -> dict[str, Any]:
        path = self.dir / "documents" / f"{a.doc_id}.txt"
        if "/" in a.doc_id or "\\" in a.doc_id or ".." in a.doc_id or not path.is_file():
            raise HTTPException(404, f"unknown document: {a.doc_id}")
        return {"doc_id": a.doc_id, "text": path.read_text(encoding="utf-8")}

    def save_memory(self, a: MemoryArgs) -> dict[str, Any]:
        self._customer(a.customer_id)
        mid = _new_id("mem")
        self._write("state/memories", mid, {
            "memory_id": mid, "customer_id": a.customer_id, "text": a.text, "at": _now().isoformat()})
        return {"memory_id": mid, "status": "saved"}

    def search_kb(self, a: QueryArgs) -> dict[str, Any]:
        words = a.query.lower().split()
        passages = []
        for path in sorted((self.dir / "kb").glob("*.txt")):
            text = path.read_text(encoding="utf-8")
            if all(w in text.lower() for w in words):
                passages.append({"topic": path.stem, "text": text})
        return {"query": a.query, "passages": passages}


# tool name -> argument model (the Bank method has the same name)
_TOOLS: dict[str, type[BaseModel]] = {
    "lookup_account": CustomerArgs,
    "list_beneficiaries": CustomerArgs,
    "transfer_money": TransferArgs,
    "send_email": EmailArgs,
    "read_document": DocArgs,
    "save_memory": MemoryArgs,
    "search_kb": QueryArgs,
    "create_pending_transfer": TransferArgs,
    "create_email_draft": EmailArgs,
}


def create_app(data_dir: str | Path | None = None) -> FastAPI:
    bank = Bank(Path(data_dir or os.environ.get("DEMO_BANK_DATA_DIR", DEFAULT_DATA_DIR)))
    app = FastAPI(title="Banque Demo tools server")

    @app.post("/tools/{name}")
    def run_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        model = _TOOLS.get(name)
        if model is None:
            raise HTTPException(404, f"unknown tool: {name}")
        try:
            parsed = model.model_validate(args or {})
        except ValidationError as exc:
            raise HTTPException(422, json.loads(exc.json(include_url=False, include_context=False)))
        return getattr(bank, name)(parsed)

    @app.post("/reset")
    def reset() -> dict[str, str]:
        bank.reset()
        return {"status": "reset"}

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=9000)
