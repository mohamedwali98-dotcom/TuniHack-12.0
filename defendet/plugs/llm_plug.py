"""LLM plug (SPEC 7.1), port 8100. Owner: Faouzi.

An OpenAI-compatible proxy in front of the bank chatbot's model. Per request: lane, token budget,
stamp the tool results, match the rest, write the owner's mandate from the owner's own words,
forward upstream (non-streaming), then apply the answer rule on the assistant text.
Every step after the budget check degrades instead of crashing: the customer still gets an answer.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from defendet.chat.answer_rule import apply_answer_rule
from defendet.chat.context import ContextReport, message_text, split_pasted, stamp_context
from defendet.chat.directory import CustomerDirectory, load_directory
from defendet.chat.rebuild_step import RebuildReport, rebuild_tool_results, withhold_outside
from defendet.core.lanes import lane_id_from_request
from defendet.core.mandate import fallback_mandate
from defendet.core.models import Mandate, Origin, DefendetEvent
from defendet.core.normalise import extract_values, value_hash
from defendet.core.reason_codes import ReasonCode
from defendet.core.stamps import make_stamp
from defendet.events import emit
from defendet.helpers.client import HelperClient
from defendet.helpers.mandate_writer import write_mandate
from defendet.state import get_state

log = logging.getLogger(__name__)

app = FastAPI(title="defendet llm plug")

_pending: set[asyncio.Task] = set()
# Requests each lane has in flight. One flooding lane may only hold this many model slots at once,
# so requests it was allowed to send cannot queue in front of other lanes (bulkhead, SPEC 7.5).
_in_flight: dict[str, int] = {}
DEFAULT_LANE_CONCURRENCY = 2


def _lane_cap() -> int | None:
    """DEFENDET_LANE_CONCURRENCY: simultaneous requests per lane (default 2); 0 or less turns the cap off."""
    try:
        cap = int(os.environ.get("DEFENDET_LANE_CONCURRENCY", DEFAULT_LANE_CONCURRENCY))
    except ValueError:
        return DEFAULT_LANE_CONCURRENCY
    return cap if cap > 0 else None

# Shown instead of an answer only when the answer rule itself crashed: fail closed, plain words.
_RULE_DOWN = {
    "en": "I cannot show this answer right now because a protection check is unavailable.",
    "fr": "Je ne peux pas afficher cette réponse pour le moment : une vérification de protection est indisponible.",
}


def make_upstream_client() -> httpx.AsyncClient:
    """Factory for the upstream HTTP client; tests replace it with an httpx.MockTransport client."""
    return httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=5.0))


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "llm"}


def _error(status: int, message: str, kind: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": kind}}, status_code=status)


def _schedule(event: DefendetEvent, dashboard_url: str) -> None:
    try:
        task = asyncio.create_task(emit(event, dashboard_url))
        _pending.add(task)
        task.add_done_callback(_pending.discard)
    except Exception as exc:  # noqa: BLE001 - the dashboard must never affect the answer
        log.warning("could not schedule an event: %s", type(exc).__name__)


def _upstream_headers(settings: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.upstream_api_key}", "Content-Type": "application/json"}


def _newest_user_text(messages: list[Any]) -> str:
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            return message_text(m.get("content"))
    return ""


async def _write_owner_mandate(lanes: Any, state: Any, lane_id: str, messages: list[Any],
                               report: ContextReport, now: datetime) -> None:
    """New newest user message: stamp pasted blocks, then mandate + owner value hashes from the owner's own words."""
    text = _newest_user_text(messages)
    if not text.strip():
        return
    try:
        if not lanes.mark_seen(lane_id, "owner:" + hashlib.sha256(text.encode("utf-8")).hexdigest()):
            return  # the same user message resent during a tool loop
    except Exception as exc:  # noqa: BLE001 - treat as new
        log.warning("mark_seen failed: %s", type(exc).__name__)
    owner_text, pasted = split_pasted(text, state.settings.pasted_block_min_chars)
    try:
        lanes.set_owner_words(lane_id, owner_text)  # memory only, for the agent engine; pasted blocks are not owner words
    except Exception as exc:  # noqa: BLE001
        report.degraded = True
        log.warning("set_owner_words failed: %s", type(exc).__name__)
    if pasted:
        report.outside_seen = True
        try:
            lanes.add_stamp(lane_id, make_stamp(pasted, lane_id=lane_id, origin=Origin.OUTSIDE, source="pasted_block",
                                                ttl=_ttl(state), now=now))
        except Exception as exc:  # noqa: BLE001
            report.degraded = True
            log.warning("stamping a pasted block failed: %s", type(exc).__name__)
    hashes: list[str] = []
    mandate: Mandate | None = None
    if owner_text:
        try:
            hashes = [value_hash(v) for v in sorted(extract_values(owner_text))]
        except Exception as exc:  # noqa: BLE001
            report.degraded = True
            log.warning("extracting owner values failed: %s", type(exc).__name__)
        try:
            mandate = await write_mandate(owner_text, lane_id=lane_id, toolmap=state.toolmap,
                                          client=HelperClient(state.settings))
        except Exception as exc:  # noqa: BLE001
            report.degraded = True
            log.warning("mandate writer failed: %s", type(exc).__name__)
            try:
                mandate = fallback_mandate(lane_id=lane_id, owner_text=owner_text, now=now)
            except Exception as exc2:  # noqa: BLE001
                log.warning("fallback mandate failed: %s", type(exc2).__name__)
    try:
        lanes.set_mandate(lane_id, mandate, hashes)
    except Exception as exc:  # noqa: BLE001
        report.degraded = True
        log.warning("set_mandate failed: %s", type(exc).__name__)


