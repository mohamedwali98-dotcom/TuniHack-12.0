"""A tiny stand-in for PyPI, serving in-memory release files. Owner: Wali.

Used as the model plug's PyPI upstream in tests and in the MLOps package scene, so poisoned replicas
never have to be uploaded anywhere. Implements only what the shield's index reads: the PEP 691 JSON
listing (like pypi.org/simple) and the files (like files.pythonhosted.org).
"""

from __future__ import annotations

import hashlib

from fastapi import FastAPI, Response


def create_fake_pypi(projects: dict[str, dict[str, bytes]], base: str = "http://pypi.test") -> FastAPI:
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
