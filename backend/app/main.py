from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api.routes import analytics, chat
from app.db.session import dispose_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


app = FastAPI(
    title="Radar APS API",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(analytics.router)
app.include_router(analytics.router, prefix="/api/v1/analytics")
app.include_router(chat.router)
app.include_router(chat.router, prefix="/api/v1/chat")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
