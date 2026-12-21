"""/api/health and /api/events."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Event
from app.schemas import EventCreate, EventOut

router = APIRouter(prefix="/api", tags=["events"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/events", response_model=list[EventOut])
def list_events(db: Session = Depends(get_db)):
    stmt = select(Event).order_by(Event.date.desc().nulls_last(), Event.id.desc())
    return db.scalars(stmt).all()


@router.post("/events", response_model=EventOut, status_code=201)
def create_event(body: EventCreate, db: Session = Depends(get_db)):
    ev = Event(**body.model_dump())
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


def get_event_or_404(db: Session, event_id: int) -> Event:
    ev = db.get(Event, event_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return ev