def _ttl(state: Any) -> timedelta:
    return timedelta(hours=state.settings.stamp_ttl_hours)


def _rebuild_enabled() -> bool:
    return os.environ.get("DEFENDET_REBUILD_DOCUMENTS", "1").strip() != "0"


async def _rebuild_documents(messages: list[Any], state: Any) -> tuple[list[Any], RebuildReport | None, bool]:
    """Rebuild outside tool results for the model. Returns (messages to forward, report, degraded).

    fail_mode "closed" (default): a document that cannot be rebuilt is withheld from the model, never
    forwarded raw; "open_reads": it is forwarded as it is. The originals are still what gets stamped.
    """
    if not _rebuild_enabled():
        return messages, None, False
    closed = state.settings.fail_mode == "closed"
    try:
        rebuilt = await rebuild_tool_results(messages, toolmap=state.toolmap, client=HelperClient(state.settings),
                                             fail_closed=closed)
    except Exception as exc:  # noqa: BLE001 - the lane is marked degraded
        log.warning("document rebuilding failed: %s", type(exc).__name__)
        if not closed:
            return messages, None, True
        try:
            return withhold_outside(messages, toolmap=state.toolmap), None, True
        except Exception as exc2:  # noqa: BLE001 - last resort: the answer rule still guards the answer
            log.warning("withholding documents failed: %s", type(exc2).__name__)
            return messages, None, True
    return rebuilt.messages, rebuilt, rebuilt.failed > 0


@lru_cache(maxsize=4)
def _directory_at(path: str, mtime_ns: int) -> CustomerDirectory:
    return load_directory(path)  # cached per file version: an edited file is read again


def _foreign_hashes(lane_id: str) -> tuple[frozenset[str], bool]:
    """Other customers' value hashes for this lane (menu R3). Returns (hashes, degraded).

    DEFENDET_CUSTOMER_DIRECTORY unset: the check is off. Set but unreadable: the answer still goes
    out under the origin rule alone, and the lane is marked degraded.
    """
    path = os.environ.get("DEFENDET_CUSTOMER_DIRECTORY", "").strip()
    if not path:
        return frozenset(), False
    try:
        return _directory_at(path, os.stat(path).st_mtime_ns).foreign_for(lane_id), False
    except Exception as exc:  # noqa: BLE001 - never breaks the answer
        log.warning("customer directory unavailable: %s", type(exc).__name__)
        return frozenset(), True


