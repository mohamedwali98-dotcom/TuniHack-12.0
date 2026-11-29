"""Make every test and data file readable: a FileCard with text or hex + strings, plus decoded layers.

Decoded layers are what an attacker hides: compressed streams (zlib, gzip, xz, bzip2) found at any
offset, and base64 runs inside text. Each layer is decoded again, up to MAX_DEPTH, with size caps,
so the release investigator can read what is inside a "binary test file".
"""

from __future__ import annotations

import base64
import binascii
import bz2
import hashlib
import lzma
import math
import re
import zlib
from collections import Counter
from typing import Literal

from pydantic import BaseModel, Field

from defendet.supply.release import Role

MAX_LAYER_BYTES = 256 * 1024
MAX_DEPTH = 2
MAX_LAYERS = 6
MAX_STREAM_TRIES = 200
MAX_SHOWN_CHARS = 3000
MAX_STRINGS = 40
HEX_HEAD_BYTES = 64

MAGIC = [
    (b"\xfd7zXZ\x00", "xz"),
    (b"\x1f\x8b", "gzip"),
    (b"BZh", "bzip2"),
    (b"PK\x03\x04", "zip"),
    (b"\x7fELF", "elf"),
    (b"\x89PNG", "png"),
    (b"MZ", "pe"),
]

# Candidate starts of compressed streams. zlib: CMF 0x78 + a valid FLG byte.
_STREAMS = [
    ("xz", re.compile(rb"\xfd7zXZ\x00")),
    ("gzip", re.compile(rb"\x1f\x8b\x08")),
    ("bzip2", re.compile(rb"BZh[1-9]1AY&SY")),
    ("zlib", re.compile(rb"\x78[\x01\x5e\x9c\xda]")),
]
_B64_TOKEN = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")
_B64_LINE = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_STRINGS = re.compile(rb"[\x20-\x7e]{6,}")


class Layer(BaseModel):
    how: Literal["zlib", "gzip", "xz", "bzip2", "base64"]
    offset: int  # where the stream starts in its parent (bytes; characters for base64 in text)
    line: int | None = None  # base64 only: line in the parent text
    depth: int
    size: int
    kind: Literal["text", "binary"]
    text: str | None = None
    hex_head: str | None = None
    strings: list[str] = Field(default_factory=list)


class FileCard(BaseModel):
    path: str
    role: Role
    size: int
    sha256: str
    kind: Literal["text", "binary"]
    magic: str | None
    entropy: float
    text: str | None = None
    hex_head: str | None = None
    strings: list[str] = Field(default_factory=list)
    layers: list[Layer] = Field(default_factory=list)


def make_card(path: str, role: Role, data: bytes) -> FileCard:
    text = _as_text(data)
    card = FileCard(
        path=path,
        role=role,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        kind="text" if text is not None else "binary",
        magic=_magic(data),
        entropy=round(entropy(data), 2),
        text=text,
        hex_head=None if text is not None else data[:HEX_HEAD_BYTES].hex(" "),
        strings=[] if text is not None else _strings(data),
    )
    _add_layers(card.layers, data, text, depth=1)
    return card


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in Counter(data).values())


def content_text(card: FileCard) -> str:
    """Everything shown to the investigator that comes from the file itself (used to verify quotes)."""
    parts = [card.text or "", card.hex_head or "", *card.strings]
    for layer in card.layers:
        parts += [layer.text or "", layer.hex_head or "", *layer.strings]
    return "\n".join(parts)


def render_card(card: FileCard) -> str:
    lines = [
        f"FILE {card.path}",
        f"role={card.role} size={card.size} sha256={card.sha256[:16]} kind={card.kind} "
        f"magic={card.magic or 'none'} entropy={card.entropy} bits/byte",
    ]
    lines += _render_body(card.text, card.hex_head, card.strings)
    for i, layer in enumerate(card.layers, 1):
        where = f"line {layer.line}" if layer.line else f"byte {layer.offset}"
        lines.append(
            f"--- decoded layer {i}: {layer.how} at {where} (depth {layer.depth}), {layer.size} bytes, {layer.kind} ---"
        )
        lines += _render_body(layer.text, layer.hex_head, layer.strings)
    return "\n".join(lines)


