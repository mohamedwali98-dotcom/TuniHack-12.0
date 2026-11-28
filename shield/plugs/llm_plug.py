"""LLM plug (SPEC 7.1), port 8100. Owner: Faouzi."""

from fastapi import FastAPI

app = FastAPI(title="shield llm plug")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "llm"}
