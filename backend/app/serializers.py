"""ORM -> response shapes."""
from app.models import Photo
from app.schemas import PhotoOut
from app.services.storage import media_url


def photo_out(p: Photo) -> PhotoOut:
    return PhotoOut(
        id=p.id,
        event_id=p.event_id,
        filename=p.filename,
        url=media_url(p.file_path),
        thumbnail_url=media_url(p.thumb_path),
        uploaded_at=p.uploaded_at,
        status=p.status,
        quality_class=p.quality_class,
        quality_score=p.quality_score,
        sharpness=p.sharpness,
        brightness=p.brightness,
        faces=p.faces,
        width=p.width,
        height=p.height,
        error=p.error,
    )


def photo_message(kind: str, p: Photo) -> dict:
    return {"type": kind, "photo": photo_out(p).model_dump(mode="json")}
