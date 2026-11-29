"""Closed taxonomy of reason codes (SPEC §6.5).

Every code Defendet emits must be a member of ReasonCode. Decision.reason_codes is typed
as list[ReasonCode], so an unknown code fails validation instead of passing silently.
"""

import string
from collections.abc import Mapping
from enum import Enum


class ReasonCode(str, Enum):
    NOT_IN_MANDATE = "NOT_IN_MANDATE"
    ARG_ORIGIN_OUTSIDE = "ARG_ORIGIN_OUTSIDE"
    ARG_ORIGIN_DERIVED = "ARG_ORIGIN_DERIVED"
    ARG_ORIGIN_UNKNOWN = "ARG_ORIGIN_UNKNOWN"
    OVER_LIMIT = "OVER_LIMIT"
    DELEGATED_NEEDS_CONFIRM = "DELEGATED_NEEDS_CONFIRM"
    CONFIRM_OUTSIDE_INSTRUCTION = "CONFIRM_OUTSIDE_INSTRUCTION"
    CONFIRM_EXTRA_CAUTION = "CONFIRM_EXTRA_CAUTION"
    LANE_HANDS_OFF = "LANE_HANDS_OFF"
    LANE_READ_ONLY = "LANE_READ_ONLY"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    MODEL_NOT_REBUILT = "MODEL_NOT_REBUILT"
    MODEL_SIGNATURE_INVALID = "MODEL_SIGNATURE_INVALID"
    MODEL_NOT_REVIEWED = "MODEL_NOT_REVIEWED"
    PACKAGE_OPAQUE_DATA = "PACKAGE_OPAQUE_DATA"
    PACKAGE_HELD_FOR_REVIEW = "PACKAGE_HELD_FOR_REVIEW"
    PACKAGE_NOT_FROM_SOURCE = "PACKAGE_NOT_FROM_SOURCE"
    SHARED_STORE_WRITE_DENIED = "SHARED_STORE_WRITE_DENIED"
    ANSWER_OTHER_CUSTOMER = "ANSWER_OTHER_CUSTOMER"
    DEFENDET_DEGRADED = "DEFENDET_DEGRADED"
    OK_OWNER_AUTHORISED = "OK_OWNER_AUTHORISED"


MEANING: dict[ReasonCode, str] = {
    ReasonCode.NOT_IN_MANDATE: "tool not granted by the owner for this task",
    ReasonCode.ARG_ORIGIN_OUTSIDE: "a sensitive argument comes only from outside content",
    ReasonCode.ARG_ORIGIN_DERIVED: "a sensitive argument comes from content derived from outside content (incl. memory)",
    ReasonCode.ARG_ORIGIN_UNKNOWN: "a sensitive argument nobody supplied (model-invented)",
    ReasonCode.OVER_LIMIT: "value exceeds the mandate limit (amount, count)",
    ReasonCode.DELEGATED_NEEDS_CONFIRM: "value delegated to a document; one confirmation required",
    ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION: "content the AI read contained instructions; only the owner gives orders, so one confirmation is required",
    ReasonCode.CONFIRM_EXTRA_CAUTION: "every value traced to the owner, but an extra safety check asks for one confirmation",
    ReasonCode.LANE_HANDS_OFF: "lane in safe mode; consequential actions become twins",
    ReasonCode.LANE_READ_ONLY: "lane read-only; only reads allowed",
    ReasonCode.BUDGET_EXCEEDED: "lane budget (tokens, money, tool calls) exceeded",
    ReasonCode.MODEL_NOT_REBUILT: "model file not produced by the sealed box",
    ReasonCode.MODEL_SIGNATURE_INVALID: "rebuilt model signature missing or invalid",
    ReasonCode.MODEL_NOT_REVIEWED: "model file bytes differ from the hash the bank's admin reviewed for it",
    ReasonCode.PACKAGE_OPAQUE_DATA: "package release held: a test or data file hides code that package code can run, or test data is read outside the tests",
    ReasonCode.PACKAGE_HELD_FOR_REVIEW: "package release held for admin review: the release investigator added caution, backed by verified quotes",
    ReasonCode.PACKAGE_NOT_FROM_SOURCE: "package release held: its files differ from the reviewed source tag, or no reviewed tag matches it",
    ReasonCode.SHARED_STORE_WRITE_DENIED: "non-owner content may not enter a shared store",
    ReasonCode.ANSWER_OTHER_CUSTOMER: "an answer value belongs to another customer of the bank; only that customer may see it",
    ReasonCode.DEFENDET_DEGRADED: "a defendet component failed; fail mode applied",
    ReasonCode.OK_OWNER_AUTHORISED: "allowed: every sensitive value traced to the owner/mandate/trusted tool",
}


class _Blank(dict):
    def __missing__(self, key: str) -> str:
        return {"arg": "this value", "source": "outside content", "quote": "your request"}.get(key, "")


def render_explanation(
    code: ReasonCode,
    language: str,
    sentences: Mapping[str, Mapping[str, str]],
    **fields: str,
) -> str:
    """Fill the template for code in language (from config/explanations.yaml).

    Falls back to English, then to MEANING, so it never returns an empty string.
    Placeholders: {tool}, {arg}, {source}, {quote}; a missing field gets a neutral default.
    """
    by_lang = sentences.get(code.value, {})
    template = by_lang.get(language) or by_lang.get("en") or MEANING[code]
    return string.Formatter().vformat(template, (), _Blank(fields))