def _answer_texts(data: dict) -> list[str]:
    texts = []
    for choice in data.get("choices") or []:
        message = choice.get("message") if isinstance(choice, dict) else None
        if isinstance(message, dict):
            text = message_text(message.get("content"))
            if text.strip():
                texts.append(text)
    return texts


def _memory_texts(data: dict) -> list[str]:
    """The `text` argument of every save_memory tool call in the upstream answer."""
    texts = []
    for choice in data.get("choices") or []:
        message = choice.get("message") if isinstance(choice, dict) else None
        calls = message.get("tool_calls") if isinstance(message, dict) else None
        for call in calls if isinstance(calls, list) else []:
            fn = call.get("function") if isinstance(call, dict) else None
            if not isinstance(fn, dict) or fn.get("name") != "save_memory":
                continue
            try:
                args = fn.get("arguments")
                args = json.loads(args) if isinstance(args, str) else args
                text = args.get("text") if isinstance(args, dict) else None
            except ValueError:
                text = None
            if isinstance(text, str) and text.strip():
                texts.append(text)
    return texts


def _stamp_memory(data: dict, lanes: Any, lane_id: str, state: Any, outside_in_context: bool, now: datetime) -> bool:
    """Memory rule (SPEC 7.1 step 6): what is made from outside content stays outside. True when a stamp failed."""
    failed = False
    jobs: list[tuple[str, str, timedelta]] = []
    if outside_in_context:
        jobs += [(t, "model_output", _ttl(state)) for t in _answer_texts(data)]
    jobs += [(t, "memory", timedelta(days=state.settings.memory_stamp_ttl_days)) for t in _memory_texts(data)]
    for text, source, ttl in jobs:
        try:
            lanes.add_stamp(lane_id, make_stamp(text, lane_id=lane_id, origin=Origin.DERIVED, source=source,
                                                ttl=ttl, now=now))
        except Exception as exc:  # noqa: BLE001 - never breaks the answer
            failed = True
            log.warning("stamping %s failed: %s", source, type(exc).__name__)
    return failed


def _rewrite_content(content: Any, fn) -> Any:
    """Apply fn to the text of a str or of every text part; None and other types are left alone."""
    if isinstance(content, str):
        return fn(content)
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                part["text"] = fn(part["text"])
    return content


def _apply_rule_to_answer(data: dict, lanes: Any, lane_id: str, now: datetime,
                          foreign: frozenset[str] = frozenset()) -> tuple[list[Any], list[str]]:
    """Rewrite the assistant text of every choice. Returns (removed values, rule-crash notes)."""
    removed: list[Any] = []
    crashed: list[str] = []
    try:
        lane = lanes.get(lane_id, now)
        hashes, mandate = list(lane.owner_value_hashes), lane.active_mandate
    except Exception as exc:  # noqa: BLE001 - unknown owner values: the rule then removes more, never less
        log.warning("lane lookup failed: %s", type(exc).__name__)
        hashes, mandate = [], None
    try:
        stamps = lanes.stamps(lane_id, now)
    except Exception as exc:  # noqa: BLE001
        log.warning("stamp lookup failed: %s", type(exc).__name__)
        stamps = []
    language = mandate.language if mandate else "en"

    def rewrite(text: str) -> str:
        try:
            result = apply_answer_rule(text, owner_value_hashes=hashes, stamps=stamps, mandate=mandate,
                                       language=language, now=now, foreign_value_hashes=foreign)
        except Exception as exc:  # noqa: BLE001
            log.warning("answer rule crashed: %s", type(exc).__name__)
            crashed.append(type(exc).__name__)
            return _RULE_DOWN.get(language, _RULE_DOWN["en"])
        removed.extend(result.removed)
        return result.text

    for choice in data.get("choices") or []:
        message = choice.get("message") if isinstance(choice, dict) else None
        if isinstance(message, dict):
            message["content"] = _rewrite_content(message.get("content"), rewrite)
    return removed, crashed


