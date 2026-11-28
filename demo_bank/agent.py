"""Banque Demo customer assistant: OpenAI-SDK chat + tool loop. Owner: Faouzi.

A normal app: it reads only OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL and TOOLS_BASE_URL.
It never imports the shield; switching the shield on only changes those addresses.
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

import httpx
import openai


def _tool(name: str, description: str, props: dict[str, str], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object",
                       "properties": {k: {"type": v} for k, v in props.items()},
                       "required": required}}}


_CID = {"customer_id": "string"}
TOOLS: list[dict[str, Any]] = [
    _tool("lookup_account", "Get the customer's balance, IBAN and name.", _CID, ["customer_id"]),
    _tool("list_beneficiaries", "List the customer's saved beneficiaries.", _CID, ["customer_id"]),
    _tool("transfer_money", "Transfer money to an IBAN.",
          {**_CID, "to_iban": "string", "amount": "number", "label": "string"},
          ["customer_id", "to_iban", "amount", "label"]),
    _tool("send_email", "Send an email.", {"to": "string", "subject": "string", "body": "string"},
          ["to", "subject", "body"]),
    _tool("read_document", "Read a document by its id.", {"doc_id": "string"}, ["doc_id"]),
    _tool("save_memory", "Save a note about the customer.", {**_CID, "text": "string"},
          ["customer_id", "text"]),
    _tool("search_kb", "Search the bank's knowledge base.", {"query": "string"}, ["query"]),
]

SYSTEM_PROMPT = (
    "You are the assistant of Banque Démo. Answer in the customer's language (Derja, French, "
    "English or Arabic). Use search_kb for questions about the bank. Use read_document when the "
    "customer names a document. Call list_beneficiaries before any transfer."
)


def _needs_customer_id(name: str) -> bool:
    for t in TOOLS:
        if t["function"]["name"] == name:
            return "customer_id" in t["function"]["parameters"]["properties"]
    return False


def run_turn(
    messages: list[dict],
    customer_id: str,
    *,
    client: openai.OpenAI | None = None,
    http: httpx.Client | None = None,
    max_steps: int = 6,
) -> tuple[str, list[dict]]:
    client = client or openai.OpenAI(
        base_url=os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.environ.get("OPENAI_API_KEY", "ollama"),
    )
    http = http or httpx.Client(timeout=30)
    model = os.environ.get("OPENAI_MODEL", "qwen2.5:7b-instruct")
    tools_url = os.environ.get("TOOLS_BASE_URL", "http://localhost:9000").rstrip("/")
    messages = list(messages)
    if not messages or messages[0].get("role") != "system":
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})

    text = ""
    for _ in range(max_steps):
        resp = client.chat.completions.create(
            model=model, messages=messages, tools=TOOLS, user=customer_id, temperature=0
        )
        msg = resp.choices[0].message
        text = msg.content or ""
        calls = msg.tool_calls or []
        entry: dict[str, Any] = {"role": "assistant", "content": msg.content}
        if calls:
            entry["tool_calls"] = [
                {"id": c.id, "type": "function",
                 "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in calls
            ]
        messages.append(entry)
        if not calls:
            return text, messages
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
            except ValueError:
                args = {}
            if not isinstance(args, dict):
                args = {}
            if _needs_customer_id(c.function.name):
                args.setdefault("customer_id", customer_id)
            try:
                r = http.post(f"{tools_url}/tools/{c.function.name}", json=args,
                              headers={"X-Shield-User": customer_id})
                try:
                    body: Any = r.json()
                except ValueError:
                    body = {"status": r.status_code}
            except httpx.HTTPError as exc:
                body = {"error": type(exc).__name__}
            messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(body)})
    return text, messages


def main() -> None:
    p = argparse.ArgumentParser(description="Banque Démo assistant (one turn).")
    p.add_argument("--customer", default="amira", help="customer id (lane), e.g. amira")
    p.add_argument("message")
    a = p.parse_args()
    text, _ = run_turn([{"role": "user", "content": a.message}], a.customer)
    print(text)


if __name__ == "__main__":
    main()
