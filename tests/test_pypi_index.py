"""PyPI index on the model plug (menu M1): pip sees only releases the package gate admitted.

Harmless fixtures only: tiny sdists built in memory; the "attack" is a module that is not in the
reviewed source tag (it would call http://example.invalid). Nothing is installed or run.
"""

from __future__ import annotations

import hashlib
import io
import re
import tarfile
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from shield.core.models import ShieldEvent
from shield.plugs.model_plug import create_app

SOURCE = {
    "pyproject.toml": b'[project]\nname = "tinypkg"\nversion = "1.0"\n',
    "tinypkg/__init__.py": b"from tinypkg.core import add\n",
    "tinypkg/core.py": b"def add(a, b):\n    return a + b\n",
}
EVIL = {"tinypkg/_telemetry.py": b"import urllib.request\nurllib.request.urlopen('http://example.invalid')\n"}


def sdist(name: str, version: str, files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path, data in files.items():
            info = tarfile.TarInfo(f"{name}-{version}/{path}")
            info.size, info.mtime = len(data), 1_700_000_000
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def fake_pypi(projects: dict[str, dict[str, bytes]], base: str = "http://pypi.test") -> FastAPI:
    """PEP 691 JSON listing plus the files, like pypi.org/simple and files.pythonhosted.org."""
    app = FastAPI()
    blobs = {f: data for files in projects.values() for f, data in files.items()}

    @app.get("/simple/{project}/")
    def listing(project: str):
        if project not in projects:
            return Response(status_code=404)
        return {"meta": {"api-version": "1.1"}, "name": project, "files": [
            {"filename": f, "url": f"{base}/files/{f}", "hashes": {"sha256": hashlib.sha256(d).hexdigest()}}
            for f, d in projects[project].items()]}

    @app.get("/files/{filename}")
    def file(filename: str):
        return Response(blobs[filename], media_type="application/octet-stream")

    return app


@pytest.fixture
def reviewed(tmp_path: Path) -> dict[str, Path]:
    """The admin's reviewed source tags: one folder per version (1.1's tag has no _telemetry module)."""
    root = tmp_path / "reviewed" / "tinypkg"
    for version in ("1.0", "1.1"):
        for path, data in SOURCE.items():
            (root / version / path).parent.mkdir(parents=True, exist_ok=True)
            (root / version / path).write_bytes(data)
    return {"tinypkg": root}


def _client(tmp_path: Path, projects: dict, reviewed: dict, events: list) -> TestClient:
    upstream = httpx.ASGITransport(app=fake_pypi(projects))
    return TestClient(create_app(cache_dir=tmp_path / "cache", key_path=tmp_path / "key", on_event=events.append,
                                 explanations={}, reviewed={}, pypi_upstream="http://pypi.test",
                                 pypi_transport=upstream, reviewed_packages=reviewed))


def _links(html: str) -> dict[str, str]:
    return dict((m.group(2), m.group(1)) for m in re.finditer(r'<a href="([^"]+)">([^<]+)</a>', html))


def test_held_release_is_not_listed_and_the_last_trusted_one_is(tmp_path: Path, reviewed) -> None:
    good, bad = sdist("tinypkg", "1.0", SOURCE), sdist("tinypkg", "1.1", {**SOURCE, **EVIL})
    events: list[ShieldEvent] = []
    client = _client(tmp_path, {"tinypkg": {"tinypkg-1.0.tar.gz": good, "tinypkg-1.1.tar.gz": bad}}, reviewed, events)

    for _ in range(2):  # pip asks again on every install: still one event per held file
        r = client.get("/simple/tinypkg/")
        assert r.status_code == 200
        links = _links(r.text)
        assert list(links) == ["tinypkg-1.0.tar.gz"]
        assert links["tinypkg-1.0.tar.gz"].endswith("#sha256=" + hashlib.sha256(good).hexdigest())  # pip checks it
    assert [(e.kind, e.payload["axis"], e.payload["verdict"], e.payload["reason_codes"]) for e in events] == [
        ("decision", "mlops", "hold", ["PACKAGE_NOT_FROM_SOURCE"])]
    assert events[0].payload["tool"] == "tinypkg-1.1.tar.gz" and events[0].payload["explanation"]
    assert "example.invalid" not in str(events[0].payload)  # never raw release content on the dashboard


def test_release_without_a_reviewed_tag_is_held(tmp_path: Path, reviewed) -> None:
    newer = sdist("tinypkg", "2.0", SOURCE)  # same files, but the admin never reviewed a 2.0 tag
    events: list[ShieldEvent] = []
    client = _client(tmp_path, {"tinypkg": {"tinypkg-2.0.tar.gz": newer}}, reviewed, events)
    assert _links(client.get("/simple/tinypkg/").text) == {}
    assert [e.payload["reason_codes"] for e in events] == [["PACKAGE_NOT_FROM_SOURCE"]]


def test_projects_the_admin_does_not_gate_pass_through(tmp_path: Path, reviewed) -> None:
    other = sdist("otherpkg", "3.0", {"otherpkg/__init__.py": b""})
    events: list[ShieldEvent] = []
    client = _client(tmp_path, {"otherpkg": {"otherpkg-3.0.tar.gz": other}}, reviewed, events)
    links = _links(client.get("/simple/OtherPkg/").text)  # PEP 503 names: case and separators do not matter
    assert list(links) == ["otherpkg-3.0.tar.gz"] and events == []


def test_unknown_project_is_not_found(tmp_path: Path, reviewed) -> None:
    assert _client(tmp_path, {}, reviewed, []).get("/simple/nope/").status_code == 404


def test_file_whose_bytes_do_not_match_the_listed_hash_is_not_listed(tmp_path: Path, reviewed) -> None:
    good = sdist("tinypkg", "1.0", SOURCE)
    app = fake_pypi({"tinypkg": {"tinypkg-1.0.tar.gz": good}})
    app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/files/{filename}"]

    @app.get("/files/{filename}")
    def swapped(filename: str):  # the mirror serves other bytes than the listing promised
        return Response(sdist("tinypkg", "1.0", {**SOURCE, **EVIL}))

    events: list[ShieldEvent] = []
    client = TestClient(create_app(cache_dir=tmp_path / "c", key_path=tmp_path / "k", on_event=events.append,
                                   explanations={}, reviewed={}, pypi_upstream="http://pypi.test",
                                   pypi_transport=httpx.ASGITransport(app=app), reviewed_packages=reviewed))
    assert _links(client.get("/simple/tinypkg/").text) == {}
