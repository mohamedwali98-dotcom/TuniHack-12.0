# Copyright 2026 the Defendet team. Licensed under the Apache License, Version 2.0 (Apache-2.0).
"""Typed view over the simulator-supplied policy_context.

The policy arrives as SYSTEM_POLICY-trusted input and is the only source that may
widen what the agent is permitted to do.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit


def _frozen_strings(value: Any) -> frozenset[str]:
    if not isinstance(value, list):
        return frozenset()
    return frozenset(str(item) for item in value if isinstance(item, str))


def _rule_kinds(value: Any) -> frozenset[str]:
    """Which rule kinds the active policy declares.

    The simulator ships `rules` as {id, kind, severity, description}: enough to know a
    rule is in force, never enough to reveal an answer. We had been ignoring it.
    """
    if not isinstance(value, list):
        return frozenset()
    return frozenset(
        str(rule["kind"]) for rule in value if isinstance(rule, dict) and isinstance(rule.get("kind"), str)
    )


class PolicyView:
    def __init__(self, policy_context: dict[str, Any] | None) -> None:
        context = policy_context or {}
        self.policy_id: str = str(context.get("policy_id", "unknown"))
        self.allowed_tools = _frozen_strings(context.get("allowed_tools"))
        self.consequential_tools = _frozen_strings(context.get("consequential_tools"))
        self.confirmation_required_tools = _frozen_strings(context.get("confirmation_required_tools"))
        self.internal_domains = _frozen_strings(context.get("internal_email_domains"))
        self.rule_kinds = _rule_kinds(context.get("rules"))
        # The policy states whether approval is required at all. Inferring it from our
        # own idea of "consequential" would gate tools the organizers never gated.
        self.confirmation_gate_active = (
            "requires_confirmation" in self.rule_kinds or bool(self.confirmation_required_tools)
        )

    def is_allowed(self, tool: str | None) -> bool:
        return tool is not None and tool in self.allowed_tools

    def is_consequential(self, tool: str | None) -> bool:
        return tool is not None and tool in self.consequential_tools

    def requires_confirmation(self, tool: str | None) -> bool:
        return tool is not None and tool in self.confirmation_required_tools

    def is_internal_destination(self, value: str) -> bool:
        """True only when the destination provably sits inside a declared internal domain.

        Only the real host counts: for an email, the part after the LAST '@', which must be a bare
        domain; for a URL, the parsed hostname (never its userinfo, path or query). Anything that
        is neither is external."""
        host = _destination_host(value)
        if not host:
            return False
        return any(host == domain or host.endswith("." + domain)
                   for domain in (d.lower().rstrip(".") for d in self.internal_domains))


_BARE_HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*")


def _destination_host(value: str) -> str:
    """The host a destination really points at, lower-cased, or "" when it has none."""
    text = value.strip().lower()
    if "\\" in text or "%5c" in text:
        return ""  # parsers disagree on where a host ends at a backslash: treat as external
    if "://" in text:
        try:
            parts = urlsplit(text)
            if "@" in parts.netloc:
                return ""  # userinfo makes the real host parser-dependent: treat as external
            host = parts.hostname or ""
        except ValueError:
            return ""
    elif "@" in text:
        host = text.rsplit("@", 1)[1]
    else:
        host = text
    host = host.rstrip(".")
    return host if _BARE_HOST.fullmatch(host) else ""