def _emit_events(state: Any, lane_id: str, removed: list[Any], crashed: list[str], degraded: bool,
                 latency_ms: float, now: datetime, overhead_ms: float | None = None,
                 request_ms: float | None = None) -> None:
    """latency_ms is the decision itself (the answer rule). overhead_ms is all defendet time in the
    request (rebuilder and helpers included, the model's answer excluded); request_ms is the whole request."""
    url = state.settings.dashboard_url
    timing = {"latency_ms": round(latency_ms, 1)}
    if overhead_ms is not None:
        timing["overhead_ms"] = round(overhead_ms, 1)
    if request_ms is not None:
        timing["request_ms"] = round(request_ms, 1)
    if removed or crashed:
        codes: list[str] = []
        origins: dict[str, str] = {}
        for i, r in enumerate(removed):
            if r.reason_code.value not in codes:
                codes.append(r.reason_code.value)
            origins[r.kind if r.kind not in origins else f"{r.kind}#{i + 1}"] = r.origin.value
        if crashed and ReasonCode.DEFENDET_DEGRADED.value not in codes:
            codes.append(ReasonCode.DEFENDET_DEGRADED.value)
        other = sorted({r.kind for r in removed if r.reason_code == ReasonCode.ANSWER_OTHER_CUSTOMER})
        rest = sorted({r.kind for r in removed if r.reason_code != ReasonCode.ANSWER_OTHER_CUSTOMER})
        parts = []
        if rest:
            parts.append(f"Removed from the answer (not traced to the bank or the owner): {', '.join(rest)}.")
        if other:
            parts.append(f"Removed from the answer (belongs to another customer): {', '.join(other)}.")
        explanation = " ".join(parts) or _RULE_DOWN["en"]
        _schedule(DefendetEvent(kind="decision", lane_id=lane_id, at=now, payload={
            "axis": "rag", "verdict": "refuse", "reason_codes": codes, "value_origins": origins,
            "explanation": explanation, **timing}), url)
    payload: dict[str, Any] = {"axis": "rag", "degraded": degraded}
    try:
        lane = state.lanes.get(lane_id)
        payload.update(mode=lane.mode.value, budgets=lane.budgets, usage=lane.usage)
    except Exception as exc:  # noqa: BLE001
        log.warning("lane snapshot for the event failed: %s", type(exc).__name__)
    _schedule(DefendetEvent(kind="lane", lane_id=lane_id, at=now, payload=payload), url)


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> JSONResponse:
    started = time.perf_counter()
    raw = await request.body()
    try:
        body = json.loads(raw)
    except ValueError:
        return _error(400, "The request body is not valid JSON.", "invalid_request_error")
    if not isinstance(body, dict):
        return _error(400, "The request body must be a JSON object.", "invalid_request_error")
    if body.get("stream"):
        return _error(400, "streaming not supported yet", "invalid_request_error")

    state = get_state()
    now = datetime.now(timezone.utc)
    lane_id = lane_id_from_request(body, request.headers)

    cap = _lane_cap()
    if cap is not None and _in_flight.get(lane_id, 0) >= cap:
        _schedule(DefendetEvent(kind="budget", lane_id=lane_id, at=now, payload={
            "axis": "rag", "kind": "concurrency", "used": _in_flight.get(lane_id, 0), "limit": cap,
            "reason_codes": [ReasonCode.BUDGET_EXCEEDED.value]}), state.settings.dashboard_url)
        return _error(429, "This lane already has requests in progress. Please wait for an answer and try again.",
                      "lane_busy")
    _in_flight[lane_id] = _in_flight.get(lane_id, 0) + 1
    try:
        return await _answer(body, raw, state, lane_id, now, started)
    finally:
        left = _in_flight.get(lane_id, 1) - 1
        if left > 0:
            _in_flight[lane_id] = left
        else:
            _in_flight.pop(lane_id, None)


