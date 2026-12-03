from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import PROJECT_ROOT, get_settings
from app.db import CacheDB
from app.routers.advisors import router as advisors_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = CacheDB()
    await db.init()
    yield


def _find_frontend_dist() -> Path | None:
    candidates = [
        PROJECT_ROOT / "frontend" / "dist",
        Path("/app/frontend/dist"),
    ]
    for path in candidates:
        if (path / "index.html").is_file():
            return path
    return None


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Advisor Intel Agent API",
        version="1.0.0",
        description="4-layer PhD advisor intelligence pipeline with verified evidence chains.",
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

    # Serve built React SPA when present (single-container public web deployment)
    dist_dir = _find_frontend_dist()
    if dist_dir is not None:
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        index_html = dist_dir / "index.html"

        @app.get("/", include_in_schema=False)
        async def serve_spa_root():
            return FileResponse(index_html)

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa_fallback(full_path: str):
            # Do not shadow API or OpenAPI docs routes
            if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
                return {"detail": "Not Found"}
            candidate = (dist_dir / full_path).resolve()
            try:
                candidate.relative_to(dist_dir.resolve())
                if candidate.is_file():
                    return FileResponse(candidate)
            except ValueError:
                pass
            return FileResponse(index_html)

    return app


app = create_app()
