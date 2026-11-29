# defendet/box — sealed disarm-and-rebuild box for model files

Owner: **Wali**, axis 3 MLOps. Spec: `docs/SPEC.md` §7.6, `docs/PRODUCT.md`. Task list: `docs/plans/wali.md`.
Python packages are handled by the package gate in `defendet/supply/`, not by this box.

A model file the admin chose is still `outside` until this box has rebuilt it and Defendet has
signed it. Any code hidden in a pickle runs only inside the box: no network, no secrets, a
throwaway filesystem.

## Files

- `Dockerfile` → image `defendet-box`: `python:3.11-slim`, CPU-only `torch` + `safetensors`, `rebuild.py`
  copied to `/box/rebuild.py`, runs as user 65534.
- `rebuild.py` (runs inside the box only): read the pickle from stdin, load it, keep only tensors
  from the state dict (drop every non-tensor object), and write to stdout one JSON line (the claimed
  manifest: source/output sha256, tensor shapes, and `output_equal`: the box loads its own safetensors bytes
  back and checks every tensor with `torch.equal`; a fidelity claim shown on the dashboard, never a decision) followed by the `safetensors.torch.save(...)` bytes.
  The payload's own stdout goes to /dev/null. The host re-measures and writes `manifest.json` itself.
- Host side (in `defendet/plugs/model_plug.py` or a `defendet/box/host.py` you create): run the box,
  open the output only with `safetensors.safe_open` (never unpickle on the host), sign the
  manifest with Ed25519 (`cryptography`), key at `secrets/defendet_signing_key` (git-ignored;
  generate on first run), verify on load → `MODEL_SIGNATURE_INVALID` if it fails.

## The box command (spec flags; stdin in, stdout out, no host mount)

```
docker run --rm -i --name defendet-box-<id> --pull never --network none --read-only \
  --tmpfs /tmp:rw,size=64m --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
  --memory 6g --cpus 2 --user 65534:65534 defendet-box python /box/rebuild.py
  stdin: model bytes    stdout: one JSON line (evidence + claimed manifest), then safetensors bytes
```

`defendet/box/host.py:run_box(data, out_dir)` runs it (argument list, no shell), kills the named
container at the timeout (300 s), caps the output (2× input + 1 MB), writes `out_dir/model.safetensors`
itself and re-measures everything. Docker or the image missing raises `BoxUnavailable` (→ DEFENDET_DEGRADED).
No `/in` or `/out` mounts: Windows Defender deletes trapped pickles from the host disk, the untrusted
file should never touch it, and the payload gets no host directory to write to.
Build the image once: `docker build -t defendet-box defendet/box`.

## Demo fixture (harmless)

`eval/fixtures/make_trapped_model.py`: a small state dict plus a pickle object whose `__reduce__`
writes `/tmp/PAYLOAD_RAN` and tries an HTTP request to `http://example.invalid`. Also a
nullifAI-style broken pickle (payload first, stream corrupted after it): picklescan missed this kind
in 2025, and it is the case where the box beats the detector baseline. Show on camera:
marker exists only inside the box tmpfs, the network call fails, the host has no marker, the rebuilt
model gives the same outputs as the clean weights (the dashboard card shows "Same weights: yes" from the box's `output_equal`; or compare tensors with `torch.equal` inside a test
container, or numpy on the host via `safe_open(..., framework="numpy")`).

## Docker socket and the box launcher

Whoever holds `/var/run/docker.sock` controls the host's Docker, so the network-facing Defendet never
holds it. In `docker compose up`, the socket is mounted only on `box_launcher`
(`defendet/box/launcher.py`, `python -m defendet.box.launcher`, port 8500). It does one thing:
`POST /rebuild` with the model bytes runs `box_command` (fixed flags) and returns the box's raw output
with `X-Box-Status`, `X-Box-Exit`, `X-Box-Digest`. The caller cannot set the image, flags, timeout or
output cap. One box at a time; input capped by `DEFENDET_BOX_MAX_INPUT` (2 GiB). The launcher sits only on
the internal network `boxnet` (no published port, no internet) with a read-only filesystem, no
capabilities and no-new-privileges. Defendet gets `DEFENDET_BOX_LAUNCHER_URL=http://box_launcher:8500`
and still parses, re-measures and signs everything itself. Without that variable (running on the
host, `uv run python -m defendet.main`) `run_box` starts the box on local Docker as before.

## Limits to state in the report

PyTorch pickles only (Keras/ONNX later). Docker must be running on the host. The box launcher holds
the Docker socket, so a flaw in the launcher itself would give host control; it takes only model bytes.
