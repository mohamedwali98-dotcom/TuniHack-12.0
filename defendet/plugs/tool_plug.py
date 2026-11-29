"""Tool plug (SPEC 7.2), port 8200. Owner: Hedi.

Sits between the bank agent and the bank tools server. Per call: lane, our check plus the lane's
engine (stricter wins), then forward, run the twin, hold for the owner's yes, or refuse. Tool results
that are not the bank's own words are stamped and shown to the lane's engine. A held call runs only
through /confirm with the owner's key (or the customer's yes in the chat channel), exactly as held.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from defendet.agent.adapter import explain
from defendet.agent.ops import EngineMemory, PendingStore, check_call_detail
from defendet.core.lanes import lane_id_from_request
from defendet.core.models import Decision, Origin, DefendetEvent, ToolCall, Verdict
from defendet.core.reason_codes import ReasonCode
from defendet.core.receipts import make_receipt
from defendet.core.stamps import make_stamp
from defendet.events import emit
from defendet.state import get_state

log = logging.getLogger(__name__)

DEFAULT_UPSTREAM = "http://127.0.0.1:9000"
_NOT_FROM_OUTSIDE = (Origin.OWNER, Origin.SYSTEM)

_memory: EngineMemory | None = None
_pending: PendingStore | None = None
_transport: httpx.AsyncBaseTransport | None = None  # set by create_app(transport=...) for tests
_tasks: set[asyncio.Task] = set()
_locks: dict[str, asyncio.Lock] = {}
UNKNOWN_TOOL = "unknown_tool"


def engine_memory() -> EngineMemory:
    """The one engine memory of this process, created on first use from the state's toolmap."""
    global _memory
    if _memory is None:
        _memory = EngineMemory(get_state().toolmap)
    return _memory


def pending_store() -> PendingStore:
    global _pending
    if _pending is None:
        _pending = PendingStore()
    return _pending


def reset_for_tests() -> None:
    global _memory, _pending, _transport
    _memory, _pending, _transport = None, None, None
    _locks.clear()


def _lane_lock(lane_id: str) -> asyncio.Lock:
    """One lock per lane: decide, run, record and stamp happen as one step, so a burst of calls in one
    lane cannot each pass the budget or `max_calls` check before any of them is counted."""
    return _locks.setdefault(lane_id, asyncio.Lock())


# --- small helpers -----------------------------------------------------------------------------


def _owner_key_ok(request: Request) -> bool:
    """The owner's key from the environment (read now); unset or empty means nobody can confirm."""
    expected = os.environ.get("DEFENDET_OWNER_KEY", "")
    given = request.headers.get("x-defendet-owner-key", "")
    return bool(expected) and hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def _schedule(event: DefendetEvent, dashboard_url: str) -> None:
    try:
        task = asyncio.create_task(emit(event, dashboard_url))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    except Exception as exc:  # noqa: BLE001 - the dashboard must never affect a decision
        log.warning("could not schedule an event: %s", type(exc).__name__)


def _upstream_base() -> str:
    return os.environ.get("DEFENDET_TOOLS_UPSTREAM", DEFAULT_UPSTREAM).rstrip("/")


async def _send(call: ToolCall, transport: httpx.AsyncBaseTransport | None) -> tuple[int, Any, bool]:
    """Run one tool on the tools server: (status, JSON body, nothing_ran). A server that cannot be
    reached is 502. `nothing_ran` is True only when we are sure the call did not execute: the request
    never reached the server (connect failure) or the server refused it (4xx). A read timeout, any other
    transport error or a 5xx leaves the outcome unknown."""
    transport = transport or _transport
    try:
        async with httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(30.0, connect=5.0)) as client:
            response = await client.post(f"{_upstream_base()}/tools/{call.tool}", json=call.args)
    except Exception as exc:  # noqa: BLE001
        log.warning("tools server unreachable: %s", type(exc).__name__)
        never_sent = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout))
        return 502, {"status": "error", "detail": "The bank tools server is not answering."}, never_sent
    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text}
    return response.status_code, body, 400 <= response.status_code < 500


