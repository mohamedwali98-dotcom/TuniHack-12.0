"""A tiny stand-in for the Hugging Face Hub, serving in-memory repos. Owner: Wali.

Used as the model plug's upstream in tests and in the MLOps demo scene, so trapped files never
have to be uploaded anywhere. Implements only what huggingface_hub and the model plug call.
"""

from __future__ import annotations

import hashlib

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse

COMMIT = "a" * 40


def create_fake_hub(repos: dict[str, dict[str, bytes]], commit: str = COMMIT) -> FastAPI:
    app = FastAPI(title="fake hub")

    def info(repo_id: str) -> Response:
        if repo_id not in repos:
            return JSONResponse({"error": "Repository not found"}, status_code=404)
        siblings = [{"rfilename": name} for name in repos[repo_id]]
        return JSONResponse({"id": repo_id, "modelId": repo_id, "sha": commit, "siblings": siblings})

    @app.get("/api/models/{repo_id:path}/revision/{revision}")
    def model_info_rev(repo_id: str, revision: str) -> Response:
        return info(repo_id)

    @app.get("/api/models/{repo_id:path}")
    def model_info(repo_id: str) -> Response:
        return info(repo_id)

    @app.api_route("/{repo_id:path}/resolve/{revision}/{filename:path}", methods=["GET", "HEAD"])
    def resolve(repo_id: str, revision: str, filename: str) -> Response:
        data = repos.get(repo_id, {}).get(filename)
        if data is None:
            return JSONResponse({"error": "Entry not found"}, status_code=404)
        return Response(data, media_type="application/octet-stream",
                        headers={"ETag": f'"{hashlib.sha256(data).hexdigest()}"', "X-Repo-Commit": commit})

    return app
