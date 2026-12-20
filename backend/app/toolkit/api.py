"""HTTP endpoints of the toolkit (an APIRouter, like the team's routers).

GET /api/events/{id}/export.csv          photos as CSV (UTF-8 BOM, opens in Excel)
GET /api/events/{id}/duplicates          groups of near-duplicate photos (dhash + union-find)
GET /api/events/{id}/top?k=5             the k best photos (heap)
GET /api/events/{id}/above?min_score=70  photos at or above a score (merge sort + binary search)
GET /api/venues?name=...&lang=tr         venue info scraped from Wikipedia
GET /api/toolkit/plugins                 registered analyzer plugins (metaclass registry)

install(app) adds these routes in front of the frontend's "/" mount, so the
existing main.py does not need to change (see server.py).
"""
import os

import cv2
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Photo
from app.routers.events import get_event_or_404
from app.serializers import photo_out
from app.services import storage
from app.toolkit import algorithms, analyzers, encoding, scraping
from app.toolkit.decorators import memoize

router = APIRouter(prefix="/api", tags=["toolkit"])


@router.get("/toolkit/plugins")
def plugins() -> dict:
    return {"analyzers": analyzers.available()}


@router.get("/events/{event_id}/export.csv")
def export_csv(event_id: int, db: Session = Depends(get_db)) -> Response:
    get_event_or_404(db, event_id)
    data = encoding.to_csv_bytes(encoding.photo_rows(db, event_id))
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="event_{event_id}_photos.csv"'},
    )


@memoize(maxsize=4096)
def _file_hash(path: str, mtime_ns: int) -> int:
    """dhash of an image file. mtime is part of the key, so a changed file is hashed again."""
    gray = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError(f"Cannot read {path}")
    return algorithms.dhash(gray)


@router.get("/events/{event_id}/duplicates")
def duplicates(
    event_id: int,
    max_distance: int = Query(default=6, ge=0, le=64),
    db: Session = Depends(get_db),
) -> dict:
    get_event_or_404(db, event_id)
    hashes: dict[int, int] = {}
    scores: dict[int, float] = {}
    stmt = select(Photo.id, Photo.thumb_path, Photo.quality_score).where(Photo.event_id == event_id)
    for photo_id, thumb, score in db.execute(stmt):
        path = str(storage.absolute(thumb))
        try:
            hashes[photo_id] = _file_hash(path, os.stat(path).st_mtime_ns)
        except (OSError, ValueError):
            continue  # missing or unreadable file: skip it
        scores[photo_id] = score if score is not None else -1.0
    groups = [
        # Suggest keeping the best-scored photo of each group (lowest id on ties).
        {"photo_ids": g, "keep": max(g, key=lambda i: (scores[i], -i))}
        for g in algorithms.find_similar_groups(hashes, max_distance)
    ]
    return {"checked": len(hashes), "max_distance": max_distance, "groups": groups}


def _done_photos(db: Session, event_id: int) -> list[dict]:
    stmt = select(Photo).where(Photo.event_id == event_id, Photo.status == "done")
    return [photo_out(p).model_dump(mode="json") for p in db.scalars(stmt)]


@router.get("/events/{event_id}/top")
def top_photos(event_id: int, k: int = Query(default=5, ge=1, le=100), db: Session = Depends(get_db)) -> list[dict]:
    get_event_or_404(db, event_id)
    return algorithms.top_k(_done_photos(db, event_id), k, key=lambda p: p["quality_score"])


@router.get("/events/{event_id}/above")
def photos_above(
    event_id: int, min_score: float = Query(default=70, ge=0, le=100), db: Session = Depends(get_db)
) -> list[dict]:
    get_event_or_404(db, event_id)
    return algorithms.photos_with_score_at_least(_done_photos(db, event_id), min_score)


@router.get("/venues")
def venue(name: str = Query(min_length=2, max_length=200), lang: str = Query(default="tr")) -> dict:
    try:
        return scraping.scrape_venue(name, lang).to_dict()
    except scraping.ScrapeNotAllowed as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:  # network error, page not found, ...
        raise HTTPException(status_code=502, detail=f"Venue lookup failed: {exc}") from exc


def install(app: FastAPI) -> FastAPI:
    """Add the toolkit routes to an existing app, before the frontend mount at "/"."""
    before = len(app.router.routes)
    app.include_router(router)
    new_routes = app.router.routes[before:]
    del app.router.routes[before:]
    # A Mount at "/" has path "" and matches everything, so our routes must come first.
    index = next(
        (i for i, r in enumerate(app.router.routes) if getattr(r, "path", None) == ""),
        len(app.router.routes),
    )
    app.router.routes[index:index] = new_routes
    return app
