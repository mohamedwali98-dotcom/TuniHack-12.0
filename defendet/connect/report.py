"""Plain-words output for the scan."""

from __future__ import annotations

from defendet.connect.model import (
    PLUGS,
    SYSTEM_TITLES,
    SYSTEMS,
    Item,
    defendet_target,
)

_PLUG_LINES = {
    "chat": "plugs in at {url}  (replaces OPENAI_BASE_URL / OPENAI_API_BASE)",
    "agents": "plugs in at {url}  (replaces TOOLS_BASE_URL); each agent must also send the header "
    "X-Defendet-User: <customer id>, which this tool cannot add",
    "ml": "plugs in at {url}  (replaces HF_ENDPOINT)",
    "packages": "package index: not served in this build yet (reported, never switched)",
    "mcp": "MCP gateway mode: on the roadmap (server names reported, never switched)",
}
_PLUG_FOR = {p.system: p for p in PLUGS.values()}

CANNOT_SEE = (
    "What this cannot see:",
    "  - other machines (run it on each server that hosts an AI system)",
    "  - addresses written inside code rather than in a settings file",
    "  - chatbots that run only in a vendor cloud",
)


def item_line(number: int, item: Item) -> str:
    where = f"{item.source}  {item.key}  {item.shown}"
    if item.target:
        where += f"  ->  {item.target}"
    status = item.status + (f" ({item.note})" if item.note and item.status != "can switch" else "")
    return f"  {number}. {where}  [{status}]"


def format_scan(items: list[Item], root: str, host: str, notes: list[str]) -> str:
    out = [f"defendet connect: scan of {root}", f"Defendet address used below: {host}", ""]
    n = 0
    for system in SYSTEMS:
        plug = _PLUG_FOR.get(system)
        url = defendet_target(plug, host) if plug else ""
        out.append(f"{SYSTEM_TITLES[system]}: " + _PLUG_LINES[system].format(url=url))
        mine = [i for i in items if i.system == system]
        if not mine:
            out.append("  (none found)")
        for item in mine:
            n += 1
            out.append(item_line(n, item))
        out.append("")
    out += notes
    if notes:
        out.append("")
    out += CANNOT_SEE
    return "\n".join(out)
