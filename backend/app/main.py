"""FastAPI entry point. Serves the SPA plus the /api routes."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .routes.auth_routes import router as auth_router
from .routes.project_routes import router as project_router
from .routes.workspace_routes import router as workspace_router


def create_app() -> FastAPI:
    app = FastAPI(title="PricingIQ", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(workspace_router)
    app.include_router(project_router)

    @app.on_event("startup")
    def _startup():
        init_db()

    @app.get("/healthz")
    def health():
        return {"ok": True}

    # Serve the static SPA from /frontend/dist if it exists, else the raw
    # single-file HTML app from /frontend.
    here = Path(__file__).resolve().parents[2]
    spa_dist = here / "frontend" / "dist"
    spa_src = here / "frontend"
    if spa_dist.exists():
        app.mount("/assets", StaticFiles(directory=spa_dist / "assets"), name="assets")

        @app.get("/{full_path:path}")
        def _spa_fallback(full_path: str):
            target = spa_dist / full_path
            if target.is_file():
                return FileResponse(target)
            return FileResponse(spa_dist / "index.html")
    elif (spa_src / "index.html").exists():
        app.mount("/static", StaticFiles(directory=spa_src), name="static")

        @app.get("/")
        def _index():
            return FileResponse(spa_src / "index.html")

    return app


app = create_app()
