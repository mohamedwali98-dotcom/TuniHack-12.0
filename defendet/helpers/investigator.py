"""Release investigator (axis 3, MLOps; menu M2). Owner: Wali.

Reads one test or data file card plus the package code that can run at install or import time,
and says whether to add caution. It can add caution, never release a hold: the gate's checks
decide. Every quote it cites is checked against the files; claims without a verified quote are
dropped. Release text is fenced as untrusted data. If the call fails, the caller keeps the check
results alone.
"""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from defendet.supply.cards import FileCard, content_text, render_card
from defendet.supply.checks import Finding

log = logging.getLogger("defendet.helpers.investigator")

PROMPT = (Path(__file__).parent / "prompts" / "investigator.md").read_text(encoding="utf-8")
MIN_QUOTE_CHARS = 8
MAX_CODE_CHARS = 6000
_LINE_PREFIX = re.compile(r"^\s*\d+\|\s?", re.M)


class Citation(BaseModel):
    file: str
    line: int | None = None
    quote: str


class InvestigatorNote(BaseModel):
    file: str
    caution: Literal["none", "review"]
    explanation: str
    citations: list[Citation] = Field(default_factory=list)  # verified quotes only
    dropped: int = 0  # citations removed: quote not found in the cited file
    unverified_caution: bool = False  # the model asked for caution but no quote could be checked
    latency_ms: int = 0


async def investigate(card: FileCard, findings: list[Finding], code: dict[str, str], *, client: Any) -> InvestigatorNote | None:
    """client: anything with `await json_call(system, user) -> dict` (defendet.helpers.client.HelperClient)."""
    start = time.perf_counter()
    try:
        reply = await client.json_call(PROMPT, build_user_message(card, findings, code))
        caution = "review" if str(reply.get("caution", "")).strip().lower() in {"review", "hold"} else "none"
        raw = [Citation(file=str(c.get("file", "")), quote=str(c.get("quote", "")))
               for c in reply.get("citations") or [] if isinstance(c, dict)]
        explanation = str(reply.get("explanation", ""))[:1000]
    except Exception as exc:  # timeout, invalid JSON, unexpected shape: the checks stand alone
        log.info("investigator failed file=%s error=%s", card.path, type(exc).__name__)
        return None
    sources = {card.path: content_text(card), **code}
    kept, dropped = verify_citations(raw, sources)
    # caution about a file must be evidenced in that file, not only in the package code
    unverified = caution == "review" and not any(c.file == card.path for c in kept)
    latency = int((time.perf_counter() - start) * 1000)
    log.info("investigator file=%s caution=%s kept=%d dropped=%d latency_ms=%d",
             card.path, caution, len(kept), dropped, latency)
    return InvestigatorNote(file=card.path, caution="none" if unverified else caution, explanation=explanation,
                            citations=kept, dropped=dropped, unverified_caution=unverified, latency_ms=latency)


def build_user_message(card: FileCard, findings: list[Finding], code: dict[str, str]) -> str:
    parts = ["<release_content>", render_card(card)]
    if code:
        parts.append("--- package code that can run at install or import time ---")
        budget = MAX_CODE_CHARS
        for path, text in code.items():
            shown = text[:budget]
            budget -= len(shown)
            parts.append(f"FILE {path}")
            parts += [f"{n:>4}| {line}" for n, line in enumerate(shown.splitlines(), 1)]
            if budget <= 0:
                break
    parts.append("</release_content>")
    if findings:
        parts.append("Facts from the gate's checks (not from the release):")
        parts += [f"- [{'hold' if f.hold else 'note'} {f.id}] {f.message}" for f in findings]
    parts.append(f"Question: does {card.path} carry code or a payload that package code could find, decode, "
                 "decrypt or run? Answer with the JSON object only.")
    return "\n".join(parts)


def verify_citations(citations: list[Citation], sources: dict[str, str]) -> tuple[list[Citation], int]:
    """Keep a citation only if its quote is in the text of the file it names. Fills the real line."""
    kept: list[Citation] = []
    for c in citations:
        quote = _norm(_LINE_PREFIX.sub("", c.quote.replace("\\n", "\n").replace("\\t", "\t")))
        source = sources.get(c.file)
        if source is None or len(quote) < MIN_QUOTE_CHARS or quote not in _norm(source):
            continue
        kept.append(Citation(file=c.file, line=_first_line(source, quote), quote=quote))
    return kept, len(citations) - len(kept)


def _first_line(source: str, quote: str) -> int | None:
    """Line where the quote starts; the quote may span several lines."""
    token_lines = [n for n, line in enumerate(source.splitlines(), 1) for _ in line.split()]
    i = _norm(source).find(quote)
    return token_lines[_norm(source).count(" ", 0, i)] if i >= 0 else None


def _norm(text: str) -> str:
    return " ".join(text.split())
