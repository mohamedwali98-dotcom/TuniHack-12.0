"""Walk a folder and list where AI systems get their addresses. Reads only; never changes a file."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Iterator

from defendet.connect import lines as ln
from defendet.connect.model import BACKUP_SUFFIX, PLUGS, REPORT_KEYS, Item, classify

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "site-packages"}
MAX_BYTES = 1_000_000
MCP_NAMES = {"mcp.json", ".mcp.json", "claude_desktop_config.json"}
EXAMPLE_ENDS = ("example", "sample", "template", "dist")
_COMPOSE = re.compile(r"^(docker-)?compose[^/\\]*\.ya?ml$", re.I)
_PIP_INDEX = re.compile(r"^\s*index[-_]url\s*[=:]\s*(?P<v>\S.*?)\s*$", re.I)


def _is_link(p: str) -> bool:
    return os.path.islink(p) or getattr(os.path, "isjunction", lambda _p: False)(p)


def walk_files(root: Path) -> Iterator[Path]:
    """Every regular file under root, sorted; skips noise folders and never follows symlinks."""
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not _is_link(os.path.join(base, d)))
        for name in sorted(files):
            full = os.path.join(base, name)
            if not _is_link(full):
                yield Path(full)


def file_kind(path: Path) -> str | None:
    name = path.name
    if name.endswith(BACKUP_SUFFIX):
        return None
    if name == ".env" or name.startswith(".env."):
        return "env"
    if _COMPOSE.match(name):
        return "compose"
    if name in ("pip.conf", "pip.ini"):
        return "pip"
    if name in MCP_NAMES:
        return "mcp"
    return None


def _is_example(path: Path) -> bool:
    return path.name.lower().rsplit(".", 1)[-1] in EXAMPLE_ENDS


def _system_of(key: str) -> str:
    return PLUGS[key].system if key in PLUGS else REPORT_KEYS[key]


def _scan_lines(path: Path, rel: str, kind: str, text: str, host: str) -> list[Item]:
    rows = ln.split_lines(text)
    inside = ln.env_block_lines(rows) if kind == "compose" else None
    mode = "env" if kind == "env" else "compose"
    items = []
    for i, row in enumerate(rows):
        if inside is not None and i not in inside:
            continue
        hit = ln.match_line(row, mode)
        if hit is None:
            continue
        key, start, end = hit
        value = row[start:end]
        item = Item(_system_of(key), rel, kind, key, value, path=path, line=i, example=_is_example(path))
        if "$" in value:
            item.note = "value comes from a variable"
            items.append(item)
            continue
        items.append(classify(item, host))
    return items


def _scan_pip(path: Path, rel: str, text: str) -> list[Item]:
    out = []
    for i, row in enumerate(ln.split_lines(text)):
        m = _PIP_INDEX.match(row.rstrip("\r"))
        if m:
            out.append(classify(Item("packages", rel, "pip", "index-url", m.group("v"), path=path, line=i), ""))
    return out


def _scan_mcp(path: Path, rel: str, text: str) -> list[Item]:
    note = "MCP gateway mode: on the roadmap"
    try:
        data = json.loads(text.encode("latin-1").decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return [Item("mcp", rel, "mcp", "mcpServers", "(could not read this file)", note=note, path=path)]
    names: list[str] = []
    if isinstance(data, dict):
        for field in ("mcpServers", "servers"):
            block = data.get(field)
            if isinstance(block, dict):
                names += [str(n) for n in block]
    return [Item("mcp", rel, "mcp", "mcpServers", ", ".join(names) or "(no servers listed)", note=note, path=path)]


def scan_file(path: Path, root: Path, host: str) -> list[Item]:
    kind = file_kind(path)
    if kind is None:
        return []
    try:
        if path.stat().st_size > MAX_BYTES:
            return []
        text = ln.decode(path.read_bytes())
    except OSError:
        return []
    rel = path.relative_to(root).as_posix()
    if kind == "pip":
        return _scan_pip(path, rel, text)
    if kind == "mcp":
        return _scan_mcp(path, rel, text)
    return _scan_lines(path, rel, kind, text, host)


def scan_folder(root: Path, host: str) -> list[Item]:
    items: list[Item] = []
    for path in walk_files(root):
        items += scan_file(path, root, host)
    return items

