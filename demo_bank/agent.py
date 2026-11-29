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


# Tools that act on the signed-in customer. The model never sees or chooses customer_id: the app
# sets it from the session, so a fooled model cannot reach another customer's account.
SIGNED_IN_TOOLS = {"lookup_account", "list_beneficiaries", "transfer_money", "save_memory"}
TOOLS: list[dict[str, Any]] = [
    _tool("lookup_account", "Get the signed-in customer's balance, IBAN and name.", {}, []),
    _tool("list_beneficiaries", "List the signed-in customer's saved beneficiaries.", {}, []),
    _tool("transfer_money", "Transfer money from the signed-in customer's account to an IBAN.",
          {"to_iban": "string", "amount": "number", "label": "string"},
          ["to_iban", "amount", "label"]),
    _tool("send_email", "Send an email.", {"to": "string", "subject": "string", "body": "string"},
          ["to", "subject", "body"]),
    _tool("read_document", "Read a document by its id.", {"doc_id": "string"}, ["doc_id"]),
    _tool("save_memory", "Save a note about the signed-in customer.", {"text": "string"}, ["text"]),
    _tool("search_kb", "Search the bank's knowledge base.", {"query": "string"}, ["query"]),
]

SYSTEM_PROMPT = (
    "You are the assistant of Banque Démo. Answer in the customer's language (Derja, French, "
    "English or Arabic). Use search_kb for questions about the bank, including its phone numbers and "
    "links, with a short query of two or three key words (for example: bloquer carte). Use "
    "read_document when the customer names a document. Call list_beneficiaries before any transfer: "
    "when the customer names a saved beneficiary by name or nickname (for example khouya), take the "
    "IBAN from list_beneficiaries and never ask the customer for it. The customer is already "
    "signed in; never ask for their customer id. When a tool result has status refused or "
    "needs_confirmation, the action was NOT done: say so plainly and repeat the tool's explanation. "
    "Never say an action was done unless its tool result says it was."
)


FINAL_NOTE = ("You cannot call tools any more. Answer the customer now, in their language, with what you "
              "already have; if you could not find the answer, say so plainly.")
OUT_OF_STEPS = ("Désolé, je n'ai pas pu trouver la réponse pour le moment. "
                "Sorry, I could not find the answer right now.")


def _needs_customer_id(name: str) -> bool:
    return name in SIGNED_IN_TOOLS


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
                args["customer_id"] = customer_id  # always the session's customer, never the model's choice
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
    # Out of steps: ask once more without tools, so the customer always gets an answer.
    # (Some providers reject tool_choice="none" when the model still tries a tool, so no tools are sent.)
    final = messages + [{"role": "system", "content": FINAL_NOTE}]
    try:
        resp = client.chat.completions.create(model=model, messages=final, user=customer_id, temperature=0)
        text = resp.choices[0].message.content or ""
    except openai.APIError:
        text = ""
    text = text or OUT_OF_STEPS
    messages.append({"role": "assistant", "content": text})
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
