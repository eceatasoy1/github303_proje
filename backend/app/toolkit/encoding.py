"""Data encoding: export and import photo data as CSV and JSON, always UTF-8.

- CSV is written with a UTF-8 BOM ("utf-8-sig") so Excel shows Turkish letters
  (ç, ğ, ı, İ, ö, ş, ü) correctly instead of garbled text.
- JSON keeps those letters as they are (ensure_ascii=False) and writes dates in
  ISO format, like the rest of the API.
- read_csv() turns the text back into numbers, so export -> import gives the
  same data (tested in tests/test_toolkit_encoding.py).
"""
import csv
import datetime as dt
import io
import json
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event, Photo

FIELDS = [
    "id", "event_id", "event_name", "filename", "uploaded_at", "status",
    "quality_class", "quality_score", "sharpness", "brightness", "faces", "width", "height",
]
_FLOATS = {"quality_score", "sharpness", "brightness"}
_INTS = {"id", "event_id", "faces", "width", "height"}


def photo_rows(session: Session, event_id: int) -> list[dict]:
    """Read one event's photos from the database as plain dicts (read only)."""
    event = session.get(Event, event_id)
    if event is None:
        raise LookupError(f"Event {event_id} not found")
    stmt = select(Photo).where(Photo.event_id == event_id).order_by(Photo.uploaded_at, Photo.id)
    return [
        {
            "id": p.id, "event_id": p.event_id, "event_name": event.name, "filename": p.filename,
            "uploaded_at": p.uploaded_at, "status": p.status, "quality_class": p.quality_class,
            "quality_score": p.quality_score, "sharpness": p.sharpness, "brightness": p.brightness,
            "faces": p.faces, "width": p.width, "height": p.height,
        }
        for p in session.scalars(stmt)
    ]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    return str(value)


def to_csv(rows: Iterable[dict], fields: list[str] = FIELDS) -> str:
    """CSV text (no BOM). Missing values become empty cells."""
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _cell(row.get(k)) for k in fields})
    return buf.getvalue()


def to_csv_bytes(rows: Iterable[dict], fields: list[str] = FIELDS) -> bytes:
    """CSV encoded as UTF-8 with BOM, ready to download or save."""
    return to_csv(rows, fields).encode("utf-8-sig")


def write_csv(rows: Iterable[dict], path: str | Path, fields: list[str] = FIELDS) -> Path:
    path = Path(path)
    path.write_bytes(to_csv_bytes(rows, fields))
    return path


def _parse(key: str, text: str):
    if text == "":
        return None
    if key in _FLOATS:
        return float(text)
    if key in _INTS:
        return int(text)
    if key == "uploaded_at":
        return dt.datetime.fromisoformat(text)
    return text


def read_csv(data: str | bytes | Path) -> list[dict]:
    """Parse CSV produced by to_csv/to_csv_bytes/write_csv back into typed dicts."""
    if isinstance(data, Path):
        data = data.read_bytes()
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")  # also removes the BOM if present
    elif data.startswith("\ufeff"):
        data = data[1:]
    reader = csv.DictReader(io.StringIO(data, newline=""))
    return [{k: _parse(k, v) for k, v in row.items()} for row in reader]


def to_json(rows: Iterable[dict]) -> str:
    """Pretty JSON, UTF-8 letters kept, dates as ISO strings."""
    return json.dumps(list(rows), ensure_ascii=False, indent=2, default=_cell)
