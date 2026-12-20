import datetime as dt
import json

import pytest

from app import db
from app.toolkit import encoding
from tests.conftest import fixture_file
from tests.toolkit_conftest_helpers import toolkit_client, toolkit_event  # noqa: F401

ROWS = [
    {"id": 1, "event_id": 3, "event_name": "Düğün Işıl & Çağrı", "filename": "Gülüş Ö.jpg",
     "uploaded_at": dt.datetime(2026, 11, 2, 21, 30), "status": "done", "quality_class": "good",
     "quality_score": 82.5, "sharpness": 0.91, "brightness": 0.64, "faces": 3, "width": 4032, "height": 3024},
    {"id": 2, "event_id": 3, "event_name": "Düğün Işıl & Çağrı", "filename": 'a,"b".png',
     "uploaded_at": dt.datetime(2026, 11, 2, 22, 0), "status": "processing", "quality_class": None,
     "quality_score": None, "sharpness": None, "brightness": None, "faces": None, "width": 10, "height": 10},
]


def test_csv_round_trip_keeps_turkish_letters_types_and_quotes():
    data = encoding.to_csv_bytes(ROWS)
    assert data.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    assert "Düğün Işıl & Çağrı".encode("utf-8") in data
    assert encoding.read_csv(data) == ROWS


def test_read_csv_from_text_and_file(tmp_path):
    text = encoding.to_csv(ROWS)
    assert encoding.read_csv(text) == ROWS
    assert encoding.read_csv("\ufeff" + text) == ROWS
    path = encoding.write_csv(ROWS, tmp_path / "out.csv")
    assert encoding.read_csv(path) == ROWS


def test_json_keeps_letters_and_iso_dates():
    text = encoding.to_json(ROWS)
    assert "Gülüş Ö.jpg" in text and "\\u" not in text
    assert json.loads(text)[0]["uploaded_at"] == "2026-11-02T21:30:00"


def test_photo_rows_from_database(toolkit_client, toolkit_event):  # noqa: F811
    eid = toolkit_event["id"]
    toolkit_client.post(f"/api/events/{eid}/photos", files=[fixture_file("sharp.jpg"), fixture_file("dark.jpg")])
    with db.SessionLocal() as session:
        rows = encoding.photo_rows(session, eid)
        with pytest.raises(LookupError):
            encoding.photo_rows(session, 999)
    assert [r["filename"] for r in rows] == ["sharp.jpg", "dark.jpg"]
    assert all(r["event_name"] == "Düğün İzmir" and r["status"] == "done" for r in rows)
    assert encoding.read_csv(encoding.to_csv_bytes(rows)) == rows
