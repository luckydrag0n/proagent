from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import CacheDB
from app.routers.advisors import router as advisors_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = CacheDB()
    await db.init()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Advisor Intel Agent API",
        version="1.0.0",
        description="Local 4-layer PhD advisor intelligence pipeline with verified evidence chains.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(advisors_router)
    return app


app = create_app()
