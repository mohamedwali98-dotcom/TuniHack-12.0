"""Box launcher: the only service that holds the Docker socket. Owner: Wali.

It does one thing: run the sealed box (defendet/box/host.py `box_command`, fixed flags) on the bytes it
is sent, and hand back the box's raw output. The caller cannot choose the image, the flags, the
timeout or the output cap; query strings and headers are ignored. It trusts nothing it returns:
Defendet parses, re-measures and signs the output itself. In compose it sits on an internal network
with no published port, so only Defendet can reach it.

    python -m defendet.box.launcher          # listens on :8500 (DEFENDET_BOX_LAUNCHER_PORT)
"""

from __future__ import annotations

import asyncio
import os
import threading
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from defendet.box.host import BoxRun, BoxUnavailable, output_cap, run_container

MAX_INPUT = int(os.environ.get("DEFENDET_BOX_MAX_INPUT", str(2 << 30)))  # bytes per model file
SLOTS = 1  # one box at a time: each may use 6 GB and 2 CPUs

Runner = Callable[..., BoxRun]  # (data, *, cap) -> BoxRun


def create_app(*, runner: Runner = run_container, max_input: int = MAX_INPUT) -> FastAPI:
    app = FastAPI(title="defendet box launcher", docs_url=None, redoc_url=None, openapi_url=None)
    slots = threading.BoundedSemaphore(SLOTS)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"ok": True, "plug": "box_launcher"}

    @app.post("/rebuild")
    async def rebuild(request: Request) -> Response:
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > max_input:
            return JSONResponse({"error": "model file too large"}, status_code=413)
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > max_input:
                return JSONResponse({"error": "model file too large"}, status_code=413)
            chunks.append(chunk)
        data = b"".join(chunks)
        if not data:
            return JSONResponse({"error": "empty model file"}, status_code=400)

        def work() -> BoxRun:
            with slots:
                return runner(data, cap=output_cap(len(data)))

        try:
            run = await asyncio.to_thread(work)
        except BoxUnavailable as exc:
            return JSONResponse({"error": str(exc)}, status_code=503)
        return Response(run.raw, media_type="application/octet-stream",
                        headers={"X-Box-Status": run.status, "X-Box-Exit": str(run.rc), "X-Box-Digest": run.digest})

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host=os.environ.get("DEFENDET_BOX_LAUNCHER_HOST", "0.0.0.0"),
                port=int(os.environ.get("DEFENDET_BOX_LAUNCHER_PORT", "8500")), log_level="info")


if __name__ == "__main__":
    main()
