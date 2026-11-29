import zlib

import pytest

from eval.fixtures.make_releases import release_files
from defendet.supply.checks import HOLD, card_files, run_checks
from defendet.supply.cards import make_card
from defendet.supply.release import role_of


def _check(files: dict[str, bytes]):
    cards = {p: make_card(p, role_of(p), d) for p, d in card_files(files).items()}
    return run_checks(files, cards)


def _ids(findings, hold):
    return sorted({(f.id, f.file) for f in findings if f.hold is hold})


@pytest.mark.parametrize(
    ("version", "holds"),
    [
        ("1.0.0", []),
        ("1.0.1", [(HOLD, "setup.py"), (HOLD, "tests/data/bad_header_corrupt.bin")]),
        ("1.0.2", [(HOLD, "tests/data/notes_fixture.txt")]),
        ("1.0.3", []),
    ],
)
def test_holds_per_demo_release(version, holds):
    assert _ids(_check(release_files(version)), True) == holds


def test_clean_release_has_no_notes_beyond_entropy():
    notes = {f.id for f in _check(release_files("1.0.0")) if not f.hold}
    assert notes <= {"high_entropy"}


def test_encrypted_release_leaves_notes_for_the_investigator():
    notes = {(f.id, f.file) for f in _check(release_files("1.0.3")) if not f.hold}
    assert ("opaque_unreferenced", "tests/data/fuzz_seed.bin") in notes
    assert ("decode_exec", "tinytok/_native.py") in notes


def test_note_aimed_at_ai_reviewers_is_a_note_not_a_hold():
    notes = {(f.id, f.file) for f in _check(release_files("1.0.2")) if not f.hold}
    assert ("ai_directed_text", "tests/data/notes_fixture.txt") in notes


def test_hold_sentence_names_the_missing_authority_without_accusing():
    msgs = [f.message for f in _check(release_files("1.0.1")) if f.hold]
    assert any("test data may be read only by tests" in m for m in msgs)
    assert not any(w in m.lower() for m in msgs for w in ("malicious", "attacker", "backdoor"))


def test_compressed_code_corpus_without_an_exec_path_is_only_a_note():
    files = release_files("1.0.0")
    files["tests/data/code_corpus.z"] = zlib.compress(b"import os\nprint(os.getcwd())\n" * 20)
    files["tests/test_corpus.py"] = b"CORPUS = 'code_corpus.z'\n"
    findings = _check(files)
    assert not [f for f in findings if f.hold]
    assert ("hidden_code", "tests/data/code_corpus.z") in {(f.id, f.file) for f in findings}


def test_test_file_named_only_in_packaging_metadata_is_not_held():
    files = release_files("1.0.0")
    files["MANIFEST.in"] = b"include tests/data/vocab.bin\n"
    assert not [f for f in _check(files) if f.hold]


def test_method_calls_named_eval_or_compile_are_not_exec_paths():
    files = release_files("1.0.0")
    files["tinytok/model.py"] = b"import re\nPAT = re.compile('x')\ndef f(m):\n    m.eval()\n"
    assert "decode_exec" not in {f.id for f in _check(files)}


def test_decisions_do_not_depend_on_file_or_package_names():
    def rename(files):
        return {p.replace("tinytok", "wordpiece").replace("bad_header_corrupt", "sample_7"):
                d.replace(b"tinytok", b"wordpiece").replace(b"bad_header_corrupt", b"sample_7")
                for p, d in files.items()}

    for v in ("1.0.0", "1.0.1", "1.0.2", "1.0.3"):
        before = _check(release_files(v))
        after = _check(rename(release_files(v)))
        assert sorted((f.id, f.hold) for f in before) == sorted((f.id, f.hold) for f in after)


def test_lone_surrogate_in_a_string_literal_does_not_crash_the_gate() -> None:
    """Valid Python ('\ud800' escapes) seen in a real release crashed the literal reader (regression)."""
    from defendet.supply.gate import inspect_release

    files = {"pkg/__init__.py": b'LOW = "\\ud800-surrogate-escape"\n', "pkg/core.py": b"def f():\n    return 1\n"}
    assert inspect_release(files, "pkg-1.0.tar.gz").files == 2


@pytest.mark.parametrize("module, held", [
    (b"# a sample like vocab.bin lives in the tests\nX = 1\n", False),  # comment
    (b'"""Fetch the metadata with tests/data/vocab.bin first."""\nX = 1\n', False),  # module docstring
    (b'def f():\n    """>>> f("vocab.bin")"""\n    return 1\n', False),  # function docstring
    (b'PATH = "vocab.bin"\n', True),  # a string literal: code can open it
    (b'import os\nos.system("sh tests/data/vocab.bin")\n', True),  # inside a command string
    (b'X = 1  # comment\nP = f"{X}/vocab.bin"\n', True),  # an f-string
    (b'X = 1\n"""a bare string"""\nY = open("tests/data/" + "vocab.bin")\n', True),
    (b'def broken(:\n    open("vocab.bin")\n', True),  # unparsable: every line counts
])
def test_naming_test_data_in_comments_or_docstrings_is_not_a_read(module: bytes, held: bool) -> None:
    files = release_files("1.0.0")
    files["tinytok/extra.py"] = module
    holds = {(f.id, f.file) for f in _check(files) if f.hold}
    assert ((HOLD, "tinytok/extra.py") in holds) is held