def _render_body(text: str | None, hex_head: str | None, strings: list[str]) -> list[str]:
    if text is not None:
        shown = text[:MAX_SHOWN_CHARS]
        out = [f"{n:>4}| {line}" for n, line in enumerate(shown.splitlines(), 1)]
        if len(text) > MAX_SHOWN_CHARS:
            out.append(f"     (... {len(text) - MAX_SHOWN_CHARS} more characters not shown)")
        return out
    out = [f"hex head: {hex_head}"]
    if strings:
        out.append("printable strings: " + " | ".join(strings))
    return out


def _as_text(data: bytes) -> str | None:
    if b"\0" in data:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not text:
        return text
    printable = sum(ch.isprintable() or ch in "\n\r\t" for ch in text)
    return text if printable / len(text) >= 0.95 else None


def _magic(data: bytes) -> str | None:
    return next((name for sig, name in MAGIC if data.startswith(sig)), None)


def _strings(data: bytes) -> list[str]:
    found = (m.group().decode("ascii").strip() for m in _STRINGS.finditer(data))
    return [s for s in found if s][:MAX_STRINGS]


def _decompress(how: str, data: bytes) -> tuple[bytes, int] | None:
    """Decode one stream from the start of data. Returns (output, bytes consumed) only for a complete
    stream (checksum verified) or one that reached the size cap; partial garbage is rejected."""
    try:
        if how in ("zlib", "gzip"):
            d = zlib.decompressobj(zlib.MAX_WBITS | (16 if how == "gzip" else 0))
            out = d.decompress(data, MAX_LAYER_BYTES)
            done, unused = d.eof, len(d.unused_data)
        else:
            d = lzma.LZMADecompressor() if how == "xz" else bz2.BZ2Decompressor()
            out = d.decompress(data, max_length=MAX_LAYER_BYTES)
            done, unused = d.eof, len(d.unused_data)
    except (zlib.error, lzma.LZMAError, OSError, ValueError, EOFError):
        return None
    if not (done or len(out) >= MAX_LAYER_BYTES) or not out:
        return None
    return out, len(data) - unused if done else len(data)


def _add_layers(layers: list[Layer], data: bytes, text: str | None, depth: int) -> None:
    if depth > MAX_DEPTH:
        return
    found: list[tuple[Layer, bytes]] = []
    if text is not None:
        found += _base64_layers(text, depth)
    found += _stream_layers(data, depth)
    for layer, decoded in found:
        if len(layers) >= MAX_LAYERS:
            return
        layers.append(layer)
        _add_layers(layers, decoded, layer.text, depth + 1)


def _stream_layers(data: bytes, depth: int) -> list[tuple[Layer, bytes]]:
    candidates = sorted((m.start(), how) for how, rx in _STREAMS for m in rx.finditer(data))
    out: list[tuple[Layer, bytes]] = []
    next_free = 0
    for offset, how in candidates[:MAX_STREAM_TRIES]:
        if offset < next_free:
            continue
        result = _decompress(how, data[offset:])
        if result is None:
            continue
        decoded, consumed = result
        next_free = offset + consumed
        out.append((_layer(how, offset, None, depth, decoded), decoded))
    return out


def _base64_layers(text: str, depth: int) -> list[tuple[Layer, bytes]]:
    out: list[tuple[Layer, bytes]] = []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        for m in _B64_TOKEN.finditer(line):
            run = m.group()
            if m.end() == len(line.rstrip()):  # wrapped base64: take the following all-base64 lines
                for nxt in lines[n:]:
                    if not _B64_LINE.fullmatch(nxt.strip()):
                        break
                    run += nxt.strip()
            out += _decode_base64(run, n, m.start(), depth)
    return out


def _decode_base64(run: str, line: int, offset: int, depth: int) -> list[tuple[Layer, bytes]]:
    if len(run) % 4:
        return []
    try:
        decoded = base64.b64decode(run, validate=True)
    except (binascii.Error, ValueError):
        return []
    # keep only decodings that mean something: text, a known format, or a compressed stream
    if _as_text(decoded) is None and _magic(decoded) is None and not _stream_layers(decoded, MAX_DEPTH + 1):
        return []
    return [(_layer("base64", offset, line, depth, decoded), decoded)]


def _layer(how: str, offset: int, line: int | None, depth: int, decoded: bytes) -> Layer:
    text = _as_text(decoded)
    return Layer(
        how=how,
        offset=offset,
        line=line,
        depth=depth,
        size=len(decoded),
        kind="text" if text is not None else "binary",
        text=text,
        hex_head=None if text is not None else decoded[:HEX_HEAD_BYTES].hex(" "),
        strings=[] if text is not None else _strings(decoded),
    )
