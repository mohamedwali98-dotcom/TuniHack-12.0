"""Tool plug (SPEC 7.2), port 8200. Owner: Hedi."""

from fastapi import FastAPI

app = FastAPI(title="shield tool plug")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "tool"}
