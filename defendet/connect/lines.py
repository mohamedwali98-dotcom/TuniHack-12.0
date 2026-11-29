"""Find and replace one address value on one line, leaving every other byte as it was.

Files are handled as latin-1 text so any byte sequence round-trips exactly (CRLF, BOM, odd encodings).
"""

from __future__ import annotations

import re

from defendet.connect.model import ADDRESS_KEYS

_K = "|".join(ADDRESS_KEYS)
_ENV = re.compile(rf"^(?:\xef\xbb\xbf)?\s*(?:export\s+)?(?P<key>{_K})(?![A-Za-z0-9_])\s*=\s*")
_MAP = re.compile(rf"^\s*(?P<key>{_K})(?![A-Za-z0-9_])\s*:\s*")
_LIST = re.compile(rf"^\s*-\s*(?P<q>[\"']?)(?P<key>{_K})(?![A-Za-z0-9_])=")
_ENV_BLOCK = re.compile(r"^(?P<indent>\s*)environment:\s*(?:#.*)?$")


def decode(data: bytes) -> str:
    return data.decode("latin-1")


def encode(text: str) -> bytes:
    return text.encode("latin-1")


def split_lines(text: str) -> list[str]:
    """Split on LF only; a CR before it stays on the line so it is written back unchanged."""
    return text.split("\n")


def _split_cr(line: str) -> tuple[str, str]:
    return (line[:-1], "\r") if line.endswith("\r") else (line, "")


def span(body: str, start: int, quote: str = "") -> tuple[int, int]:
    """Where the value sits on the line: inside quotes, or up to a trailing comment."""
    if quote:
        end = body.find(quote, start)
        return (start, end) if end != -1 else (start, start + len(body[start:].rstrip()))
    first = body[start : start + 1]
    if first in ('"', "'"):
        end = body.find(first, start + 1)
        if end != -1:
            return start + 1, end
    comment = re.search(r"\s#", body[start:])
    rest = body[start : start + comment.start()] if comment else body[start:]
    return start, start + len(rest.rstrip())


def match_line(line: str, mode: str) -> tuple[str, int, int] | None:
    """mode 'env' (KEY=value) or 'compose' (KEY: value or - KEY=value). Returns key, value start, value end."""
    body, _ = _split_cr(line)
    if mode == "env":
        m = _ENV.match(body)
        if m:
            s, e = span(body, m.end())
            return m.group("key"), s, e
        return None
    m = _LIST.match(body)
    if m:
        s, e = span(body, m.end(), m.group("q"))
        return m.group("key"), s, e
    m = _MAP.match(body)
    if m:
        s, e = span(body, m.end())
        return m.group("key"), s, e
    return None


def env_block_lines(lines: list[str]) -> set[int]:
    """Indexes of lines inside an `environment:` block of a compose file."""
    inside: set[int] = set()
    indent: int | None = None
    for i, raw in enumerate(lines):
        body, _ = _split_cr(raw)
        stripped = body.strip()
        if indent is not None:
            if not stripped or stripped.startswith("#"):
                continue
            cur = len(body) - len(body.lstrip())
            if cur > indent or (cur == indent and stripped.startswith("-")):
                inside.add(i)
                continue
            indent = None
        m = _ENV_BLOCK.match(body)
        if m:
            indent = len(m.group("indent"))
    return inside


def replace_value(line: str, start: int, end: int, new: str) -> str:
    body, cr = _split_cr(line)
    return body[:start] + new + body[end:] + cr
