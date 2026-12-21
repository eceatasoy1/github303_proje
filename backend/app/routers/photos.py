"""/api/events/{id}/photos and /api/photos/{id}."""
import io
import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Photo
from app.routers.events import get_event_or_404
from app.schemas import Deleted, PhotoOut, UploadFailure, UploadResult
from app.serializers import photo_message, photo_out
from app.services import storage
from app.services.realtime import manager
from app.tasks import analyze_photo

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["photos"])

# HEIC is rejected in the first milestone (see spec section 12.2).
_UNSUPPORTED = {"image/heic", "image/heif"}


class ImageTooLarge(Exception):
    pass


def _read_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))  # reads the header only
    if img.width * img.height > settings.max_image_pixels:
        raise ImageTooLarge
    img.load()  # force full decode so truncated files fail here
    return img


@router.post("/events/{event_id}/photos", response_model=UploadResult)
async def upload_photos(
    event_id: int,
    background: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    get_event_or_404(db, event_id)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    uploaded: list[PhotoOut] = []
    failed: list[UploadFailure] = []

    for f in files:
        name = f.filename or "photo"
        file_path = thumb_path = None
        try:
            ctype = (f.content_type or "").lower()
            if not ctype.startswith("image/") or ctype in _UNSUPPORTED:
                failed.append(UploadFailure(filename=name, error="Unsupported format"))
                continue

            data = await f.read(max_bytes + 1)
            if len(data) > max_bytes:
                failed.append(UploadFailure(filename=name, error="File too large"))
                continue

            try:
                img = _read_image(data)
            except (ImageTooLarge, Image.DecompressionBombError):
                failed.append(UploadFailure(filename=name, error="Image too large"))
                continue
            except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
                failed.append(UploadFailure(filename=name, error="Unreadable image"))
                continue

            file_path, thumb_path = storage.save_photo(event_id, name, data, img)
            photo = Photo(
                event_id=event_id,
                filename=name,
                file_path=file_path,
                thumb_path=thumb_path,
                status="processing",
                width=img.width,
                height=img.height,
            )
            db.add(photo)
            db.commit()
            db.refresh(photo)

            background.add_task(analyze_photo, photo.id)
            await manager.broadcast(event_id, photo_message("photo_uploaded", photo))
            uploaded.append(photo_out(photo))
            log.info("Photo %s uploaded to event %s: %s", photo.id, event_id, file_path)
        except Exception:  # one bad file must never stop the others
            log.exception("Upload failed for %s", name)
            db.rollback()
            if file_path:  # don't leave orphan files behind
                storage.delete_files(file_path, thumb_path)
            failed.append(UploadFailure(filename=name, error="Upload failed"))
        finally:
            await f.close()

    return UploadResult(uploaded=uploaded, failed=failed)


@router.get("/events/{event_id}/photos", response_model=list[PhotoOut])
def list_photos(
    event_id: int,
    quality: Literal["good", "medium", "bad"] | None = Query(default=None),
    sort: Literal["newest", "score_desc", "score_asc"] = Query(default="newest"),
    db: Session = Depends(get_db),
):
    get_event_or_404(db, event_id)
    stmt = select(Photo).where(Photo.event_id == event_id)
    if quality:
        stmt = stmt.where(Photo.quality_class == quality)
    if sort == "score_desc":
        stmt = stmt.order_by(Photo.quality_score.desc().nulls_last(), Photo.id.desc())
    elif sort == "score_asc":
        stmt = stmt.order_by(Photo.quality_score.asc().nulls_last(), Photo.id.desc())
    else:
        stmt = stmt.order_by(Photo.uploaded_at.desc(), Photo.id.desc())
    return [photo_out(p) for p in db.scalars(stmt)]


def _photo_or_404(db: Session, photo_id: int) -> Photo:
    p = db.get(Photo, photo_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return p


@router.get("/photos/{photo_id}", response_model=PhotoOut)
def get_photo(photo_id: int, db: Session = Depends(get_db)):
    return photo_out(_photo_or_404(db, photo_id))


@router.delete("/photos/{photo_id}", response_model=Deleted)
def delete_photo(photo_id: int, db: Session = Depends(get_db)):
    p = _photo_or_404(db, photo_id)
    paths = (p.file_path, p.thumb_path)
    db.delete(p)
    db.commit()
    storage.delete_files(*paths)
    return Deleted()
