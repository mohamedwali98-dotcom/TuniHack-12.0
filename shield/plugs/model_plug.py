"""Model plug (SPEC 7.6), port 8300. Owner: Wali."""

from fastapi import FastAPI

app = FastAPI(title="shield model plug")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "model"}
