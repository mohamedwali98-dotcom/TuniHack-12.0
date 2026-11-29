import json

import pytest

from eval.fixtures.make_releases import release_files, write_sdist
from defendet.supply.__main__ import main
from defendet.supply.checks import HOLD, REVIEW
from defendet.supply.gate import add_investigator, inspect_release, investigation_queue


class FakeClient:
    """Stands in for HelperClient: answers every card with the same reply, or raises."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, 0

    async def json_call(self, system, user):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply


NONE = {"caution": "none", "explanation": "An ordinary sample.", "citations": []}
CAUTION = {"caution": "review", "explanation": "Package code decrypts bytes from a file and runs them.",
           "citations": [{"file": "tests/data/fuzz_seed.bin", "quote": "89 54 54 53 45 45 44"},
                         {"file": "tinytok/_native.py", "quote": "exec(compile(bytes(a ^ b"}]}


@pytest.mark.parametrize(("version", "held"), [("1.0.0", False), ("1.0.1", True), ("1.0.2", True), ("1.0.3", False)])
def test_checks_alone(version, held):
    report = inspect_release(release_files(version), f"tinytok-{version}")
    assert report.held is held
    assert report.hold_reasons == ([HOLD] if held else [])


async def test_investigator_saying_none_cannot_release_a_hold():
    files = release_files("1.0.2")
    report = await add_investigator(inspect_release(files, "r"), files, client=FakeClient(NONE))
    assert report.held and report.hold_reasons == [HOLD]
    assert report.investigator == "ok" and report.notes


async def test_verified_caution_holds_a_release_the_checks_admitted():
    files = release_files("1.0.3")
    report = await add_investigator(inspect_release(files, "r"), files, client=FakeClient(CAUTION))
    assert report.held and report.hold_reasons == [REVIEW]


async def test_failed_investigator_keeps_the_check_results():
    for version, held in (("1.0.1", True), ("1.0.3", False)):
        files = release_files(version)
        report = await add_investigator(inspect_release(files, "r"), files, client=FakeClient(error=TimeoutError()))
        assert report.held is held and report.investigator == "failed"


def test_queue_reads_test_data_first_and_respects_the_cap():
    report = inspect_release(release_files("1.0.1"), "r")
    queue = investigation_queue(report, max_files=20)
    assert queue[0].path == "tests/data/bad_header_corrupt.bin"  # the card with a hold comes first
    assert {"tests/data/vocab.bin", "tests/data/truncated.gz"} <= {c.path for c in queue}
    assert len(investigation_queue(report, max_files=1)) == 1


def test_cli_holds_poisoned_sdist_and_writes_json(tmp_path, capsys):
    sdist = write_sdist("1.0.1", tmp_path)
    out = tmp_path / "report.json"
    assert main([str(sdist), "--no-llm", "--json", str(out)]) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["hold_reasons"] == [HOLD]
    assert "HELD" in capsys.readouterr().out


def test_cli_admits_clean_sdist(tmp_path):
    assert main([str(write_sdist("1.0.0", tmp_path)), "--no-llm"]) == 0
