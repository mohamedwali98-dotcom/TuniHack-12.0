"""Sealed box (W2). The Docker tests skip unless Docker runs and `docker build -t shield-box shield/box` was done."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from safetensors import safe_open
from safetensors.numpy import load

from shield.box.host import IMAGE, box_command, run_box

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


@pytest.mark.parametrize("flags", SEALING_FLAGS + [["--pull", "never"], ["--name", "shield-box-x"]], ids=lambda f: f[0])
def test_box_command_seals_the_container(flags: list[str]) -> None:
    cmd = box_command("shield-box-x")
    assert any(cmd[i : i + len(flags)] == flags for i in range(len(cmd))), cmd


def test_box_command_uses_stdin_and_stdout_and_mounts_nothing() -> None:
    cmd = box_command("shield-box-x")
    assert "-i" in cmd
    assert "-v" not in cmd and "--mount" not in cmd and not any(":/" in a for a in cmd)
    assert cmd[-3:] == [IMAGE, "python", "/box/rebuild.py"]


def _box_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    r = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True)
    return r.returncode == 0


needs_box = pytest.mark.skipif(not _box_ready(), reason="needs Docker and `docker build -t shield-box shield/box`")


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
    from shield.box.host import BoxUnavailable

    with pytest.raises(BoxUnavailable):
        run_box(b"x", tmp_path / "out", image="shield-box-image-that-does-not-exist")


@needs_box
def test_broken_pickle_is_not_rebuilt_and_host_stays_clean(fixtures: dict[str, bytes], tmp_path: Path) -> None:
    result = run_box(fixtures["broken"], tmp_path / "out")

    assert not result.ok
    assert result.output is None
    assert not Path("/tmp/PAYLOAD_RAN").exists()
