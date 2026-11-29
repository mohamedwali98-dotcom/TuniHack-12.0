"""eval/supply_baseline.py (menu M3): the parts that do not touch the network. Harmless in-memory archives."""

from __future__ import annotations

import io
import tarfile

import pytest

from eval import supply_baseline as sb

SOURCE = {"pyproject.toml": b'[project]\nname = "tinypkg"\n', "tinypkg/__init__.py": b"VALUE = 1\n"}


def tar_gz(top: str, files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path, data in files.items():
            info = tarfile.TarInfo(f"{top}/{path}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_latest_sdist_is_picked_from_the_pypi_json() -> None:
    info = {"info": {"version": "2.0"}, "urls": [
        {"packagetype": "bdist_wheel", "filename": "x-2.0-py3-none-any.whl", "url": "u1", "digests": {"sha256": "a"}},
        {"packagetype": "sdist", "filename": "x-2.0.tar.gz", "url": "u2", "digests": {"sha256": "b"}}]}
    assert sb.latest_sdist(info) == ("2.0", "x-2.0.tar.gz", "u2", "b")
    assert sb.latest_sdist({"info": {"version": "2.0"}, "urls": info["urls"][:1]}) is None  # wheel only


def test_tag_candidates_cover_the_usual_tag_names() -> None:
    assert sb.tag_candidates("1.2.3") == ["v1.2.3", "1.2.3"]


@pytest.mark.parametrize("extra, held", [({}, False), ({"tinypkg/_extra.py": b"import os\n"}, True)])
def test_release_is_compared_with_its_tag(extra: dict, held: bool) -> None:
    sdist = tar_gz("tinypkg-1.0", {**SOURCE, **extra})
    tag = tar_gz("tinypkg-1.0", SOURCE)  # GitHub tag archives also have one top folder
    report = sb.inspect_pair(sdist, "tinypkg-1.0.tar.gz", tag)
    assert report.held is held and report.source_checked


def test_bound_uses_the_rule_of_three_when_nothing_is_held() -> None:
    assert sb.summary([{"held": False}] * 30)["upper_95"] == pytest.approx(0.1)
    s = sb.summary([{"held": True}] * 3 + [{"held": False}] * 27)
    assert s["held"] == 3 and s["rate"] == pytest.approx(0.1) and 0.1 < s["upper_95"] < 0.3
    assert sb.summary([{"held": False}, {"skipped": "no tag"}])["n"] == 1  # skipped releases are not counted