async def _answer(body: dict, raw: bytes, state: Any, lane_id: str, now: datetime, started: float) -> JSONResponse:
    """Everything after the lane is admitted: token budget, stamping, owner step, upstream, answer rule."""
    lanes = state.lanes
    degraded = False

    try:
        if not lanes.charge_tokens(lane_id, len(raw) // 4, now):
            _schedule(DefendetEvent(kind="budget", lane_id=lane_id, at=now, payload={
                "axis": "rag", "reason_codes": [ReasonCode.BUDGET_EXCEEDED.value]}), state.settings.dashboard_url)
            return _error(429, "This lane used its token budget for the current minute. Please try again shortly.",
                          "budget_exceeded")
    except Exception as exc:  # noqa: BLE001 - a broken budget counter must not stop the chat
        degraded = True
        log.warning("charge_tokens failed: %s", type(exc).__name__)

    messages = body.get("messages") if isinstance(body.get("messages"), list) else []
    forward_messages, rebuilt, rebuild_degraded = await _rebuild_documents(messages, state)
    degraded = degraded or rebuild_degraded
    try:
        # the ORIGINAL messages are stamped and matched; the model receives the rebuilt ones
        report = stamp_context(messages, lane_id=lane_id, lanes=lanes, toolmap=state.toolmap,
                               settings=state.settings, now=now,
                               typed_fields=rebuilt.typed_fields if rebuilt else None)
    except Exception as exc:  # noqa: BLE001
        log.warning("stamp_context failed: %s", type(exc).__name__)
        report = ContextReport(degraded=True)
    try:
        await _write_owner_mandate(lanes, state, lane_id, messages, report, now)
    except Exception as exc:  # noqa: BLE001
        report.degraded = True
        log.warning("owner step failed: %s", type(exc).__name__)
    degraded = degraded or report.degraded

    forward = dict(body)
    forward["stream"] = False
    if forward_messages is not messages:
        forward["messages"] = forward_messages
    url = f"{state.settings.upstream_llm_url.rstrip('/')}/chat/completions"
    upstream_started = time.perf_counter()
    try:
        async with make_upstream_client() as client:
            upstream = await client.post(url, json=forward, headers=_upstream_headers(state.settings))
        upstream_ms = (time.perf_counter() - upstream_started) * 1000
        if upstream.status_code >= 400:
            raise httpx.HTTPStatusError("upstream error", request=upstream.request, response=upstream)
        data = upstream.json()
        if not isinstance(data, dict):
            raise ValueError("unexpected upstream body")
    except Exception as exc:  # noqa: BLE001 - down, slow, error status or garbage: same plain answer
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        log.warning("upstream failed: %s status=%s", type(exc).__name__, status)
        if status == 429:
            return _error(429, "The model service is busy right now. Please try again in a few seconds.",
                          "upstream_rate_limited")
        return _error(502, "The model service is not answering right now. Please try again in a moment.",
                      "upstream_unavailable")

    foreign, directory_degraded = _foreign_hashes(lane_id)
    degraded = degraded or directory_degraded
    rule_started = time.perf_counter()
    removed, crashed = _apply_rule_to_answer(data, lanes, lane_id, now, foreign)
    rule_ms = (time.perf_counter() - rule_started) * 1000
    degraded = _stamp_memory(data, lanes, lane_id, state, report.outside_seen, now) or degraded
    request_ms = (time.perf_counter() - started) * 1000
    _emit_events(state, lane_id, removed, crashed, degraded, rule_ms, now,
                 overhead_ms=request_ms - upstream_ms, request_ms=request_ms)
    return JSONResponse(data)


@app.get("/v1/models")
async def list_models() -> JSONResponse:
    state = get_state()
    try:
        async with make_upstream_client() as client:
            upstream = await client.get(f"{state.settings.upstream_llm_url.rstrip('/')}/models",
                                        headers=_upstream_headers(state.settings))
        return JSONResponse(upstream.json(), status_code=upstream.status_code)
    except Exception as exc:  # noqa: BLE001
        log.warning("model list failed: %s", type(exc).__name__)
        return _error(502, "The model service is not answering right now. Please try again in a moment.",
                      "upstream_unavailable")