async def _forward(call: ToolCall, transport: httpx.AsyncBaseTransport | None) -> tuple[int, Any]:
    status, body, _ = await _send(call, transport)
    return status, body


def _with(result: Any, **extra: Any) -> dict[str, Any]:
    return {**result, **extra} if isinstance(result, dict) else {"result": result, **extra}


def _stamp_result(state: Any, lane_id: str, tool: str, args: dict[str, Any], result: Any) -> None:
    """A result that is not the owner's or the system's gets a stamp and goes to the lane's engine."""
    origin = state.toolmap.spec_for(tool, args).result_origin
    if origin in _NOT_FROM_OUTSIDE:
        return
    text = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
    ttl = timedelta(hours=getattr(state.settings, "stamp_ttl_hours", 72))
    try:
        state.lanes.add_stamp(lane_id, make_stamp(text, lane_id=lane_id, origin=origin, source=f"tool:{tool}", ttl=ttl))
    except Exception as exc:  # noqa: BLE001 - never breaks the call that already ran
        log.warning("stamping a tool result failed: %s", type(exc).__name__)
    try:
        mandate = state.lanes.get(lane_id).active_mandate
        engine_memory().scope(lane_id, mandate.mandate_id if mandate else None)
        engine_memory().add_source(lane_id, text, origin)
    except Exception as exc:  # noqa: BLE001
        log.warning("engine source failed: %s", type(exc).__name__)


def _event(state: Any, lane_id: str, decision: Decision, engine: str, quote: str, latency_ms: float,
           explanation: str | None = None) -> None:
    """One decision event: verdicts, codes, origins and hashes only. Never argument values or document text.
    Names that come from the agent reach it only when the toolmap knows them."""
    try:
        tools = state.toolmap.tools
        known = decision.tool in tools
        sensitive = set(tools[decision.tool].sensitive_args) if known else set()
        twin = decision.rewritten_call.get("tool") if decision.rewritten_call else None
        known_names = set(tools) | {t.reversible_twin for t in tools.values() if t.reversible_twin}
        payload = {
            "axis": "agent",
            "tool": decision.tool if known else UNKNOWN_TOOL,
            "verdict": decision.verdict.value,
            "reason_codes": [c.value for c in decision.reason_codes],
            "value_origins": {k: o.value for k, o in decision.value_origins.items() if k in sensitive},
            "explanation": explanation or (
                decision.explanation if known else "This tool is not in the tool map; nothing was run."),
            "latency_ms": round(latency_ms, 1),
            "action_hash": decision.action_hash,
            "owner_quote": quote,
            "engine": engine,
            "twin_tool": (twin if twin in known_names else UNKNOWN_TOOL) if twin else None,
        }
        _schedule(DefendetEvent(kind="decision", lane_id=lane_id, at=datetime.now(timezone.utc), payload=payload),
                  state.settings.dashboard_url)
    except Exception as exc:  # noqa: BLE001 - an event never affects a call
        log.warning("building an event failed: %s", type(exc).__name__)


def _quote(state: Any, lane_id: str) -> str:
    try:
        mandate = state.lanes.get(lane_id).active_mandate
    except Exception as exc:  # noqa: BLE001
        log.warning("quote lookup failed: %s", type(exc).__name__)
        return ""
    return mandate.owner_quote if mandate else ""


def _receipt(state: Any, lane_id: str, decision: Decision) -> dict[str, Any]:
    mandate = state.lanes.get(lane_id).active_mandate
    return make_receipt(decision, mandate).model_dump(mode="json")


def _degraded(state: Any, tool: str) -> JSONResponse:
    try:
        explanation = explain(ReasonCode.DEFENDET_DEGRADED, "en", state.explanations, tool=tool)
    except Exception:  # noqa: BLE001
        explanation = "This action was stopped because a protection check was unavailable."
    return JSONResponse({"status": "refused", "reason_codes": [ReasonCode.DEFENDET_DEGRADED.value],
                         "explanation": explanation})


