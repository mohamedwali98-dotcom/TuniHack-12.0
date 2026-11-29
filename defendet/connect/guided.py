"""The guided flow: list what was found in plain words, then connect the systems the person picks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from defendet.connect.dockerscan import docker_items
from defendet.connect.model import (
    ALREADY,
    CAN_SWITCH,
    SYSTEMS,
    Item,
    points_at_defendet,
    redact,
    defendet_target,
)
from defendet.connect.report import CANNOT_SEE
from defendet.connect.scan import scan_folder
from defendet.connect.switch import _ask, conflict_ref, connect_one, read_upstreams

Out = Callable[[str], None]

DEFAULT_CONTAINER_HOST = "host.docker.internal"
NAMES = {
    "chat": "Chatbot",
    "agents": "Agent tools",
    "ml": "Model downloads",
    "packages": "Package index",
    "mcp": "MCP servers",
}
_HOST = re.compile(r"^[A-Za-z0-9._:-]+$")


def talks_to(value: str) -> str:
    """Only host[:port] of an address: no path, no credentials."""
    try:
        parts = urlsplit(value.strip())
        host, port = parts.hostname, parts.port
    except ValueError:
        return redact(value, 60)
    if not host:
        return redact(value, 60)
    return host + (f":{port}" if port else "")


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        return ""


def parse_choice(text: str, count: int) -> list[int] | None:
    """'1,3' or 'all' -> zero-based positions; None when the text is not understood."""
    text = text.strip().lower()
    if text == "all":
        return list(range(count))
    tokens = [t for t in re.split(r"[,\s]+", text) if t]
    if not tokens or not all(t.isdigit() and 1 <= int(t) <= count for t in tokens):
        return None
    return sorted({int(t) - 1 for t in tokens})


def _is_connectable(item: Item) -> bool:
    return item.status == CAN_SWITCH and item.kind in ("env", "compose") and not item.example


def _other_line(item: Item) -> str:
    name = NAMES[item.system]
    if item.system == "packages":
        return f"  - {name} in {item.source} (not served in this build yet)"
    if item.system == "mcp":
        return f"  - {name} in {item.source}: {item.value} (MCP gateway is on the roadmap)"
    why = item.note or "left alone"
    return f"  - {name} in {item.source}, talks to {talks_to(item.value)}: {why}"


def _cannot_see(out: Out) -> None:
    for line in CANNOT_SEE:
        out(line)


def run_guided(
    root: Path,
    defendet_env: Path,
    *,
    host: str | None,
    check: bool,
    connect_all: bool,
    dry_run: bool,
    docker: bool,
    folder_arg: str | None,
    out: Out = print,
) -> int:
    items = scan_folder(root, host or "localhost")
    docker_note = ""
    if docker:
        found, docker_note = docker_items(host or "localhost")
        items += found
    if not items:
        out(f"No AI system addresses found in {root}.")
        if docker_note:
            out(docker_note)
        _cannot_see(out)
        return 0
    order = {s: n for n, s in enumerate(SYSTEMS)}
    items.sort(key=lambda i: order[i.system])  # stable: files stay in scan order inside a system
    todo = [i for i in items if _is_connectable(i)]
    already = [i for i in items if i.status == ALREADY]
    listed = {id(i) for i in todo + already}
    other = [i for i in items if id(i) not in listed]

    recorded = read_upstreams(defendet_env)
    needs_choice: set[int] = set()  # ids of items that would clash if every one of them were connected
    pending = dict(recorded)
    for item in todo:
        if conflict_ref(item, pending):
            needs_choice.add(id(item))
        else:
            assert item.plug is not None
            pending[item.plug.upstream_key] = item.value

    out(f"Looking for AI systems in {root}")
    out("")
    if todo:
        out("These can go through Defendet:")
        w_name = max(len(NAMES[i.system]) for i in todo) + 2
        w_src = max(len(i.source) for i in todo) + 2
        for n, item in enumerate(todo, 1):
            line = f"  {n}. {NAMES[item.system]:<{w_name}}{item.source:<{w_src}}now talks to {talks_to(item.value)}"
            out(line + ("   (needs a choice)" if id(item) in needs_choice else ""))
        out("")
    if already:
        out("Already going through Defendet:")
        for item in already:
            out(f"  - {NAMES[item.system]} in {item.source}")
        out("")
    if other:
        out("Found but not connected by this tool:")
        for item in other:
            out(_other_line(item))
        out("")
    if docker_note:
        out(docker_note)
        out("")

    folder_part = f' "{folder_arg}"' if folder_arg else ""
    if check:
        if todo:
            out(f"To connect them: defendet connect{folder_part}")
            out("")
        _cannot_see(out)
        return 0
    if not todo:
        out("Nothing to connect.")
        return 0

    _ask_container_host(todo, host, connect_all, out)
    chosen = _choose(todo, connect_all, out)
    if not chosen:
        out("Nothing changed.")
        return 0

    connected: list[Item] = []
    for item in chosen:
        assert item.plug is not None
        label = f"{NAMES[item.system]} ({item.source})"
        if points_at_defendet(item.value, item.plug, _host_of(item.target)):
            continue
        ref = conflict_ref(item, recorded)
        if ref is not None:
            if connect_all:
                out(f"  Left alone: {label} needs a choice. Run without --all to decide.")
                continue
            if dry_run:
                out(f"  Would ask first: {label} needs a choice.")
                continue
            out(f"{label} talks to {talks_to(item.value)}, but Defendet already sends this traffic to "
                f"{talks_to(ref)}. Defendet can send it to one place only.")
            if not _ask("Connect it anyway? [y/N] "):
                out(f"  Left alone: {label}")
                continue
        if dry_run:
            out(f"  Would connect: {label}")
            if ref is None:
                recorded[item.plug.upstream_key] = item.value
            connected.append(item)
            continue
        problem = connect_one(item, defendet_env, recorded, conflict=ref is not None)
        if problem:
            out(f"  Left alone: {label}: {problem}")
            continue
        out(f"  Connected: {label}")
        if ref is not None:
            out(f"  Note: Defendet still sends it to {talks_to(ref)}; change "
                f"{item.plug.upstream_key} in {defendet_env} if this system needs another address.")
        connected.append(item)

    out("")
    _summary(connected, dry_run, folder_part, out)
    return 0


def _host_of(target: str) -> str:
    return urlsplit(target).hostname or "localhost"


def _ask_container_host(todo: list[Item], host: str | None, connect_all: bool, out: Out) -> None:
    """Items from compose files run in containers: they may need a different address for this server."""
    compose = [i for i in todo if i.kind == "compose"]
    if host is not None or not compose:
        return
    chosen = DEFAULT_CONTAINER_HOST
    if connect_all:
        out(f"Compose items will use {chosen} as this server's address (pass --host to change it).")
    else:
        answer = _input(f"Some of these run in containers. This server's address as they see it [{chosen}]: ").strip()
        if answer and _HOST.match(answer):
            chosen = answer
        elif answer:
            out(f"That is not an address; using {chosen}.")
        out("")
    for item in compose:
        assert item.plug is not None
        item.target = defendet_target(item.plug, chosen)


def _choose(todo: list[Item], connect_all: bool, out: Out) -> list[Item]:
    if connect_all:
        return list(todo)
    prompt = 'Connect which ones? Type numbers like 1,3 or "all". Press Enter to stop: '
    while True:
        answer = _input(prompt)
        if not answer.strip():
            return []
        picked = parse_choice(answer, len(todo))
        if picked is not None:
            return [todo[i] for i in picked]
        out("Please type numbers from the list, like 1,3, or \"all\".")


def _summary(connected: list[Item], dry_run: bool, folder_part: str, out: Out) -> None:
    n = len(connected)
    systems = f"{n} system" + ("" if n == 1 else "s")
    if dry_run:
        out(f"Dry run: would connect {systems}. Nothing was written.")
        return
    if not n:
        out("Nothing changed.")
        return
    out(f"Connected {systems}. A backup of each changed file was saved.")
    out("Next: restart them so they use the new address.")
    kinds = {i.system for i in connected}
    if "agents" in kinds:
        out("Agents must also send the header X-Defendet-User with the customer id.")
    if "chat" in kinds:
        out("The provider key stays in Defendet's own settings (DEFENDET_UPSTREAM_API_KEY); this tool never copies keys.")
    out(f"To undo: defendet connect{folder_part} --undo")
