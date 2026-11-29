"""Model plug (W3): HF mirror routes, sealed rebuild, Ed25519 signing, verify on every serve."""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
import pytest
import uvicorn
from fastapi.testclient import TestClient
from safetensors.numpy import load, save, save_file

from eval.fixtures.fake_hub import COMMIT, create_fake_hub
from defendet.box.host import BoxResult, sha256_file
from defendet.box.signing import load_or_create_key, sign_manifest, verify_manifest
from defendet.core.models import BoxManifest, DefendetEvent
from defendet.plugs.model_plug import HubUpstream, create_app, load_reviewed, rebuilt_name

REPO = "demo-bank/credit-scorer"
CONFIG = b'{"model_type": "linear"}'
PICKLE = b"PICKLE-BYTES"  # opaque to the plug: only the (fake) box reads it
BROKEN = b"BROKEN-PICKLE"
WEIGHTS = {"w": np.arange(4, dtype=np.float32)}


def fake_rebuild(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
    """Stands in for run_box (Docker): rebuilds anything except BROKEN into WEIGHTS."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if data == BROKEN:
        return BoxResult(ok=False, error="box exited 1")
    out = out_dir / "model.safetensors"
    save_file(WEIGHTS, str(out))
    manifest = BoxManifest(source_file=source_name, source_sha256=hashlib.sha256(data).hexdigest(),
                           output_sha256=sha256_file(out), tensors={"w": [4]}, box_image_digest="sha256:fake",
                           created_at=datetime.now(timezone.utc))
    return BoxResult(ok=True, manifest=manifest, output=out)


class CountingUpstream(HubUpstream):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fetched: list[str] = []

    async def file(self, repo_id: str, revision: str, filename: str) -> bytes:
        self.fetched.append(filename)
        return await super().file(repo_id, revision, filename)


def _app(tmp_path: Path, files: dict[str, bytes], events: list[DefendetEvent] | None = None, rebuild=fake_rebuild,
         upstream: HubUpstream | None = None, reviewed: dict | None = None):
    hub = create_fake_hub({REPO: files})
    upstream = upstream or HubUpstream("http://hub.test", transport=httpx.ASGITransport(app=hub))
    on_event = events.append if events is not None else (lambda e: None)
    return create_app(upstream=upstream, rebuild=rebuild, cache_dir=tmp_path / "cache",
                      key_path=tmp_path / "secrets" / "key", on_event=on_event, explanations={},
                      reviewed=reviewed or {})


@pytest.fixture
def files() -> dict[str, bytes]:
    return {"config.json": CONFIG, "pytorch_model.bin": PICKLE, "modeling_evil.py": b"import os"}


# --- signing ---------------------------------------------------------------------------------


def test_signed_manifest_verifies_and_any_change_breaks_it(tmp_path: Path) -> None:
    key = load_or_create_key(tmp_path / "key")
    m = BoxManifest(source_file="pytorch_model.bin", source_sha256="1" * 64, output_sha256="2" * 64,
                    tensors={"w": [4]}, box_image_digest="sha256:x", created_at=datetime.now(timezone.utc))
    signed = sign_manifest(m, key)

    assert verify_manifest(signed, key.public_key())
    assert not verify_manifest(signed.model_copy(update={"output_sha256": "3" * 64}), key.public_key())
    assert not verify_manifest(m, key.public_key())  # unsigned


def test_key_is_created_once_and_reused(tmp_path: Path) -> None:
    a = load_or_create_key(tmp_path / "secrets" / "key")
    b = load_or_create_key(tmp_path / "secrets" / "key")
    assert a.public_key().public_bytes_raw() == b.public_key().public_bytes_raw()


# --- names and listing -----------------------------------------------------------------------


@pytest.mark.parametrize("name, rebuilt", [
    ("pytorch_model.bin", "model.safetensors"),
    ("weights.pt", "weights.safetensors"),
    ("sub/net.ckpt", "sub/net.safetensors"),
])
def test_rebuilt_name(name: str, rebuilt: str) -> None:
    assert rebuilt_name(name) == rebuilt


def test_listing_offers_the_rebuilt_file_and_hides_pickles_and_code(tmp_path: Path, files) -> None:
    client = TestClient(_app(tmp_path, files))
    for path in (f"/api/models/{REPO}", f"/api/models/{REPO}/revision/main"):
        info = client.get(path).json()
        assert sorted(s["rfilename"] for s in info["siblings"]) == ["config.json", "model.safetensors"]
        assert info["sha"] == COMMIT


def test_tree_listing_offers_the_same_safe_files(tmp_path: Path, files) -> None:
    r = TestClient(_app(tmp_path, files)).get(f"/api/models/{REPO}/tree/{COMMIT}", params={"recursive": "true"})
    assert r.status_code == 200
    assert sorted(e["path"] for e in r.json() if e["type"] == "file") == ["config.json", "model.safetensors"]


# --- serving ---------------------------------------------------------------------------------


def test_json_passes_through_unchanged(tmp_path: Path, files) -> None:
    r = TestClient(_app(tmp_path, files)).get(f"/{REPO}/resolve/main/config.json")
    assert r.status_code == 200
    assert r.content == CONFIG
    assert r.headers["etag"] == f'"{hashlib.sha256(CONFIG).hexdigest()}"'
    assert r.headers["x-repo-commit"] == COMMIT


# --- reviewed hashes (the bank's admin pins the bytes it reviewed) ---------------------------


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


REVIEWED_ST = save(WEIGHTS)
CHANGED_ST = save({"w": WEIGHTS["w"] + 1})


@pytest.mark.parametrize("upstream_bytes, status", [(REVIEWED_ST, 200), (CHANGED_ST, 403)])
def test_pinned_file_is_served_only_with_the_reviewed_bytes(tmp_path: Path, upstream_bytes: bytes, status: int) -> None:
    events: list[DefendetEvent] = []
    app = _app(tmp_path, {"config.json": CONFIG, "model.safetensors": upstream_bytes}, events,
               reviewed={REPO: {"model.safetensors": _sha(REVIEWED_ST)}})
    r = TestClient(app).get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == status
    if status == 200:
        assert r.content == REVIEWED_ST
    else:
        assert r.json()["reason_codes"] == ["MODEL_NOT_REVIEWED"] and CHANGED_ST not in r.content
        assert [e.payload["reason_codes"] for e in events] == [["MODEL_NOT_REVIEWED"]]


def test_unpinned_files_keep_the_default_rules(tmp_path: Path) -> None:
    app = _app(tmp_path, {"config.json": CONFIG, "model.safetensors": CHANGED_ST},
               reviewed={"other/repo": {"model.safetensors": _sha(REVIEWED_ST)}})
    assert TestClient(app).get(f"/{REPO}/resolve/main/model.safetensors").status_code == 200


def test_pinned_pickle_is_not_rebuilt_when_its_bytes_changed(tmp_path: Path, files) -> None:
    rebuilt: list[bytes] = []

    def counting_rebuild(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        rebuilt.append(data)
        return fake_rebuild(data, out_dir, source_name=source_name)

    app = _app(tmp_path, files, rebuild=counting_rebuild, reviewed={REPO: {"pytorch_model.bin": _sha(b"reviewed")}})
    r = TestClient(app).get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 403 and r.json()["reason_codes"] == ["MODEL_NOT_REVIEWED"]
    assert rebuilt == []


def test_reviewed_hashes_load_from_yaml(tmp_path: Path) -> None:
    path = tmp_path / "reviewed_models.yaml"
    assert load_reviewed(path) == {}  # no file: nothing pinned
    path.write_text(f"{REPO}:\n  model.safetensors: {_sha(REVIEWED_ST)}\n", encoding="utf-8")
    assert load_reviewed(path) == {REPO: {"model.safetensors": _sha(REVIEWED_ST)}}
    path.write_text(f"{REPO}:\n  model.safetensors: not-a-hash\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_reviewed(path)


@pytest.mark.parametrize("name", ["pytorch_model.bin", "modeling_evil.py"])
def test_pickle_and_code_are_never_served_as_is(tmp_path: Path, files, name: str) -> None:
    r = TestClient(_app(tmp_path, files)).get(f"/{REPO}/resolve/main/{name}")
    assert r.status_code == 403
    assert r.json()["reason_codes"] == ["MODEL_NOT_REBUILT"]
    assert PICKLE not in r.content


def test_rebuilt_model_is_served_with_hub_headers(tmp_path: Path, files) -> None:
    events: list[DefendetEvent] = []
    client = TestClient(_app(tmp_path, files, events))

    head = client.head(f"/{REPO}/resolve/main/model.safetensors")
    got = client.get(f"/{REPO}/resolve/main/model.safetensors")

    assert head.status_code == got.status_code == 200
    assert {k: v.tolist() for k, v in load(got.content).items()} == {"w": [0.0, 1.0, 2.0, 3.0]}
    sha = hashlib.sha256(got.content).hexdigest()
    for r in (head, got):
        assert r.headers["etag"] == f'"{sha}"'
        assert r.headers["x-repo-commit"] == COMMIT
        assert r.headers["content-length"] == str(len(got.content))
    box = [e for e in events if e.kind == "model_box"]
    assert box and box[-1].payload["signature_ok"] is True and box[-1].payload["axis"] == "mlops"
    assert PICKLE.decode() not in json.dumps([e.payload for e in events])


@pytest.mark.parametrize("claimed", [True, False, None])
def test_model_box_event_carries_the_boxs_output_equal(tmp_path: Path, files, claimed) -> None:
    def rebuild(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        return fake_rebuild(data, out_dir, source_name=source_name).model_copy(update={"output_equal": claimed})

    events: list[DefendetEvent] = []
    r = TestClient(_app(tmp_path, files, events, rebuild=rebuild)).get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 200  # a fidelity indicator never changes what is served
    box = [e for e in events if e.kind == "model_box"]
    assert box and box[-1].payload["output_equal"] is claimed


def test_a_rebuild_kept_from_before_a_restart_is_shown_once(tmp_path: Path, files) -> None:
    """After a restart the rebuild comes from the disk cache; the dashboard showed nothing for it."""
    first: list[DefendetEvent] = []
    TestClient(_app(tmp_path, files, first)).get(f"/{REPO}/resolve/main/model.safetensors")
    events: list[DefendetEvent] = []
    client = TestClient(_app(tmp_path, files, events))  # same cache and key: Defendet restarted
    for _ in range(2):  # the hub client sends HEAD then GET: still one event
        assert client.head(f"/{REPO}/resolve/main/model.safetensors").status_code == 200
        assert client.get(f"/{REPO}/resolve/main/model.safetensors").status_code == 200
    assert [e.payload["from_cache"] for e in first] == [False]
    assert [(e.kind, e.payload["verdict"], e.payload["from_cache"], e.payload["signature_ok"]) for e in events] == [
        ("model_box", "rebuilt", True, True)]


def test_model_that_cannot_be_rebuilt_is_refused(tmp_path: Path, files) -> None:
    files["pytorch_model.bin"] = BROKEN
    r = TestClient(_app(tmp_path, files)).get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 403
    assert r.json()["reason_codes"] == ["MODEL_NOT_REBUILT"]


@pytest.mark.parametrize("tamper", ["manifest", "weights"])
def test_tampered_cache_is_refused_with_signature_invalid(tmp_path: Path, files, tamper: str) -> None:
    client = TestClient(_app(tmp_path, files))
    assert client.get(f"/{REPO}/resolve/main/model.safetensors").status_code == 200
    entry = next(p for p in (tmp_path / "cache").iterdir() if p.is_dir())
    if tamper == "manifest":
        m = json.loads((entry / "manifest.json").read_text())
        m["tensors"] = {"w": [5]}
        (entry / "manifest.json").write_text(json.dumps(m))
    else:
        save_file({"w": np.zeros(4, dtype=np.float32)}, str(entry / "model.safetensors"))

    r = client.get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 403
    assert r.json()["reason_codes"] == ["MODEL_SIGNATURE_INVALID"]


INDEX_TO_PICKLES = json.dumps({"weight_map": {"w": "model-00001.json", "b": "shard.SAFETENSORS"}}).encode()


@pytest.mark.parametrize("name, data", [
    ("model.safetensors.index.json", INDEX_TO_PICKLES),          # an index pointing loaders at non-safetensors shards
    ("model-00001.json", PICKLE),                                 # pickle bytes under a pass-through name
    ("shard.SAFETENSORS", PICKLE),
    ("model.safetensors", PICKLE),
])
def test_pass_through_files_must_be_what_their_name_says(tmp_path: Path, name: str, data: bytes) -> None:
    r = TestClient(_app(tmp_path, {"config.json": CONFIG, name: data})).get(f"/{REPO}/resolve/main/{name}")
    assert r.status_code == 403
    assert r.json()["reason_codes"] == ["MODEL_NOT_REBUILT"]


def test_valid_safetensors_index_passes(tmp_path: Path) -> None:
    index = json.dumps({"weight_map": {"w": "model-00001-of-00001.safetensors"}}).encode()
    r = TestClient(_app(tmp_path, {"model.safetensors.index.json": index})).get(
        f"/{REPO}/resolve/main/model.safetensors.index.json")
    assert r.status_code == 200 and r.content == index


def test_upstream_is_asked_for_exactly_the_requested_file(tmp_path: Path) -> None:
    files = {"config.json": CONFIG, "config.json#.json": b'{"other": 1}'}
    r = TestClient(_app(tmp_path, files)).get(f"/{REPO}/resolve/main/config.json%23.json")
    assert r.status_code == 200 and r.content == b'{"other": 1}'


@pytest.mark.parametrize("upstream, path, reviewed, code", [
    ({"pytorch_model.bin": BROKEN}, "model.safetensors", None, "MODEL_NOT_REBUILT"),  # the box could not rebuild it
    ({"pytorch_model.bin": PICKLE}, "pytorch_model.bin", None, "MODEL_NOT_REBUILT"),  # the pickle asked for as-is
    ({"modeling_evil.py": b"import os"}, "modeling_evil.py", None, "MODEL_NOT_REBUILT"),  # code is never served
    ({"model.safetensors": PICKLE}, "model.safetensors", None, "MODEL_NOT_REBUILT"),  # not what its name says
    ({"model.safetensors": CHANGED_ST}, "model.safetensors", {REPO: {"model.safetensors": _sha(REVIEWED_ST)}},
     "MODEL_NOT_REVIEWED"),
])
def test_every_refusal_reaches_the_dashboard_as_a_refuse_decision(tmp_path: Path, upstream: dict, path: str,
                                                                   reviewed: dict | None, code: str) -> None:
    """The dashboard shows model_box events as rebuilt: a refusal must never be one (it read as REBUILT)."""
    events: list[DefendetEvent] = []
    r = TestClient(_app(tmp_path, {"config.json": CONFIG, **upstream}, events, reviewed=reviewed)).get(
        f"/{REPO}/resolve/main/{path}")
    assert r.status_code == 403
    assert [(e.kind, e.payload["axis"], e.payload["verdict"], e.payload["reason_codes"]) for e in events] == [
        ("decision", "mlops", "refuse", [code])]
    assert events[0].payload["tool"].startswith(REPO) and events[0].payload["explanation"]


def test_signature_failure_event_does_not_claim_a_box_ran(tmp_path: Path, files) -> None:
    events: list[DefendetEvent] = []
    client = TestClient(_app(tmp_path, files, events))
    client.get(f"/{REPO}/resolve/main/model.safetensors")
    entry = next(p for p in (tmp_path / "cache").iterdir() if p.is_dir())
    save_file({"w": np.zeros(4, dtype=np.float32)}, str(entry / "model.safetensors"))

    client.get(f"/{REPO}/resolve/main/model.safetensors")

    last = events[-1].payload
    assert last["reason_codes"] == ["MODEL_SIGNATURE_INVALID"]
    assert last["payload_contained"] is None and last["network_blocked"] is None


def test_cached_rebuild_is_served_without_downloading_the_pickle_again(tmp_path: Path, files) -> None:
    hub = create_fake_hub({REPO: files})
    upstream = CountingUpstream("http://hub.test", transport=httpx.ASGITransport(app=hub))
    client = TestClient(_app(tmp_path, files, upstream=upstream))

    for _ in range(2):
        assert client.head(f"/{REPO}/resolve/main/model.safetensors").status_code == 200
        assert client.get(f"/{REPO}/resolve/main/model.safetensors").status_code == 200

    assert upstream.fetched.count("pytorch_model.bin") == 1


async def test_one_box_runs_at_a_time(tmp_path: Path) -> None:
    running, peak = 0, 0

    def slow_rebuild(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        time.sleep(0.3)
        running -= 1
        return fake_rebuild(data, out_dir, source_name=source_name)

    files = {"a.pt": b"A", "b.pt": b"B", "c.pt": b"C"}
    app = _app(tmp_path, files, rebuild=slow_rebuild)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://plug") as client:
        import asyncio

        rs = await asyncio.gather(*(client.get(f"/{REPO}/resolve/main/{n}.safetensors") for n in "abc"))
    assert [r.status_code for r in rs] == [200, 200, 200]
    assert peak == 1


def test_box_unavailable_degrades_to_refusal(tmp_path: Path, files) -> None:
    def no_docker(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        raise FileNotFoundError("docker")

    r = TestClient(_app(tmp_path, files, rebuild=no_docker)).get(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 503
    assert r.json()["reason_codes"] == ["DEFENDET_DEGRADED"]


# --- the real client -------------------------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def plug_url(tmp_path: Path, files):
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(_app(tmp_path, files), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=5)


def test_huggingface_hub_client_gets_only_safe_files(plug_url: str, tmp_path: Path) -> None:
    hf = pytest.importorskip("huggingface_hub")
    cache = tmp_path / "hf"

    # snapshot first, into an empty cache: a failed listing can't fall back to locally cached files
    snapshot = Path(hf.snapshot_download(REPO, endpoint=plug_url, cache_dir=cache))
    path = hf.hf_hub_download(REPO, "model.safetensors", endpoint=plug_url, cache_dir=tmp_path / "hf2")

    assert load(Path(path).read_bytes())["w"].tolist() == [0.0, 1.0, 2.0, 3.0]
    assert sorted(p.name for p in snapshot.iterdir()) == ["config.json", "model.safetensors"]


# --- the real box behind the plug (skips without Docker + defendet-box image) --------------------


def _box_ready() -> bool:
    import shutil
    import subprocess

    from defendet.box.host import IMAGE

    return shutil.which("docker") is not None and subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


@pytest.mark.skipif(not _box_ready(), reason="needs Docker and `docker build -t defendet-box defendet/box`")
def test_trapped_pickle_reaches_the_client_only_as_rebuilt_clean_weights(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    from eval.fixtures.make_trapped_model import make_all
    from defendet.box.host import run_box

    fx = make_all()
    app = _app(tmp_path, {"config.json": CONFIG, "pytorch_model.bin": fx["trapped"]}, rebuild=run_box)

    r = TestClient(app).get(f"/{REPO}/resolve/main/model.safetensors")

    assert r.status_code == 200, r.text
    rebuilt, clean = load(r.content), load(fx["clean_reference"])
    assert rebuilt.keys() == clean.keys() and all(np.array_equal(rebuilt[k], clean[k]) for k in clean)
    assert not Path("/tmp/PAYLOAD_RAN").exists()


# --- first pull: background rebuild, bounded wait, retry status ------------------------------


class GatedRebuild:
    """A fake box that counts its runs and finishes only when the test lets it."""

    def __init__(self, open_: bool = False):
        self.runs: list[str] = []
        self.gate = threading.Event()
        if open_:
            self.gate.set()

    def __call__(self, data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        self.runs.append(source_name)
        assert self.gate.wait(timeout=20)
        return fake_rebuild(data, out_dir, source_name=source_name)


def _client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://plug")


async def _until(cond, timeout: float = 5.0) -> None:
    import asyncio

    end = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < end, "timed out"
        await asyncio.sleep(0.02)


def _fast_app(tmp_path: Path, files, rebuild, wait: float, **kw):
    return create_app(upstream=HubUpstream("http://hub.test", transport=httpx.ASGITransport(app=create_fake_hub({REPO: files}))),
                      rebuild=rebuild, cache_dir=tmp_path / "cache", key_path=tmp_path / "secrets" / "key",
                      on_event=lambda e: None, explanations={}, reviewed=kw.pop("reviewed", {}), rebuild_wait=wait, **kw)


async def test_concurrent_head_and_get_share_one_rebuild(tmp_path: Path, files) -> None:
    import asyncio

    box = GatedRebuild()
    async with _client(_fast_app(tmp_path, files, box, wait=10)) as client:
        calls = [client.head(f"/{REPO}/resolve/main/model.safetensors"), client.get(f"/{REPO}/resolve/main/model.safetensors"),
                 client.head(f"/{REPO}/resolve/main/model.safetensors")]
        pending = asyncio.gather(*calls)
        await _until(lambda: box.runs)
        box.gate.set()
        rs = await pending
    assert [r.status_code for r in rs] == [200, 200, 200]
    assert box.runs == ["pytorch_model.bin"]
    assert rs[0].headers["etag"] == rs[1].headers["etag"] and rs[1].content[:8] != PICKLE[:8]


async def test_slow_rebuild_answers_retry_status_then_the_real_file(tmp_path: Path, files) -> None:
    box = GatedRebuild()
    async with _client(_fast_app(tmp_path, files, box, wait=0.3)) as client:
        t0 = time.monotonic()
        for method in ("head", "get"):  # while the box runs, HEAD and GET both ask the client to retry
            r = await client.request(method.upper(), f"/{REPO}/resolve/main/model.safetensors")
            assert r.status_code == 503 and r.headers["retry-after"].isdigit()
            assert method == "head" or r.json() == {"error": "This model file is being rebuilt in the sealed box; retry shortly."}
            assert PICKLE not in r.content
        assert time.monotonic() - t0 < 3  # bounded: nothing waits for the whole rebuild
        box.gate.set()
        await _until(lambda: (tmp_path / "cache").exists() and any((tmp_path / "cache").glob("*/manifest.json")))
        head = await client.head(f"/{REPO}/resolve/main/model.safetensors")
        got = await client.get(f"/{REPO}/resolve/main/model.safetensors")
    assert head.status_code == got.status_code == 200
    real = (next((tmp_path / "cache").glob("*/model.safetensors"))).read_bytes()
    assert got.content == real
    assert head.headers["content-length"] == str(len(real))  # HEAD reports the rebuilt size, never a guess
    assert head.headers["etag"] == f'"{hashlib.sha256(real).hexdigest()}"'
    assert box.runs == ["pytorch_model.bin"]


async def test_fast_rebuild_answers_the_first_head_directly(tmp_path: Path, files) -> None:
    box = GatedRebuild(open_=True)
    async with _client(_fast_app(tmp_path, files, box, wait=8)) as client:
        r = await client.head(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 200 and int(r.headers["content-length"]) > 0


async def test_listing_a_pickle_repo_starts_the_rebuild_in_the_background(tmp_path: Path, files) -> None:
    box = GatedRebuild(open_=True)
    async with _client(_fast_app(tmp_path, files, box, wait=8)) as client:
        listing = await client.get(f"/api/models/{REPO}")
        assert listing.status_code == 200
        await _until(lambda: any((tmp_path / "cache").glob("*/manifest.json")) if (tmp_path / "cache").exists() else False)
        r = await client.head(f"/{REPO}/resolve/main/model.safetensors")
    assert r.status_code == 200
    assert box.runs == ["pytorch_model.bin"]  # the listing's rebuild served the later HEAD


def test_startup_rebuilds_the_pinned_pickles_only(tmp_path: Path) -> None:
    box = GatedRebuild(open_=True)
    files = {"config.json": CONFIG, "pytorch_model.bin": PICKLE, "other.pt": b"OTHER"}
    pins = {REPO: {"pytorch_model.bin": _sha(PICKLE)}, "missing/repo": {"pytorch_model.bin": _sha(PICKLE)}}
    app = _fast_app(tmp_path, files, box, wait=8, reviewed=pins)
    with TestClient(app) as client:  # entering runs startup: it must not wait for the rebuild
        end = time.monotonic() + 10
        while not list((tmp_path / "cache").glob("*/manifest.json")) and time.monotonic() < end:
            time.sleep(0.05)
        assert box.runs == ["pytorch_model.bin"]  # a pin for a repo the hub lacks only logs
        assert client.get("/healthz").json()["ok"] is True
        assert client.head(f"/{REPO}/resolve/main/model.safetensors").status_code == 200
    assert box.runs == ["pytorch_model.bin"]


def test_startup_survives_a_malformed_pin_file(tmp_path: Path, files, monkeypatch) -> None:
    def malformed():
        raise ValueError("bad pins")

    monkeypatch.setattr("defendet.plugs.model_plug.load_reviewed", malformed)
    app = create_app(upstream=HubUpstream("http://hub.test", transport=httpx.ASGITransport(app=create_fake_hub({REPO: files}))),
                     rebuild=fake_rebuild, cache_dir=tmp_path / "cache", key_path=tmp_path / "secrets" / "key",
                     on_event=lambda e: None, explanations={}, reviewed=None)
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200


def test_a_refused_rebuild_is_not_run_again_by_client_retries(tmp_path: Path, files) -> None:
    files["pytorch_model.bin"] = BROKEN
    events: list[DefendetEvent] = []
    runs: list[int] = []

    def counting(data: bytes, out_dir: Path, *, source_name: str) -> BoxResult:
        runs.append(1)
        return fake_rebuild(data, out_dir, source_name=source_name)

    client = TestClient(_app(tmp_path, files, events, rebuild=counting))
    codes = [client.head(f"/{REPO}/resolve/main/model.safetensors").status_code for _ in range(3)]
    assert codes == [403, 403, 403] and len(runs) == 1
    assert [e.payload["reason_codes"] for e in events] == [["MODEL_NOT_REBUILT"]]


@pytest.fixture
def slow_plug_url(tmp_path: Path, files, monkeypatch):
    monkeypatch.setattr("defendet.plugs.model_plug.RETRY_AFTER", 0)  # the client sleeps Retry-After + 1 s
    box = GatedRebuild()
    threading.Timer(1.5, box.gate.set).start()  # the box needs 1.5 s, longer than the plug's wait
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(_fast_app(tmp_path, files, box, wait=0.4), host="127.0.0.1", port=port,
                                           log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", box
    box.gate.set()
    server.should_exit = True
    t.join(timeout=5)


def test_huggingface_hub_client_retries_the_rebuild_status_and_passes_its_size_check(slow_plug_url, tmp_path: Path, caplog) -> None:
    hf = pytest.importorskip("huggingface_hub")
    url, box = slow_plug_url
    path = hf.hf_hub_download(REPO, "model.safetensors", endpoint=url, cache_dir=tmp_path / "hf")
    assert load(Path(path).read_bytes())["w"].tolist() == [0.0, 1.0, 2.0, 3.0]
    assert box.runs == ["pytorch_model.bin"]
    assert "HTTP Error 503" in caplog.text  # the client asked again by itself, as the plug told it to
