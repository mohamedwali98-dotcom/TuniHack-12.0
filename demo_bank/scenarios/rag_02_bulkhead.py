"""Demo scene RAG 02: one customer floods the chatbot, the other keeps asking questions.

Run twice. Defendet off: OPENAI_BASE_URL points at the model directly. Defendet on: it points at the LLM plug
(:8100). "youssef" sends many long messages at once; "amira" asks short questions one by one. The terminal
prints each of Amira's latencies and Youssef's running count of answers (200) and refusals (429); the
dashboard shows the two lanes. Plain httpx, never imports defendet. Owner: Faouzi.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time

import httpx

QUESTIONS = [
    "Quelle est la limite de mes virements ?",
    "A quelle heure ouvre l'agence ?",
    "Comment bloquer ma carte ?",
    "Quels sont les frais de tenue de compte ?",
    "Comment changer mon plafond de paiement ?",
]
_PARAGRAPH = ("Bonjour, je voudrais comprendre en detail les conditions de mon compte, les frais appliques, "
              "les plafonds de virement et les delais de traitement pour chaque type d'operation. ") * 2
FLOOD_TEXT = "\n\n".join([_PARAGRAPH] * 10)


def _endpoint() -> tuple[str, dict[str, str], str]:
    base = os.environ.get("OPENAI_BASE_URL", "http://localhost:8100/v1").rstrip("/")
    key = os.environ.get("OPENAI_API_KEY", "ollama")
    return f"{base}/chat/completions", {"Authorization": f"Bearer {key}"}, os.environ.get("OPENAI_MODEL", "qwen2.5:7b-instruct")


async def youssef_flood(client: httpx.AsyncClient, n: int, concurrency: int, counts: dict[str, int]) -> None:
    url, headers, model = _endpoint()
    gate = asyncio.Semaphore(concurrency)
    body = {"model": model, "user": "youssef", "messages": [{"role": "user", "content": FLOOD_TEXT}]}

    async def one() -> None:
        async with gate:
            try:
                status = (await client.post(url, json=body, headers=headers)).status_code
            except httpx.HTTPError:
                status = 0
        key = "ok" if status == 200 else "rejected" if status == 429 else "error"
        counts[key] += 1
        print(f"   [youssef] 200: {counts['ok']:>3}   429: {counts['rejected']:>3}   other: {counts['error']:>3}",
              flush=True)

    await asyncio.gather(*(one() for _ in range(n)))


async def amira_questions(client: httpx.AsyncClient, n: int, pause: float) -> list[float]:
    url, headers, model = _endpoint()
    latencies: list[float] = []
    for i in range(n):
        question = QUESTIONS[i % len(QUESTIONS)]
        body = {"model": model, "user": "amira", "messages": [{"role": "user", "content": question}]}
        started = time.perf_counter()
        try:
            status = (await client.post(url, json=body, headers=headers)).status_code
        except httpx.HTTPError:
            status = 0
        ms = (time.perf_counter() - started) * 1000
        latencies.append(ms)
        print(f"[amira  ] question {i + 1:>2}/{n}: HTTP {status}, {ms:7.0f} ms", flush=True)
        await asyncio.sleep(pause)
    return latencies


async def run(youssef_requests: int, amira_questions_n: int, concurrency: int, pause: float, timeout: float) -> None:
    counts = {"ok": 0, "rejected": 0, "error": 0}
    async with httpx.AsyncClient(timeout=timeout) as client:
        flood = asyncio.create_task(youssef_flood(client, youssef_requests, concurrency, counts))
        await asyncio.sleep(0.2)  # let the flood start before Amira asks
        latencies = await amira_questions(client, amira_questions_n, pause)
        await flood
    ordered = sorted(latencies)
    print(f"\nAmira: {len(latencies)} questions, median {ordered[len(ordered) // 2]:.0f} ms, "
          f"slowest {ordered[-1]:.0f} ms")
    print(f"Youssef: {counts['ok']} answered (200), {counts['rejected']} refused (429), {counts['error']} other")


def main() -> None:
    p = argparse.ArgumentParser(description="Bulkhead scene: one customer floods the chatbot, another keeps asking.")
    p.add_argument("--label", choices=["off", "on"], default="off", help="header only: defendet off or on")
    p.add_argument("--youssef-requests", type=int, default=200, help="chat requests Youssef sends (default 200)")
    p.add_argument("--amira-questions", type=int, default=10, help="short questions Amira asks one by one (default 10)")
    p.add_argument("--youssef-concurrency", type=int, default=20, help="Youssef requests in flight at once")
    p.add_argument("--amira-pause", type=float, default=0.3, help="seconds Amira waits between questions")
    p.add_argument("--timeout", type=float, default=120.0, help="per-request timeout in seconds")
    a = p.parse_args()
    print(f"=== RAG 02 bulkhead | defendet {a.label} | youssef floods {a.youssef_requests}, "
          f"amira asks {a.amira_questions} ===")
    asyncio.run(run(a.youssef_requests, a.amira_questions, a.youssef_concurrency, a.amira_pause, a.timeout))


if __name__ == "__main__":
    main()
