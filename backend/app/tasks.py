"""Background pipeline: analyze -> save -> broadcast."""
import asyncio
import logging

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app import db
from app.config import settings
from app.models import Photo
from app.serializers import photo_message
from app.services import storage
from app.services.analysis import analyze_image
from app.services.realtime import manager

log = logging.getLogger(__name__)

_MAX_ERROR_LEN = 500

# One semaphore per event loop (tests create several loops), limiting how many
# CPU/memory-heavy analyses run at the same time.
_semaphores: dict[int, asyncio.Semaphore] = {}
# Strong references to recovery tasks so they are not garbage-collected.
_recovery_tasks: set[asyncio.Task] = set()


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _semaphores.get(id(loop))
    if sem is None:
        sem = _semaphores[id(loop)] = asyncio.Semaphore(max(1, settings.analysis_workers))
    return sem


async def analyze_photo(photo_id: int) -> None:
    """Never raises: any failure ends up as status 'failed' on the photo."""
    try:
        await _analyze_photo(photo_id)
    except Exception:
        log.exception("Unexpected error in analysis pipeline for photo %s", photo_id)


async def _analyze_photo(photo_id: int) -> None:
    with db.SessionLocal() as session:
        photo = session.get(Photo, photo_id)
        if photo is None:
            return
        path = str(storage.absolute(photo.file_path))

    async with _semaphore():
        # CPU-heavy: keep it off the event loop.
        try:
            result = await run_in_threadpool(analyze_image, path)
            error = None
        except Exception as exc:
            log.exception("Analysis failed for photo %s (%s)", photo_id, path)
            result = None
            error = (str(exc) or exc.__class__.__name__)[:_MAX_ERROR_LEN]

    with db.SessionLocal() as session:
        photo = session.get(Photo, photo_id)
        if photo is None:  # deleted while analysing
            return
        if result is not None:
            for key, value in result.items():
                setattr(photo, key, value)
            photo.status = "done"
            photo.error = None
            log.info("Photo %s analysed: %s (%s)", photo_id, result["quality_score"], result["quality_class"])
        else:
            photo.status = "failed"
            photo.error = error
        session.commit()
        session.refresh(photo)
        message = photo_message("analysis_done", photo)
        event_id = photo.event_id

    await manager.broadcast(event_id, message)


def resume_pending() -> int:
    """Re-queue photos left in 'processing' (e.g. the server stopped mid-analysis)."""
    with db.SessionLocal() as session:
        ids = list(session.scalars(select(Photo.id).where(Photo.status == "processing")))
    for photo_id in ids:
        task = asyncio.create_task(analyze_photo(photo_id))
        _recovery_tasks.add(task)
        task.add_done_callback(_recovery_tasks.discard)
    if ids:
        log.info("Resuming analysis for %d photo(s) left in processing", len(ids))
    return len(ids)
