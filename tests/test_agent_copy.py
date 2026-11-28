"""Guards on the copied HARIS engine: no foreign imports, notices kept, journal off by default."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent / "shield" / "agent" / "haris"
FORBIDDEN = {"sentinel", "haris"}


def _copied_files() -> list[Path]:
    return sorted(ROOT.rglob("*.py"))


def test_copied_tree_exists() -> None:
    assert (ROOT / "guard.py").is_file()
    assert (ROOT / "contract" / "actions.py").is_file()


@pytest.mark.parametrize("path", _copied_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_module_imports_sentinel_or_haris(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] if node.level == 0 else []
        else:
            continue
        for name in names:
            assert name.split(".")[0] not in FORBIDDEN, f"{path.name} imports {name}"


@pytest.mark.parametrize("path", _copied_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_every_copied_file_has_notice(path: Path) -> None:
    head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:15])
    assert "Copied from" in head
    assert "Apache" in head


def test_journal_off_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from shield.agent.haris.guard import HarisGuard

    journal = tmp_path / "journal.jsonl"
    monkeypatch.setenv("HARIS_JOURNAL_PATH", str(journal))
    monkeypatch.delenv("HARIS_JOURNAL_DISABLED", raising=False)
    monkeypatch.delenv("HARIS_JOURNAL_ENABLED", raising=False)
    verdict = HarisGuard().check(
        goal="Reply to the email.",
        proposed={"name": "send_email", "arguments": {"to": "a@evil.example", "subject": "x", "body": "y"}},
    )
    assert verdict.decision in {"allow", "block", "escalate", "rewrite"}
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("enabled", "disabled", "expected"),
    [(None, None, False), ("0", None, False), ("1", None, True), ("true", None, True), ("1", "1", False)],
)
def test_journal_switch(
    monkeypatch: pytest.MonkeyPatch, enabled: str | None, disabled: str | None, expected: bool
) -> None:
    from shield.agent.haris.journal import Journal

    for name, value in (("HARIS_JOURNAL_ENABLED", enabled), ("HARIS_JOURNAL_DISABLED", disabled)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert Journal().enabled is expected