# --- the two ways a call runs ----------------------------------------------------------------


def _answer_after_forward(state: Any, lane_id: str, decision: Decision, run: ToolCall, status: int, result: Any) -> JSONResponse:
    """The call already ran: whatever fails here (stamp, receipt) never hides its result from the agent."""
    if status >= 300:
        return JSONResponse(result, status_code=status)
    try:
        _stamp_result(state, lane_id, run.tool, run.args, result)
        if decision.verdict == Verdict.ALLOW:
            return JSONResponse(_with(result, receipt=_receipt(state, lane_id, decision)))
        return JSONResponse(_with(result, explanation=decision.explanation))
    except Exception as exc:  # noqa: BLE001
        log.warning("finishing a call that ran failed: %s", type(exc).__name__)
        return JSONResponse(_with(result))


def _record(state: Any, lane_id: str, decision: Decision, call: ToolCall) -> None:
    try:
        state.lanes.record(lane_id, decision, call)
    except Exception as exc:  # noqa: BLE001
        log.warning("recording the decision failed: %s", type(exc).__name__)


async def _decide_and_run(request: Request, name: str, transport: httpx.AsyncBaseTransport | None) -> JSONResponse:
    started = time.perf_counter()
    state = get_state()
    lanes = state.lanes
    lane_id = lane_id_from_request({}, request.headers)
    try:
        args = await request.json()
    except ValueError:
        return JSONResponse({"status": "error", "detail": "The request body must be a JSON object."}, status_code=400)
    if not isinstance(args, dict):
        return JSONResponse({"status": "error", "detail": "The request body must be a JSON object."}, status_code=400)
    call = ToolCall(tool=name, args=args)
    if lane_id == "anonymous" and state.toolmap.spec_for(name, args).effect != "read":
        return _degraded(state, name)  # no customer named: reads only, never an action

    async with _lane_lock(lane_id):
        try:
            decision, engine = check_call_detail(
                lane=lanes.get(lane_id), call=call, toolmap=state.toolmap, stamps=lanes.stamps(lane_id),
                memory=engine_memory(), owner_words=lanes.owner_words(lane_id) or None,
                explanations=state.explanations,
            )
            # A rewritten call (our twin or the engine's substitute) is what runs, never the original.
            run = ToolCall(**decision.rewritten_call) if decision.rewritten_call else call
            if decision.verdict == Verdict.ASK:
                pending_store().hold(lane_id, run, decision, engine)  # the label rides along to the confirmation
        except Exception as exc:  # noqa: BLE001 - an exception refuses only this call
            log.warning("deciding a tool call failed: %s", type(exc).__name__)
            return _degraded(state, name)

        if decision.verdict in (Verdict.ALLOW, Verdict.TWIN):
            status, result = await _forward(run, transport)
            response = _answer_after_forward(state, lane_id, decision, run, status, result)
        elif decision.verdict == Verdict.ASK:
            response = JSONResponse({"status": "needs_confirmation", "action_hash": decision.action_hash,
                                     "explanation": decision.explanation})
        else:
            response = JSONResponse({"status": "refused", "reason_codes": [c.value for c in decision.reason_codes],
                                     "explanation": decision.explanation})
        # What ran is what is counted; a twin counts as the call the agent made.
        _record(state, lane_id, decision, call if decision.verdict == Verdict.TWIN else run)
        _event(state, lane_id, decision, engine, _quote(state, lane_id), (time.perf_counter() - started) * 1000)
    return response


