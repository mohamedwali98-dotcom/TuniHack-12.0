"""Demo scene MLOps 02 (demo_bank/scenarios/mlops_02_held_package.py): what pip sees through Defendet.

Harmless replicas only (eval/fixtures/make_releases.py); nothing is installed, built or run.
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from demo_bank.scenarios.mlops_02_held_package import PROJECT, UPSTREAM, releases, write_reviewed_tags
from eval.fixtures.fake_pypi import create_fake_pypi
from defendet.plugs.model_plug import create_app


def test_only_the_clean_release_is_offered_and_each_poisoned_one_is_held(tmp_path: Path) -> None:
    events: list = []
    upstream = httpx.ASGITransport(app=create_fake_pypi({PROJECT: releases()}, base=UPSTREAM))
    client = TestClient(create_app(cache_dir=tmp_path / "c", key_path=tmp_path / "k", on_event=events.append,
                                   explanations={}, reviewed={}, pypi_upstream=UPSTREAM, pypi_transport=upstream,
                                   reviewed_packages={PROJECT: write_reviewed_tags(tmp_path / "tags")}))
    page = client.get(f"/simple/{PROJECT}/").text
    assert re.findall(r">([^<]+\.tar\.gz)<", page) == ["tinytok-1.0.0.tar.gz"]
    assert sorted(e.payload["tool"] for e in events) == [f"tinytok-1.0.{n}.tar.gz" for n in (1, 2, 3)]
    assert all(e.payload["verdict"] == "hold" for e in events)
