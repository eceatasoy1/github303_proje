"""Edge cases: odd files, failures, restarts, limits."""
import asyncio
import io

from PIL import Image

from app import db, tasks
from app.config import settings
from app.models import Photo
from app.services.storage import safe_filename
from tests.conftest import fixture_file


def png_bytes(mode="RGBA", size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, (200, 100, 50, 128) if mode == "RGBA" else 128).save(buf, format="PNG")
    return buf.getvalue()


def cmyk_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("CMYK", (64, 48), (10, 20, 30, 0)).save(buf, format="JPEG")
    return buf.getvalue()


def post(client, event_id, *files):
    r = client.post(f"/api/events/{event_id}/photos", files=list(files))
    assert r.status_code == 200, r.text
    return r.json()


def test_unusual_image_modes_upload(client, event):
    data = post(
        client,
        event["id"],
        ("files", ("alpha.png", png_bytes("RGBA"), "image/png")),
        ("files", ("gray.png", png_bytes("L"), "image/png")),
        ("files", ("cmyk.jpg", cmyk_jpeg(), "image/jpeg")),
    )
    assert data["failed"] == []
    for p in data["uploaded"]:
        assert client.get(p["thumbnail_url"]).status_code == 200
        assert client.get(f"/api/photos/{p['id']}").json()["status"] == "done"


def test_filename_cannot_escape_media_dir(client, event):
    p = post(client, event["id"], ("files", ("../../evil.jpg", png_bytes(), "image/png")))["uploaded"][0]
    assert p["url"] == f"/media/{event['id']}/evil.jpg"
    assert not (settings.media_dir.parent / "evil.jpg").exists()
    assert (settings.media_dir / str(event["id"]) / "evil.jpg").exists()


def test_extension_comes_from_image_when_unsafe(client, event):
    """A valid image named .html/.svg must never be served as a web page."""
    payload = png_bytes() + b"<script>alert(1)</script>"
    data = post(
        client,
        event["id"],
        ("files", ("evil.html", payload, "image/png")),
        ("files", ("evil.svg", payload, "image/png")),
        ("files", ("noext", payload, "image/png")),
        ("files", ("Photo.PNG", png_bytes(), "image/png")),
    )
    assert data["failed"] == []
    names = [p["url"].rsplit("/", 1)[1] for p in data["uploaded"]]
    assert names == ["evil.png", "evil_1.png", "noext.png", "Photo.png"]
    assert data["uploaded"][0]["filename"] == "evil.html"  # original name is still shown
    for p in data["uploaded"]:
        for url in (p["url"], p["thumbnail_url"]):
            assert client.get(url).headers["content-type"] == "image/png"


def test_safe_filename():
    assert safe_filename("..\\..\\x.JPG") == "x.jpg"
    assert safe_filename("my photo (1).jpeg") == "my_photo_1.jpeg"
    assert safe_filename("...") == "photo"
    assert safe_filename("Düğün Işık.jpg") == "Dugun_Isik.jpg"


def test_image_with_too_many_pixels(client, event, monkeypatch):
    monkeypatch.setattr(settings, "max_image_pixels", 1000)
    data = post(client, event["id"], fixture_file("sharp.jpg"))
    assert data["failed"] == [{"filename": "sharp.jpg", "error": "Image too large"}]
    assert not (settings.media_dir / str(event["id"]) / "sharp.jpg").exists()


def test_svg_and_empty_files_rejected(client, event):
    data = post(
        client,
        event["id"],
        ("files", ("x.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")),
        ("files", ("empty.jpg", b"", "image/jpeg")),
    )
    assert data["uploaded"] == []
    assert {f["error"] for f in data["failed"]} == {"Unreadable image"}


def test_failed_analysis_is_reported(client, event, monkeypatch):
    def boom(path):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(tasks, "analyze_image", boom)
    with client.websocket_connect(f"/ws/events/{event['id']}") as ws:
        pid = post(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]["id"]
        ws.receive_json()  # photo_uploaded
        done = ws.receive_json()
    assert done["type"] == "analysis_done"
    assert done["photo"]["status"] == "failed"
    assert done["photo"]["error"] == "model exploded"
    p = client.get(f"/api/photos/{pid}").json()
    assert p["status"] == "failed" and p["quality_score"] is None
    # Failed photos count as photos but not in the quality stats.
    s = client.get(f"/api/events/{event['id']}/stats").json()
    assert s["photo_count"] == 1 and sum(s["quality_distribution"].values()) == 0


def test_photo_deleted_during_analysis(client, event):
    pid = post(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]["id"]
    client.delete(f"/api/photos/{pid}")
    asyncio.run(tasks.analyze_photo(pid))  # must simply stop, not raise
    assert client.get(f"/api/photos/{pid}").status_code == 404


def test_missing_file_marks_failed(client, event):
    p = post(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]
    (settings.media_dir / str(event["id"]) / "sharp.jpg").unlink()
    asyncio.run(tasks.analyze_photo(p["id"]))
    assert client.get(f"/api/photos/{p['id']}").json()["status"] == "failed"


def test_processing_photos_resume_on_startup(tmp_path, monkeypatch):
    """A photo left in 'processing' (server stopped mid-analysis) is analysed on next start."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    db.configure("sqlite://")
    with TestClient(create_app()) as c:
        eid = c.post("/api/events", json={"name": "E"}).json()["id"]
        pid = post(c, eid, fixture_file("sharp.jpg"))["uploaded"][0]["id"]

    with db.SessionLocal() as s:  # simulate an interrupted analysis
        photo = s.get(Photo, pid)
        photo.status, photo.quality_score, photo.quality_class = "processing", None, None
        s.commit()

    with TestClient(create_app()) as c:
        for _ in range(100):
            if c.get(f"/api/photos/{pid}").json()["status"] != "processing":
                break
            asyncio.run(asyncio.sleep(0.05))
        assert c.get(f"/api/photos/{pid}").json()["status"] == "done"


def test_unhandled_errors_use_detail_shape(client, monkeypatch):
    from app.routers import events as events_router

    def broken(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(events_router, "select", broken)
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(), raise_server_exceptions=False) as c:
        r = c.get("/api/events")
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error"}
