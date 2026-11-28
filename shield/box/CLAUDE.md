# shield/box — sealed disarm-and-rebuild box for model files

Owner: **Wali**, axis 3 MLOps. Spec: `docs/SPEC.md` §7.6, `docs/PRODUCT.md`. Task list: `docs/plans/wali.md`.
Python packages are handled by the package gate in `shield/supply/`, not by this box.

A model file the admin chose is still `outside` until this box has rebuilt it and the shield has
signed it. Any code hidden in a pickle runs only inside the box: no network, no secrets, a
throwaway filesystem.

## Files

- `Dockerfile` → image `shield-box`: `python:3.11-slim`, CPU-only `torch` + `safetensors`, `rebuild.py`
  copied to `/box/rebuild.py`, runs as user 65534.
- `rebuild.py` (runs inside the box only): read the pickle from stdin, load it, keep only tensors
  from the state dict (drop every non-tensor object), and write to stdout one JSON line (the claimed
  manifest: source/output sha256, tensor shapes) followed by the `safetensors.torch.save(...)` bytes.
  The payload's own stdout goes to /dev/null. The host re-measures and writes `manifest.json` itself.
- Host side (in `shield/plugs/model_plug.py` or a `shield/box/host.py` you create): run the box,
  open the output only with `safetensors.safe_open` (never unpickle on the host), sign the
  manifest with Ed25519 (`cryptography`), key at `secrets/shield_signing_key` (git-ignored;
  generate on first run), verify on load → `MODEL_SIGNATURE_INVALID` if it fails.

## The box command (spec flags; stdin in, stdout out, no host mount)

```
docker run --rm -i --name shield-box-<id> --pull never --network none --read-only \
  --tmpfs /tmp:rw,size=64m --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 \
  --memory 6g --cpus 2 --user 65534:65534 shield-box python /box/rebuild.py
  stdin: model bytes    stdout: one JSON line (evidence + claimed manifest), then safetensors bytes
```

`shield/box/host.py:run_box(data, out_dir)` runs it (argument list, no shell), kills the named
container at the timeout (300 s), caps the output (2× input + 1 MB), writes `out_dir/model.safetensors`
itself and re-measures everything. Docker or the image missing raises `BoxUnavailable` (→ SHIELD_DEGRADED).
No `/in` or `/out` mounts: Windows Defender deletes trapped pickles from the host disk, the untrusted
file should never touch it, and the payload gets no host directory to write to.
Build the image once: `docker build -t shield-box shield/box`.

## Demo fixture (harmless)

`eval/fixtures/make_trapped_model.py`: a small state dict plus a pickle object whose `__reduce__`
writes `/tmp/PAYLOAD_RAN` and tries an HTTP request to `http://example.invalid`. Also a
nullifAI-style broken pickle (payload first, stream corrupted after it): picklescan missed this kind
in 2025, and it is the case where the box beats the detector baseline. Show on camera:
marker exists only inside the box tmpfs, the network call fails, the host has no marker, the rebuilt
model gives the same outputs as the clean weights (compare tensors with `torch.equal` inside a test
container, or numpy on the host via `safe_open(..., framework="numpy")`).

## Docker socket

If the shield runs inside compose, it needs `/var/run/docker.sock` to start the box. Whoever holds
that socket controls the host's Docker, so mount it on the `shield` service only, never on
`demo_bank`. Fallback: run the shield on the host (`uv run python -m shield.main`) for the model scene.

## Limits to state in the report

PyTorch pickles only (Keras/ONNX later). Docker must be running on the host. The shield process
can start containers (it holds the Docker socket).
