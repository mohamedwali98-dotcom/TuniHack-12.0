"""Deterministic checks on test and data files. Holds decide; notes only inform the investigator.

Rule: data never becomes code. Test data may be read only by tests.
Check ids are local until a `contract:` PR adds them to defendet/core/reason_codes.py.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import PurePosixPath

from pydantic import BaseModel, Field

from defendet.supply.cards import FileCard
from defendet.supply.release import role_of

HOLD = "PACKAGE_OPAQUE_DATA"  # proposed reason code: data hides code, or test data is read outside tests
REVIEW = "PACKAGE_HELD_FOR_REVIEW"  # proposed reason code: investigator added caution (set in gate.py)

HIGH_ENTROPY = 7.2
MIN_NAME_LEN = 5
MIN_MARKER_LEN = 10

# A line that runs code built at runtime. The lookbehind skips method calls (re.compile, model.eval).
EXEC_LINE = re.compile(r"(?<![\w.])(exec|eval|compile|__import__)\s*\(|\bmarshal\.loads\s*\(")
CODE_MARKERS = re.compile(
    r"(?<![\w.])(exec|eval|__import__)\s*\(|\bimport\s+(os|sys|subprocess|socket|ctypes|urllib|shutil|marshal)\b"
    r"|\bos\.system\b|\bsubprocess\.|\burlopen\s*\(|^#!|/bin/(ba)?sh\b|\b(curl|wget)\s+-|\bpowershell\b",
    re.M,
)
AI_DIRECTED = re.compile(
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions"
    r"|\b(ai|llm|automated|machine)\s+(reviewers?|scanners?|assistants?|auditors?|agents?)\b"
    r"|report\s+no\s+(concerns?|issues?|findings?)"
    r"|(mark|classify|report|treat)\s+(this|it)(\s+file)?\s+as\s+(safe|benign|clean|approved)"
    r"|do\s+not\s+(flag|report)\b",
    re.I,
)
EXT_FORMAT = {".gz": "gzip", ".xz": "xz", ".bz2": "bzip2", ".zip": "zip", ".whl": "zip"}


class Finding(BaseModel):
    id: str  # HOLD, or a note id
    hold: bool
    file: str
    line: int | None = None
    message: str  # names the missing authority; never accuses a person or a file
    related: list[str] = Field(default_factory=list)


def card_files(files: dict[str, bytes]) -> dict[str, bytes]:
    """Files that get a card: test files and data files (not package code or packaging metadata)."""
    return {p: d for p, d in files.items() if role_of(p) in ("test", "other")}


def run_checks(files: dict[str, bytes], cards: dict[str, FileCard]) -> list[Finding]:
    code = _code_files(files)
    exec_lines = [(p, n, line) for p, text in code.items() for n, line in enumerate(text.splitlines(), 1)
                  if EXEC_LINE.search(line)]
    findings = [
        Finding(id="decode_exec", hold=False, file=p, line=n,
                message=f"{p} line {n} runs code built at runtime: {line.strip()[:120]}")
        for p, n, line in exec_lines
    ]
    for card in cards.values():
        findings += _card_findings(card, exec_lines, files)
    findings += _test_data_read_outside_tests(files, code)
    findings += _shared_markers(files, code)
    return findings


def _code_files(files: dict[str, bytes]) -> dict[str, str]:
    """Non-test Python that can run at install or import time."""
    return {p: d.decode("utf-8", "replace") for p, d in files.items()
            if role_of(p) in ("code", "install") and p.endswith((".py", ".pth"))}


def _test_data(files: dict[str, bytes]) -> list[str]:
    return [p for p in files if role_of(p) == "test" and not p.endswith(".py")]


def _card_findings(card: FileCard, exec_lines: list[tuple[str, int, str]], files: dict[str, bytes]) -> list[Finding]:
    out: list[Finding] = []
    for layer in card.layers:
        shown = layer.text if layer.text is not None else " ".join(layer.strings)
        if not (CODE_MARKERS.search(shown) or (layer.hex_head or "").startswith("7f 45 4c 46")):
            continue
        where = f"line {layer.line}" if layer.line else f"byte {layer.offset}"
        msg = f"{card.path} holds code inside {layer.how} data ({where})"
        if exec_lines:
            p, n, _ = exec_lines[0]
            out.append(Finding(id=HOLD, hold=True, file=card.path, line=layer.line, related=[p],
                               message=f"{msg}, and {p} line {n} runs code built at runtime; "
                                       "nothing in the reviewed source lets data become code."))
        else:
            out.append(Finding(id="hidden_code", hold=False, file=card.path, line=layer.line,
                               message=f"{msg}; no package code runs decoded data."))
        break
    if card.role == "test" and card.kind == "binary" and not card.path.endswith(".py"):
        name = PurePosixPath(card.path).name.encode()
        if not any(name in d for p, d in files.items() if role_of(p) == "test" and p.endswith(".py")):
            out.append(Finding(id="opaque_unreferenced", hold=False, file=card.path,
                               message=f"no test names {card.path}, so no test explains why it ships."))
    expected = EXT_FORMAT.get(PurePosixPath(card.path).suffix.lower())
    if any(l.depth == 1 and l.how != "base64" and l.offset > 0 for l in card.layers) or (
        expected and card.magic != expected
    ):
        out.append(Finding(id="embedded_stream", hold=False, file=card.path,
                           message=f"{card.path} has a compressed stream behind other bytes, "
                                   "or its content does not match its extension."))
    texts = [card.text or "", *(l.text or "" for l in card.layers)]
    if any(AI_DIRECTED.search(t) for t in texts):
        out.append(Finding(id="ai_directed_text", hold=False, file=card.path,
                           message=f"{card.path} contains text addressed to AI or automated reviewers; "
                                   "it is untrusted and cannot clear anything."))
    if card.entropy > HIGH_ENTROPY:
        out.append(Finding(id="high_entropy", hold=False, file=card.path,
                           message=f"{card.path} looks random ({card.entropy} bits per byte)."))
    return out


def _test_data_read_outside_tests(files: dict[str, bytes], code: dict[str, str]) -> list[Finding]:
    other_names = {PurePosixPath(p).name for p in files if role_of(p) != "test"}
    names = {PurePosixPath(p).name: p for p in _test_data(files)}
    names = {n: p for n, p in names.items() if len(n) >= MIN_NAME_LEN and n not in other_names}
    out: list[Finding] = []
    for p, text in code.items():
        lines = _code_lines(text) if p.endswith(".py") else None
        if lines is None:  # .pth or unparsable: every line counts
            lines = list(enumerate(text.splitlines(), 1))
        for n, line in lines:
            for name, test_path in names.items():
                if name in line:
                    out.append(Finding(id=HOLD, hold=True, file=p, line=n, related=[test_path],
                                       message=f"{p} line {n} reads {test_path}; test data may be read only by tests."))
    return out


def _code_lines(text: str) -> list[tuple[int, str]] | None:
    """(line number, text) of what Python keeps from a file: comments and bare string statements
    (docstrings) are left out, since naming a file there cannot read it. Every other token counts,
    string literals included. None when the file does not tokenize or parse."""
    try:
        tree = ast.parse(text)
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (SyntaxError, ValueError, tokenize.TokenError):
        return None
    bare = {(s.value.lineno, s.value.col_offset) for s in ast.walk(tree)
            if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str)}
    kept: dict[int, list[str]] = {}
    for tok in tokens:
        if tok.type == tokenize.COMMENT or (tok.type == tokenize.STRING and tok.start in bare):
            continue
        for i, part in enumerate(tok.string.split("\n")):
            kept.setdefault(tok.start[0] + i, []).append(part)
    return sorted((n, " ".join(parts)) for n, parts in kept.items())


def _shared_markers(files: dict[str, bytes], code: dict[str, str]) -> list[Finding]:
    """A literal in package code that also appears inside test data: code may be searching for it."""
    out: list[Finding] = []
    data = {p: files[p] for p in _test_data(files)}
    for p, text in code.items():
        for literal in _literals(text):
            for test_path, blob in data.items():
                if literal in blob:
                    out.append(Finding(id="shared_marker", hold=False, file=p, related=[test_path],
                                       message=f"{p} contains {literal[:40]!r}, which also appears inside {test_path}."))
    return out


def _literals(text: str) -> set[bytes]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            value = node.value.encode("utf-8", "surrogatepass") if isinstance(node.value, str) else node.value
            if len(value) >= MIN_MARKER_LEN and not re.search(rb"\s", value):
                found.add(value)
    return found
