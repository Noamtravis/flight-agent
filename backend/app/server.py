"""HTTP API: POST /api/search streams agent events as Server-Sent Events."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import run_agent
from .config import settings

app = FastAPI(title="Flight Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class SearchBody(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=10)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "mock_flights": settings.mock_flights, "model": settings.model}


@app.post("/api/search")
async def search(body: SearchBody) -> StreamingResponse:
    async def stream():
        async for event in run_agent([m.model_dump() for m in body.messages]):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Serve the built React app (frontend/dist) when it exists: one process for the demo.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")
