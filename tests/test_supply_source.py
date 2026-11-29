"""Check P1: what ships must match the reviewed source tag (shield/supply/source.py)."""

import pytest

from shield.supply.__main__ import main
from shield.supply.gate import inspect_release
from shield.supply.source import SOURCE, source_findings

TAG = {
    "pyproject.toml": b'[project]\nname = "tinylib"\nversion = "1.0"\n',
    "tinylib/__init__.py": b'__version__ = "1.0"\n',
    "tinylib/core.py": b"def add(a, b):\n    return a + b\n",
    "tests/test_core.py": b"from tinylib.core import add\n",
}


def test_release_equal_to_its_tag_has_no_finding():
    assert source_findings(dict(TAG), TAG) == []


@pytest.mark.parametrize("path, data", [
    ("tinylib/data/notes.txt", b"Release notes. Plain text.\n"),  # a file the tag does not have
    ("tinylib/core.py", b"def add(a, b):\n    return a + b + 1\n"),  # a file that differs from the tag
])
def test_file_not_in_the_reviewed_tag_holds(path, data):
    findings = source_findings({**TAG, path: data}, TAG)
    assert [(f.id, f.hold, f.file) for f in findings] == [(SOURCE, True, path)]


def test_files_the_build_generates_are_not_compared():
    release = {**TAG, "PKG-INFO": b"Metadata-Version: 2.1\n", "tinylib.egg-info/SOURCES.txt": b"x\n",
               "tinylib-1.0.dist-info/RECORD": b"x\n", "tinylib/_version.py": b'version = "1.0"\n'}
    assert source_findings(release, TAG) == []


def test_wheel_paths_match_a_src_layout_tag():
    tag = {f"src/{p}" if p.startswith("tinylib/") else p: d for p, d in TAG.items()}
    wheel = {p: d for p, d in TAG.items() if p.startswith("tinylib/")}
    assert source_findings(wheel, tag) == []


def test_release_with_no_reviewed_tag_holds_once():
    findings = source_findings(dict(TAG), {})
    assert len(findings) == 1 and findings[0].hold and findings[0].id == SOURCE


def test_gate_runs_p1_only_when_given_a_tag():
    release = {**TAG, "tinylib/data/notes.txt": b"text\n"}
    assert not inspect_release(release, "tinylib-1.0").held  # no tag given: P1 not run
    report = inspect_release(release, "tinylib-1.0", tag=TAG)
    assert report.held and report.hold_reasons == [SOURCE] and report.source_checked


def test_cli_holds_a_release_that_differs_from_the_tag(tmp_path, capsys):
    for root, files in (("release", {**TAG, "tinylib/extra.py": b"x = 1\n"}), ("tag", TAG)):
        for p, d in files.items():
            (tmp_path / root / p).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / root / p).write_bytes(d)
    assert main([str(tmp_path / "release"), "--no-llm", "--tag", str(tmp_path / "tag")]) == 1
    assert SOURCE in capsys.readouterr().out
    assert main([str(tmp_path / "tag"), "--no-llm", "--tag", str(tmp_path / "tag")]) == 0


EGG = b"\n[egg_info]\ntag_build = \ntag_date = 0\n\n"  # what setuptools' sdist appends to setup.cfg


@pytest.mark.parametrize("released, tagged, held", [
    (b"[metadata]\nname = x\n" + EGG, b"[metadata]\nname = x\n", False),  # the build added [egg_info]
    (EGG.lstrip(), None, False),  # setup.cfg created by the build, holding only [egg_info]
    (b"[flake8]\nexclude = \n\tsrc/a\n\tsrc/b\n" + EGG, b"[flake8]\nexclude =\n    src/a\n    src/b\n", False),  # re-serialised
    (b"[flake8]\nexclude = \n\tsrc/a\n" + EGG, b"[flake8]\nexclude =\n    src/a\n    src/b\n", True),  # a value changed
    (b"[metadata]\nname = y\n" + EGG, b"[metadata]\nname = x\n", True),  # a reviewed line changed too
    (b"[egg_info]\negg_base = /tmp/x\n", None, True),  # an [egg_info] key setuptools does not write
    (b"[options]\nscripts = evil\n" + EGG, None, True),  # more than [egg_info] in a file the tag lacks
])
def test_setup_cfg_build_stanza_is_not_a_source_difference(released: bytes, tagged: bytes | None, held: bool) -> None:
    tag = {"pkg/__init__.py": b""} | ({"setup.cfg": tagged} if tagged is not None else {})
    findings = source_findings({"pkg/__init__.py": b"", "setup.cfg": released}, tag)
    assert bool(findings) is held
