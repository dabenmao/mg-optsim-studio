"""FastAPI ASGI server & SPA static bundle mount for MG-OptSim Studio."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from mg_optsim.web.api import router as api_router

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
WEB_DIST_DIR = PROJECT_ROOT / "web_ui" / "dist"


def create_app() -> FastAPI:
    app = FastAPI(
        title="MG-OptSim Studio API",
        description="Unified Microgrid Planning & Causal EMS Simulation Workbench",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    assets_dir = WEB_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = WEB_DIST_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        index_file = WEB_DIST_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse(
            {
                "message": "MG-OptSim Studio API is running. Build web_ui (npm run build) to serve the frontend UI.",
                "docs": "/docs",
            }
        )

    return app


app = create_app()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    default_host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    host = os.environ.get("HOST", default_host)
    uvicorn.run("mg_optsim.web.server:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
