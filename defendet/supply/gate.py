"""Package gate for test and data files: checks decide, the release investigator can only add caution."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from defendet.helpers.investigator import InvestigatorNote, investigate
from defendet.supply.cards import FileCard, make_card
from defendet.supply.checks import REVIEW, Finding, card_files, run_checks
from defendet.supply.release import role_of
from defendet.supply.source import source_findings

MAX_INVESTIGATED = 20


class GateReport(BaseModel):
    release: str
    files: int
    held: bool
    hold_reasons: list[str]  # check ids, proposed reason codes (see checks.py)
    findings: list[Finding]
    cards: list[FileCard]
    notes: list[InvestigatorNote] = Field(default_factory=list)
    investigator: Literal["off", "ok", "partial", "failed"] = "off"
    model: str | None = None
    source_checked: bool = False  # check P1 ran (a reviewed tag was given; {} = no reviewed tag)


def inspect_release(files: dict[str, bytes], name: str, tag: dict[str, bytes] | None = None) -> GateReport:
    """Deterministic part: cards + checks. A hold here can't be released by the investigator.

    tag: the reviewed source tag's files for check P1; None skips P1, {} means no reviewed tag matches.
    """
    cards = {p: make_card(p, role_of(p), d) for p, d in card_files(files).items()}
    findings = run_checks(files, cards) + (source_findings(files, tag) if tag is not None else [])
    reasons = list(dict.fromkeys(f.id for f in findings if f.hold))
    return GateReport(release=name, files=len(files), held=bool(reasons), hold_reasons=reasons,
                      findings=findings, cards=list(cards.values()), source_checked=tag is not None)


def investigation_queue(report: GateReport, max_files: int = MAX_INVESTIGATED) -> list[FileCard]:
    """Test data files and any card with a finding; cards with a hold first, then notes."""
    flagged = {f.file: f.hold for f in report.findings}
    for f in report.findings:
        for path in f.related:
            flagged[path] = flagged.get(path, False) or f.hold
    queue = [c for c in report.cards if c.path in flagged or (c.role == "test" and not c.path.endswith(".py"))]
    queue.sort(key=lambda c: (not flagged.get(c.path, False), c.path not in flagged, c.path))
    return queue[:max_files]


async def add_investigator(report: GateReport, files: dict[str, bytes], *, client: Any,
                           max_files: int = MAX_INVESTIGATED, model: str | None = None) -> GateReport:
    """Ask the investigator about each queued card. It may add REVIEW; it never removes a hold."""
    code = _code_to_show(report, files)
    notes: list[InvestigatorNote] = []
    queue = investigation_queue(report, max_files)
    for card in queue:
        related = [f for f in report.findings if f.file == card.path or card.path in f.related or f.file in code]
        note = await investigate(card, related, code, client=client)
        if note is not None:
            notes.append(note)
    reasons = list(report.hold_reasons)
    if any(n.caution == "review" for n in notes) and REVIEW not in reasons:
        reasons.append(REVIEW)
    status = "ok" if len(notes) == len(queue) else ("failed" if not notes else "partial")
    return report.model_copy(update={"notes": notes, "investigator": status, "held": bool(reasons),
                                     "hold_reasons": reasons, "model": model})


def _code_to_show(report: GateReport, files: dict[str, bytes]) -> dict[str, str]:
    """Package code the findings point at (exec lines, test-data reads, shared markers)."""
    paths = {f.file for f in report.findings if role_of(f.file) in ("code", "install")}
    return {p: files[p].decode("utf-8", "replace") for p in sorted(paths) if p in files}
