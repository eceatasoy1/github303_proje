"""App factory: CORS, routers, /media and the frontend at /."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import db
from app.config import settings
from app.routers import events, photos, stats, ws
from app.tasks import resume_pending

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def create_app() -> FastAPI:
    settings.media_dir.mkdir(parents=True, exist_ok=True)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.init_db()
        settings.media_dir.mkdir(parents=True, exist_ok=True)
        resume_pending()
        yield

    app = FastAPI(title="Qever AI", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        # Same {"detail": ...} shape the frontend reads; details stay in the log.
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.include_router(events.router)
    app.include_router(photos.router)
    app.include_router(stats.router)
    app.include_router(ws.router)
    app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")

    # Must come last: "/" matches every path, so all API, WebSocket and media
    # routes above take precedence.
    if settings.frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    else:
        log.warning("Frontend folder %s not found; serving the API only", settings.frontend_dir)
    return app


app = create_app()