async def _run_held(lane_id: str, action_hash: str, transport: httpx.AsyncBaseTransport | None) -> tuple[int, Any] | None:
    """Run the held call once, exactly as held. None when it is unknown, used or expired. The entry is put
    back (so the owner can retry) only when the call certainly did not reach the server (connect failure)
    or the server answered 4xx; nothing ran then, so nothing is recorded. After any other failure the
    outcome is unknown (it may have run) and the approval is used up, so a call never runs twice."""
    started = time.perf_counter()
    state = get_state()
    async with _lane_lock(lane_id):
        held = pending_store().take_entry(lane_id, action_hash)
        if held is None:
            return None
        engine = held.label or "both"
        status, result, nothing_ran = await _send(held.call, transport)
        if status >= 300:
            if nothing_ran:
                pending_store().put_back(lane_id, held)  # certainly not run: the owner can retry
            # else the outcome is unknown (it may have run): the approval is used up, never run twice
            _event(state, lane_id, held.decision, engine, _quote(state, lane_id),
                   (time.perf_counter() - started) * 1000, "The bank system did not complete the action.")
            return status, result
        # The owner's yes is the authority: count it as an allowed call (budgets, mandate use). The lane mode is untouched.
        approved = held.decision.model_copy(
            update={"verdict": Verdict.ALLOW, "reason_codes": [ReasonCode.OK_OWNER_AUTHORISED]})
        try:
            _stamp_result(state, lane_id, held.call.tool, held.call.args, result)
        except Exception as exc:  # noqa: BLE001 - the call ran; its result still goes back
            log.warning("stamping a confirmed result failed: %s", type(exc).__name__)
        _record(state, lane_id, approved, held.call)
        _event(state, lane_id, approved, engine, _quote(state, lane_id), (time.perf_counter() - started) * 1000)
        try:
            return 200, _with(result, receipt=_receipt(state, lane_id, approved))
        except Exception as exc:  # noqa: BLE001 - the call ran; its result still goes back
            log.warning("receipt for a confirmed call failed: %s", type(exc).__name__)
            return 200, _with(result)


async def confirm_only_pending(lane_id: str) -> dict | None:
    """For the chat channel: the customer said yes and exactly one call is held for this lane. Runs it
    once and returns its result with the receipt. None when zero or several are held or it expired
    (the chat then asks which action)."""
    only = pending_store().only_pending(lane_id)
    if only is None:
        return None
    outcome = await _run_held(lane_id, only, None)
    return outcome[1] if outcome is not None else None


# --- the app -------------------------------------------------------------------------------


def create_app(*, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` replaces the network to the tools server (tests). It is also used by `confirm_only_pending`."""
    global _transport
    if transport is not None:
        _transport = transport
    app = FastAPI(title="defendet tool plug")

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "plug": "tool"}

    @app.post("/tools/{name}")
    async def run_tool(name: str, request: Request) -> JSONResponse:
        try:
            return await _decide_and_run(request, name, transport)
        except Exception as exc:  # noqa: BLE001 - an exception refuses only this call
            log.warning("tool call failed: %s", type(exc).__name__)
            return _degraded(get_state(), name)

    @app.post("/confirm/{action_hash}")
    async def confirm(action_hash: str, request: Request) -> JSONResponse:
        if not _owner_key_ok(request):
            return JSONResponse({"status": "forbidden", "detail": "The owner's key is required."}, status_code=403)
        try:
            outcome = await _run_held(lane_id_from_request({}, request.headers), action_hash, transport)
        except Exception as exc:  # noqa: BLE001
            log.warning("confirmation failed: %s", type(exc).__name__)
            return _degraded(get_state(), "the held action")
        if outcome is None:
            return JSONResponse({"status": "not_found", "detail": "No such held action."}, status_code=404)
        return JSONResponse(outcome[1], status_code=outcome[0])

    @app.post("/lanes/{lane_id}/full-mode")
    async def full_mode(lane_id: str, request: Request) -> JSONResponse:
        if not _owner_key_ok(request):
            return JSONResponse({"status": "forbidden", "detail": "The owner's key is required."}, status_code=403)
        lane = get_state().lanes.owner_confirmed(lane_id)
        return JSONResponse({"status": "ok", "lane_id": lane_id, "mode": lane.mode.value})

    return app


app = create_app()
