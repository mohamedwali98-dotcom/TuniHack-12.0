"""What the scan finds: address keys, Defendet's three plugs, and safe display of values."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from defendet.config import Settings

SYSTEMS = ("chat", "agents", "ml", "packages", "mcp")
SYSTEM_TITLES = {
    "chat": "Chatbots and RAG",
    "agents": "Agents",
    "ml": "ML team",
    "packages": "Packages",
    "mcp": "MCP",
}

CAN_SWITCH = "can switch"
ALREADY = "already points at defendet"
REPORT_ONLY = "report only"

BACKUP_SUFFIX = ".defendet-backup"
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1", "defendet", "host.docker.internal"}


@dataclass(frozen=True)
class Plug:
    system: str
    port: int
    path: str
    upstream_key: str  # Defendet's own setting that receives the original address


_CHAT = Plug("chat", 8100, "/v1", "DEFENDET_UPSTREAM_LLM_URL")
_AGENTS = Plug("agents", 8200, "", "DEFENDET_TOOLS_UPSTREAM")
_ML = Plug("ml", 8300, "", "HF_UPSTREAM")

# Address key -> plug it belongs to. Packages are report-only (no index is served in this build).
PLUGS: dict[str, Plug] = {
    "OPENAI_BASE_URL": _CHAT,
    "OPENAI_API_BASE": _CHAT,
    "TOOLS_BASE_URL": _AGENTS,
    "HF_ENDPOINT": _ML,
}
REPORT_KEYS = {"PIP_INDEX_URL": "packages"}
ADDRESS_KEYS = tuple(PLUGS) + tuple(REPORT_KEYS)

_DEFAULTS = Settings()
# Values a fresh defendet .env already holds (Settings defaults and .env.example): not a real choice.
DEFAULT_UPSTREAMS: dict[str, set[str]] = {
    "DEFENDET_UPSTREAM_LLM_URL": {_DEFAULTS.upstream_llm_url},
    "DEFENDET_TOOLS_UPSTREAM": {_DEFAULTS.tools_upstream, "http://demo_bank_tools:9000"},
    "HF_UPSTREAM": {_DEFAULTS.hf_upstream},
}


@dataclass
class Item:
    system: str
    source: str  # relative path, or "container <name>"
    kind: str  # env | compose | pip | mcp | docker
    key: str
    value: str  # raw current value (never printed unredacted)
    target: str = ""  # address after switching; empty when report-only
    status: str = REPORT_ONLY
    note: str = ""
    path: Path | None = None
    line: int = -1  # 0-based line index in path
    example: bool = False

    @property
    def plug(self) -> Plug | None:
        return PLUGS.get(self.key)

    @property
    def shown(self) -> str:
        return redact(self.value)


_USERINFO = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*://)[^/@\s?#]*@")
_SECRET_QUERY = re.compile(r"(?i)([?&;][^=&;\s]*(?:key|token|secret|pass|auth|sig)[^=&;\s]*=)[^&;\s]*")


def redact(value: str, limit: int = 200) -> str:
    """Hide credentials inside a URL: https://user:pass@x -> https://***@x; secret query values too."""
    out = _USERINFO.sub(lambda m: m.group("scheme") + "***@", value)
    out = _SECRET_QUERY.sub(r"\1***", out)
    return out if len(out) <= limit else out[:limit] + "..."


def has_credentials(value: str) -> bool:
    return redact(value, limit=10**9) != value


def defendet_target(plug: Plug, host: str) -> str:
    return f"http://{host}:{plug.port}{plug.path}"


def points_at_defendet(value: str, plug: Plug, host: str) -> bool:
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        return False
    if parts.hostname is None:
        return False
    if port is None:
        port = 443 if parts.scheme == "https" else 80
    return port == plug.port and parts.hostname.lower() in (LOCAL_NAMES | {host.lower()})


def same_address(a: str, b: str) -> bool:
    return a.strip().rstrip("/").lower() == b.strip().rstrip("/").lower()


def classify(item: Item, host: str) -> Item:
    """Fill target/status/note for an address item found in an env or compose file (or a container)."""
    plug = item.plug
    if plug is None:  # report-only key (pip)
        item.status, item.note = REPORT_ONLY, "package index: not served in this build yet"
        return item
    item.target = defendet_target(plug, host)
    value = item.value.strip()
    if points_at_defendet(value, plug, host):
        item.status = ALREADY
    elif item.example:
        item.status, item.note = REPORT_ONLY, "example file"
    elif item.kind == "docker":
        item.status, item.note = REPORT_ONLY, "change it in the compose file or the container settings, then restart"
    elif not re.match(r"^https?://", value, re.I):
        item.status, item.note, item.target = REPORT_ONLY, "no plain address to replace", ""
    elif has_credentials(value):
        item.status, item.target = REPORT_ONLY, ""
        item.note = "address carries credentials; set Defendet upstream by hand"
    else:
        item.status = CAN_SWITCH
    return item
