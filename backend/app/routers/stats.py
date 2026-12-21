"""/api/events/{event_id}/stats."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Photo
from app.routers.events import get_event_or_404
from app.schemas import StatsOut
from app.services.stats import compute_stats

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/events/{event_id}/stats", response_model=StatsOut)
def event_stats(event_id: int, db: Session = Depends(get_db)):
    ev = get_event_or_404(db, event_id)
    stmt = select(Photo.status, Photo.quality_class, Photo.quality_score, Photo.uploaded_at).where(
        Photo.event_id == event_id
    )
    rows = [r._asdict() for r in db.execute(stmt)]
    return compute_stats(rows, guest_count=ev.guest_count, video_count=ev.videos)
