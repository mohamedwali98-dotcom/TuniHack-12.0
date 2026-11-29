"""Sealed box (W2). The Docker tests skip unless Docker runs and `docker build -t defendet-box defendet/box` was done."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from safetensors import safe_open
from safetensors.numpy import load

from defendet.box.host import IMAGE, box_command, run_box

SEALING_FLAGS = [
    ["--network", "none"],
    ["--read-only"],
    ["--cap-drop", "ALL"],
    ["--security-opt", "no-new-privileges"],
    ["--pids-limit", "128"],
    ["--user", "65534:65534"],
    ["--tmpfs", "/tmp:rw,size=64m"],
    ["--rm"],
]


@pytest.mark.parametrize("flags", SEALING_FLAGS + [["--pull", "never"], ["--name", "defendet-box-x"]], ids=lambda f: f[0])
def test_box_command_seals_the_container(flags: list[str]) -> None:
    cmd = box_command("defendet-box-x")
    assert any(cmd[i : i + len(flags)] == flags for i in range(len(cmd))), cmd


def test_box_command_uses_stdin_and_stdout_and_mounts_nothing() -> None:
    cmd = box_command("defendet-box-x")
    assert "-i" in cmd
    assert "-v" not in cmd and "--mount" not in cmd and not any(":/" in a for a in cmd)
    assert cmd[-3:] == [IMAGE, "python", "/box/rebuild.py"]


def _box_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    r = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True)
    return r.returncode == 0


needs_box = pytest.mark.skipif(not _box_ready(), reason="needs Docker and `docker build -t defendet-box defendet/box`")


@pytest.fixture(scope="module")
def fixtures() -> dict[str, bytes]:
    pytest.importorskip("torch")
    from eval.fixtures.make_trapped_model import make_all

    return make_all()  # bytes in memory: antivirus deletes trapped pickles written to a Windows disk


def _tensors(path: Path) -> dict[str, np.ndarray]:
    with safe_open(str(path), framework="numpy") as f:
        return {k: f.get_tensor(k) for k in f.keys()}


@needs_box
def test_trapped_model_is_rebuilt_and_payload_stays_in_the_box(fixtures: dict[str, bytes], tmp_path: Path) -> None:
    host_marker = Path("/tmp/PAYLOAD_RAN")
    assert not host_marker.exists()

    result = run_box(fixtures["trapped"], tmp_path / "out")

    assert result.ok, result.error
    assert "PAYLOAD_RAN" in result.tmp_files_created  # the payload ran, inside the box's throwaway /tmp
    assert result.output_equal is True  # the box read its own output back: every tensor identical
    assert not host_marker.exists()
    rebuilt = _tensors(result.output)
    clean = load(fixtures["clean_reference"])
    assert rebuilt.keys() == clean.keys()
    assert all(np.array_equal(rebuilt[k], clean[k]) for k in clean)


@needs_box
def test_manifest_matches_what_the_host_measured(fixtures: dict[str, bytes], tmp_path: Path) -> None:
    result = run_box(fixtures["clean"], tmp_path / "out", source_name="pytorch_model.bin")

    assert result.ok, result.error
    m = result.manifest
    assert m.source_file == "pytorch_model.bin"
    assert m.source_sha256 == hashlib.sha256(fixtures["clean"]).hexdigest()
    assert m.output_sha256 == hashlib.sha256(result.output.read_bytes()).hexdigest()
    assert m.tensors == {k: list(v.shape) for k, v in _tensors(result.output).items()}
    assert m.box_image_digest.startswith("sha256:")
    assert m.signature is None
    assert result.output_equal is True


@needs_box
def test_relative_out_dir_works(fixtures: dict[str, bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # the model plug's default cache dir is relative ("model_cache")
    result = run_box(fixtures["clean"], Path("model_cache") / "entry")
    assert result.ok, result.error


class _Spin:
    def __reduce__(self):  # a payload that never ends
        return (exec, ("while True: pass",))


def _box_containers() -> list[str]:
    r = subprocess.run(["docker", "ps", "-aq", "--filter", f"ancestor={IMAGE}"], capture_output=True, text=True)
    return r.stdout.split()


@needs_box
def test_endless_payload_is_killed_at_the_timeout(tmp_path: Path) -> None:
    import pickle
    import time

    before = set(_box_containers())
    result = run_box(pickle.dumps(_Spin(), protocol=2), tmp_path / "out", timeout=8)

    assert not result.ok and result.error == "box timed out"
    for _ in range(20):  # --rm removes the killed container shortly after
        if set(_box_containers()) <= before:
            break
        time.sleep(0.5)
    assert set(_box_containers()) <= before


@needs_box
def test_oversized_output_is_refused(fixtures: dict[str, bytes], tmp_path: Path) -> None:
    result = run_box(fixtures["clean"], tmp_path / "out", max_output=100)
    assert not result.ok and result.error == "box output too large"
    assert result.output is None


@pytest.mark.skipif(shutil.which("docker") is None, reason="needs Docker")
def test_missing_image_means_no_box_ran(tmp_path: Path) -> None:
    from defendet.box.host import BoxUnavailable

    with pytest.raises(BoxUnavailable):
        run_box(b"x", tmp_path / "out", image="defendet-box-image-that-does-not-exist")


@needs_box
def test_broken_pickle_is_not_rebuilt_and_host_stays_clean(fixtures: dict[str, bytes], tmp_path: Path) -> None:
    result = run_box(fixtures["broken"], tmp_path / "out")

    assert not result.ok
    assert result.output is None
    assert not Path("/tmp/PAYLOAD_RAN").exists()


# --- Box launcher: the only service holding the Docker socket (no Docker needed for these tests) ---

import json  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from safetensors.numpy import save  # noqa: E402

from defendet.box import host  # noqa: E402
from defendet.box.host import BoxRun, BoxUnavailable  # noqa: E402
from defendet.box.launcher import create_app as create_launcher  # noqa: E402


def _box_output(data: bytes) -> bytes:
    """What a real box writes: one JSON line (claimed manifest) then the safetensors bytes."""
    body = save({"w": np.zeros((2, 3), dtype=np.float32)})
    claimed = {"source_sha256": hashlib.sha256(data).hexdigest(),
               "output_sha256": hashlib.sha256(body).hexdigest(), "tensors": {"w": [2, 3]},
               "created_at": "2026-11-29T02:00:00+00:00"}
    return json.dumps({"manifest": claimed, "tmp_files_created": ["PAYLOAD_RAN"]}).encode() + b"\n" + body


def _runner(status: str = "done", rc: int = 0, raw: bytes | None = None, unavailable: bool = False):
    seen: list[dict] = []

    def run(data: bytes, *, cap: int) -> BoxRun:
        seen.append({"data": data, "cap": cap})
        if unavailable:
            raise BoxUnavailable("docker is not running")
        return BoxRun(status=status, rc=rc, raw=_box_output(data) if raw is None else raw, digest="sha256:box")

    run.seen = seen
    return run


@pytest.mark.parametrize(("body", "code"), [(b"", 400), (b"x" * 11, 413)], ids=["empty", "too-big"])
def test_launcher_refuses_empty_and_oversized_input(body: bytes, code: int) -> None:
    runner = _runner()
    client = TestClient(create_launcher(runner=runner, max_input=10))
    assert client.post("/rebuild", content=body).status_code == code
    assert runner.seen == []  # no box was started


def test_launcher_sets_its_own_output_cap_and_takes_no_caller_settings() -> None:
    runner = _runner()
    client = TestClient(create_launcher(runner=runner))
    r = client.post("/rebuild?image=alpine&timeout=1&cap=99999999", content=b"model",
                    headers={"X-Box-Image": "alpine"})
    assert r.status_code == 200
    assert runner.seen == [{"data": b"model", "cap": 2 * 5 + (1 << 20)}]
    assert r.headers["X-Box-Status"] == "done" and r.headers["X-Box-Exit"] == "0"
    assert r.headers["X-Box-Digest"] == "sha256:box"


def test_launcher_reports_docker_missing_as_503() -> None:
    client = TestClient(create_launcher(runner=_runner(unavailable=True)))
    assert client.post("/rebuild", content=b"model").status_code == 503


@pytest.fixture
def via_launcher(monkeypatch: pytest.MonkeyPatch):
    def use(runner) -> None:
        monkeypatch.setenv(host.LAUNCHER_ENV, "http://box-launcher:8500")
        monkeypatch.setattr(host, "_launcher_client", lambda url: TestClient(create_launcher(runner=runner)))
        monkeypatch.setattr(host.subprocess, "Popen", _no_local_docker)
    return use


def _no_local_docker(*a, **k):
    raise AssertionError("with a launcher set, Defendet must never start Docker itself")


def test_rebuild_through_launcher_is_measured_by_the_defendet(via_launcher, tmp_path: Path) -> None:
    via_launcher(_runner())
    result = run_box(b"model-bytes", tmp_path / "out", source_name="pytorch_model.bin")
    assert result.ok, result.error
    assert result.manifest.box_image_digest == "sha256:box"
    assert result.manifest.source_sha256 == hashlib.sha256(b"model-bytes").hexdigest()
    assert result.tmp_files_created == ["PAYLOAD_RAN"]
    with safe_open(str(result.output), framework="numpy") as f:
        assert list(f.keys()) == ["w"]


def test_launcher_output_that_lies_about_its_manifest_is_not_rebuilt(via_launcher, tmp_path: Path) -> None:
    good = _box_output(b"model-bytes")
    head, _, body = good.partition(b"\n")
    meta = json.loads(head)
    meta["manifest"]["tensors"] = {"w": [9, 9]}
    via_launcher(_runner(raw=json.dumps(meta).encode() + b"\n" + body))
    result = run_box(b"model-bytes", tmp_path / "out")
    assert not result.ok and "manifest" in result.error


def _with_meta(data: bytes, **extra) -> bytes:
    head, _, body = _box_output(data).partition(b"\n")
    meta = json.loads(head)
    meta.update(extra)
    return json.dumps(meta).encode() + b"\n" + body


@pytest.mark.parametrize(("claim", "expected"), [
    ({"output_equal": True}, True), ({"output_equal": False}, False),
    ({}, None), ({"output_equal": "yes"}, None), ({"output_equal": 1}, None),
], ids=["true", "false", "missing", "string", "int"])
def test_output_equal_is_carried_only_when_a_real_bool(via_launcher, tmp_path: Path, claim: dict, expected) -> None:
    via_launcher(_runner(raw=_with_meta(b"m", **claim)))
    result = run_box(b"m", tmp_path / "out")
    assert result.ok, result.error
    assert result.output_equal is expected


def test_a_true_claim_never_helps_an_output_that_does_not_match(via_launcher, tmp_path: Path) -> None:
    head, _, body = _with_meta(b"m", output_equal=True).partition(b"\n")
    meta = json.loads(head)
    meta["manifest"]["tensors"] = {"w": [9, 9]}
    via_launcher(_runner(raw=json.dumps(meta).encode() + b"\n" + body))
    result = run_box(b"m", tmp_path / "out")
    assert not result.ok and result.output_equal is None


@pytest.mark.parametrize(("runner", "error"), [
    (_runner(status="timeout", rc=-9, raw=b""), "box timed out"),
    (_runner(status="too_big", rc=-9, raw=b""), "box output too large"),
    (_runner(rc=1, raw=b""), "box exited 1"),
], ids=["timeout", "too-big", "exit-1"])
def test_launcher_failures_mean_not_rebuilt(via_launcher, tmp_path: Path, runner, error: str) -> None:
    via_launcher(runner)
    result = run_box(b"model-bytes", tmp_path / "out")
    assert not result.ok and result.error == error


@pytest.mark.parametrize("runner", [_runner(unavailable=True), _runner(rc=125, raw=b"")], ids=["503", "docker-rc"])
def test_launcher_without_docker_means_no_box_ran(via_launcher, tmp_path: Path, runner) -> None:
    via_launcher(runner)
    with pytest.raises(BoxUnavailable):
        run_box(b"model-bytes", tmp_path / "out")


def test_unreachable_launcher_means_no_box_ran(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(host.LAUNCHER_ENV, "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setattr(host.subprocess, "Popen", _no_local_docker)
    with pytest.raises(BoxUnavailable):
        run_box(b"model-bytes", tmp_path / "out")
