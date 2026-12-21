"""Runs the real app.py against a small fake backend (no server needed)."""
import io
from pathlib import Path

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

import api_client as api

APP = str(Path(__file__).parents[1] / "app.py")


def make_photo(photo_id, status="done", quality="good", score=88.0):
    done = status == "done"
    return {
        "id": photo_id, "event_id": 1, "filename": f"photo{photo_id}.jpg",
        "url": f"/media/1/{photo_id}.jpg", "thumbnail_url": f"/media/1/thumbs/{photo_id}.jpg",
        "uploaded_at": "2026-12-21T13:00:00", "status": status,
        "quality_class": quality if done else None, "quality_score": score if done else None,
        "sharpness": 0.9 if done else None, "brightness": 0.5 if done else None,
        "faces": 2 if done else None, "width": 800, "height": 600, "error": None,
    }


@pytest.fixture
def backend(monkeypatch):
    """Replaces the API functions with lists in memory."""
    events, photos = [], []

    def create_event(name, date, location, guest_count):
        event = {"id": len(events) + 1, "name": name, "date": date, "location": location, "guest_count": guest_count}
        events.append(event)
        return event

    def get_stats(event_id):
        done = [p for p in photos if p["status"] == "done"]
        return {
            "photo_count": len(photos), "video_count": 0, "guest_count": 5, "avg_quality": 40.0,
            "quality_distribution": {q: sum(p["quality_class"] == q for p in done) for q in ("good", "medium", "bad")},
            "uploads_by_hour": [{"hour": "13:00", "count": len(photos)}],
            "score_histogram": [{"range": r, "count": 1} for r in ("0-20", "20-40", "40-60", "60-80", "80-100")],
        }

    image = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(image, "PNG")
    monkeypatch.setattr(api, "is_online", lambda: True)
    monkeypatch.setattr(api, "get_events", lambda: list(events))
    monkeypatch.setattr(api, "create_event", create_event)
    monkeypatch.setattr(api, "delete_event", lambda i: events.clear())
    monkeypatch.setattr(api, "get_stats", get_stats)
    monkeypatch.setattr(api, "get_photos", lambda i, quality=None, sort="newest": [
        p for p in photos if not quality or p["quality_class"] == quality])
    monkeypatch.setattr(api, "delete_photo", lambda i: photos.clear())
    monkeypatch.setattr(api, "get_image", lambda url: image.getvalue())
    create_event("Düğün *2026*", "2026-12-21", "İzmir", 5)
    return events, photos


def run(page=None):
    app = AppTest.from_file(APP, default_timeout=20)
    if page:
        app.session_state["page"] = page
    app.run()
    assert not app.exception
    return app


def button(app, label):
    return next(b for b in app.button if b.label == label)


def test_backend_offline(monkeypatch):
    monkeypatch.setattr(api, "is_online", lambda: False)
    assert "ulaşılamıyor" in run().error[0].value


def test_no_events(backend):
    backend[0].clear()
    assert any(t.value == "Etkinlik yok" for t in run().title)


def test_dashboard_shows_numbers_and_escaped_name(backend):
    backend[1].append(make_photo(1))
    app = run()
    assert [m.value for m in app.metric] == ["1", "0", "5", "40.0"]
    assert any(t.value == r"Düğün \*2026\*" for t in app.title)
    assert any("21 Aralık 2026 · İzmir" == c.value for c in app.caption)


@pytest.mark.parametrize("page", ["Panel", "Yükle", "Galeri", "İstatistik"])
@pytest.mark.parametrize("status", ["processing", "done", "failed"])
def test_every_page_with_every_status(backend, page, status):
    backend[1].append(make_photo(1, status))
    run(page)


def test_create_event_selects_it_and_rejects_blank_name(backend):
    app = run()
    button(app, "+ Yeni etkinlik").click().run()
    app.text_input[0].set_value("   ")
    button(app, "Oluştur").click().run()
    assert app.error[0].value == "Etkinlik adı boş olamaz."
    app.text_input[0].set_value("Mezuniyet")
    button(app, "Oluştur").click().run()
    assert not app.exception
    assert app.session_state["event_id"] == 2


def test_delete_event(backend):
    app = run()
    button(app, "Etkinliği sil").click().run()
    button(app, "Evet, sil").click().run()
    assert not app.exception
    assert any(t.value == "Etkinlik yok" for t in app.title)


def test_gallery_search(backend):
    backend[1].extend([make_photo(1), make_photo(2, quality="bad", score=8.0)])
    app = run("Galeri")
    assert any(c.value == "2 fotoğraf" for c in app.caption)
    app.text_input[0].set_value("PHOTO2").run()
    assert any(c.value == "1 fotoğraf" for c in app.caption)
