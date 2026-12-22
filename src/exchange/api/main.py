"""FastAPI application factory.

Creates the schema on startup (adequate for this exercise; a production system
would use Alembic migrations) and mounts the routes.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from exchange.infra.db import create_schema

from .routes import router as orders_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_schema()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Mini Stock Exchange",
        version="0.1.0",
        description="Receives broker orders and matches them on submit.",
        lifespan=lifespan,
    )

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(orders_router)
    return app


app = create_app()
