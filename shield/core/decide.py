"""The decision core (SPEC §7.3). Owner: Hedi.

Rules: deterministic, pure, no network, no model calls, target < 30 ms p95. It never mutates
the lane; the caller records the decision with LaneManager.record() afterwards. It never
branches on scenario names, file names or test ids.
"""

from __future__ import annotations

from datetime import datetime
from typing import Mapping, Sequence

from shield.core.models import Decision, Lane, Stamp, ToolCall, ToolMap


def decide(
    *,
    lane: Lane,
    call: ToolCall,
    toolmap: ToolMap,
    stamps: Sequence[Stamp],
    explanations: Mapping[str, Mapping[str, str]] | None = None,
    now: datetime | None = None,
) -> Decision:
    """Decide ALLOW / TWIN / ASK / REFUSE for one tool call (SPEC §7.3 pseudocode).

    mandate = lane.active_mandate; owner values = lane.owner_value_hashes; budgets from
    lane.budgets vs lane.usage. Decision.explanation comes from reason_codes.render_explanation
    in the mandate's language. Decision.action_hash = receipts.action_hash(call.tool, call.args).
    A TWIN decision fills rewritten_call = {"tool": <twin>, "args": call.args}.
    """
    raise NotImplementedError("Hedi")
