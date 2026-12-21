"""Save originals and thumbnails, build media URLs."""
import re
import shutil
import unicodedata
from pathlib import Path, PurePosixPath

from PIL import Image, ImageOps

from app.config import settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
# Letters that do not decompose to ASCII with NFKD.
_TRANSLIT = str.maketrans({"ı": "i", "İ": "I", "ß": "ss", "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ł": "l", "Ł": "L"})

# Extensions kept from the upload; anything else (.html, .svg, ...) could be served as a web page.
_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "gif", "bmp", "tif", "tiff"}


def _ascii(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.translate(_TRANSLIT))
    return text.encode("ascii", "ignore").decode("ascii")


def safe_filename(name: str) -> str:
    """Strip directories and unsafe characters; never empty."""
    base = _ascii(PurePosixPath(name.replace("\\", "/")).name)
    stem, dot, ext = base.rpartition(".")
    if not dot:
        stem, ext = base, ""
    stem = _SAFE.sub("_", stem).strip("._") or "photo"
    ext = _SAFE.sub("", ext).lower()
    return f"{stem}.{ext}" if ext else stem


def image_filename(name: str, image_format: str | None) -> str:
    """safe_filename(), but a non-image extension is replaced by the decoded image format."""
    safe = safe_filename(name)
    stem, dot, ext = safe.rpartition(".")
    if dot and ext in _IMAGE_EXTS:
        return safe
    real = (image_format or "JPEG").lower()
    return f"{stem if dot else safe}.{'jpg' if real == 'jpeg' else real}"


def unique_name(folder: Path, filename: str) -> str:
    """Add a numeric suffix if `filename` already exists in `folder`."""
    if not (folder / filename).exists():
        return filename
    stem, dot, ext = filename.rpartition(".")
    if not dot:
        stem, ext = filename, ""
    n = 1
    while True:
        candidate = f"{stem}_{n}.{ext}" if ext else f"{stem}_{n}"
        if not (folder / candidate).exists():
            return candidate
        n += 1


def save_photo(event_id: int, filename: str, data: bytes, image: Image.Image) -> tuple[str, str]:
    """Write the original bytes and a thumbnail. Returns paths relative to media_dir."""
    event_dir = settings.media_dir / str(event_id)
    thumbs_dir = event_dir / "thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    name = unique_name(event_dir, image_filename(filename, image.format))
    (event_dir / name).write_bytes(data)

    thumb = ImageOps.exif_transpose(image)
    thumb.thumbnail(settings.thumb_size)
    if thumb.mode not in ("RGB", "L"):
        thumb = thumb.convert("RGB")
    fmt = image.format if image.format in ("JPEG", "PNG", "WEBP", "GIF", "BMP") else "JPEG"
    thumb.save(thumbs_dir / name, format=fmt)

    return f"{event_id}/{name}", f"{event_id}/thumbs/{name}"


def absolute(rel_path: str) -> Path:
    return settings.media_dir / rel_path


def media_url(rel_path: str) -> str:
    return f"/media/{rel_path}"


def delete_files(*rel_paths: str) -> None:
    for rel in rel_paths:
        if rel:
            absolute(rel).unlink(missing_ok=True)


def delete_event_files(event_id: int) -> None:
    """Remove the event's media folder (originals and thumbnails)."""
    shutil.rmtree(settings.media_dir / str(event_id), ignore_errors=True)
