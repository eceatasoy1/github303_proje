from app.config import settings
from tests.conftest import fixture_file


def upload(client, event_id, *files):
    r = client.post(f"/api/events/{event_id}/photos", files=list(files))
    assert r.status_code == 200, r.text
    return r.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_create_and_list_events(client):
    a = client.post("/api/events", json={"name": "Old", "date": "2026-01-01"}).json()
    b = client.post("/api/events", json={"name": "New", "date": "2026-11-02", "location": "İstanbul"}).json()
    assert set(b) == {"id", "name", "date", "location", "guest_count"}
    assert b["guest_count"] == 0
    assert [e["id"] for e in client.get("/api/events").json()] == [b["id"], a["id"]]


def test_create_event_requires_name(client):
    assert client.post("/api/events", json={"date": "2026-01-01"}).status_code == 422


def test_upload_mixed_batch(client, event):
    data = upload(
        client,
        event["id"],
        fixture_file("sharp.jpg"),
        ("files", ("notes.txt", b"hello", "text/plain")),
        ("files", ("broken.jpg", b"not an image", "image/jpeg")),
        ("files", ("x.heic", b"....", "image/heic")),
    )
    assert len(data["uploaded"]) == 1
    p = data["uploaded"][0]
    assert p["filename"] == "sharp.jpg"
    assert p["url"] == f"/media/{event['id']}/sharp.jpg"
    assert p["thumbnail_url"] == f"/media/{event['id']}/thumbs/sharp.jpg"
    assert p["status"] == "processing"  # response is built before analysis
    errors = {f["filename"]: f["error"] for f in data["failed"]}
    assert errors == {
        "notes.txt": "Unsupported format",
        "broken.jpg": "Unreadable image",
        "x.heic": "Unsupported format",
    }
    # Files are really served.
    assert client.get(p["url"]).status_code == 200
    assert client.get(p["thumbnail_url"]).status_code == 200


def test_upload_too_large(client, event, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    data = upload(client, event["id"], fixture_file("sharp.jpg"))
    assert data["uploaded"] == []
    assert data["failed"] == [{"filename": "sharp.jpg", "error": "File too large"}]


def test_duplicate_names_get_suffix(client, event):
    a = upload(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]
    b = upload(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]
    assert a["url"] != b["url"]
    assert b["url"].endswith("sharp_1.jpg")


def test_analysis_runs_in_background(client, event):
    pid = upload(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]["id"]
    p = client.get(f"/api/photos/{pid}").json()
    assert p["status"] == "done"
    assert p["quality_class"] == "good"
    assert 0 <= p["quality_score"] <= 100
    assert p["width"] == 800 and p["height"] == 600


def test_websocket_messages(client, event):
    with client.websocket_connect(f"/ws/events/{event['id']}") as ws:
        upload(client, event["id"], fixture_file("blurred.jpg"))
        first = ws.receive_json()
        second = ws.receive_json()
    assert first["type"] == "photo_uploaded" and first["photo"]["status"] == "processing"
    assert second["type"] == "analysis_done" and second["photo"]["status"] == "done"
    assert second["photo"]["id"] == first["photo"]["id"]


def test_list_filter_and_sort(client, event):
    eid = event["id"]
    upload(client, eid, fixture_file("sharp.jpg"))
    upload(client, eid, fixture_file("blurred.jpg"))
    upload(client, eid, fixture_file("dark.jpg"))

    all_photos = client.get(f"/api/events/{eid}/photos").json()
    assert len(all_photos) == 3

    good = client.get(f"/api/events/{eid}/photos", params={"quality": "good"}).json()
    assert [p["filename"] for p in good] == ["sharp.jpg"]

    desc = [p["quality_score"] for p in client.get(f"/api/events/{eid}/photos?sort=score_desc").json()]
    asc = [p["quality_score"] for p in client.get(f"/api/events/{eid}/photos?sort=score_asc").json()]
    assert desc == sorted(desc, reverse=True)
    assert asc == sorted(asc)

    assert client.get(f"/api/events/{eid}/photos?quality=great").status_code == 422


def test_delete_photo(client, event):
    p = upload(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]
    original = settings.media_dir / str(event["id"]) / "sharp.jpg"
    thumb = settings.media_dir / str(event["id"]) / "thumbs" / "sharp.jpg"
    assert original.exists() and thumb.exists()

    assert client.delete(f"/api/photos/{p['id']}").json() == {"deleted": True}
    assert not original.exists() and not thumb.exists()
    assert client.get(f"/api/photos/{p['id']}").status_code == 404
    assert client.delete(f"/api/photos/{p['id']}").status_code == 404


def test_delete_event_removes_photos_and_files(client, event):
    other = client.post("/api/events", json={"name": "Other"}).json()
    mine = upload(client, event["id"], fixture_file("sharp.jpg"))["uploaded"][0]
    kept = upload(client, other["id"], fixture_file("sharp.jpg"))["uploaded"][0]

    assert client.delete(f"/api/events/{event['id']}").json() == {"deleted": True}
    assert [e["id"] for e in client.get("/api/events").json()] == [other["id"]]
    assert client.get(f"/api/photos/{mine['id']}").status_code == 404
    assert not (settings.media_dir / str(event["id"])).exists()
    assert client.delete(f"/api/events/{event['id']}").status_code == 404
    # The other event is untouched.
    assert client.get(f"/api/photos/{kept['id']}").status_code == 200
    assert client.get(kept["url"]).status_code == 200


def test_stats_empty_and_populated(client, event):
    eid = event["id"]
    s = client.get(f"/api/events/{eid}/stats").json()
    assert s["photo_count"] == 0 and s["video_count"] == 0 and s["guest_count"] == 89
    assert s["avg_quality"] == 0
    assert s["quality_distribution"] == {"good": 0, "medium": 0, "bad": 0}
    assert s["uploads_by_hour"] == []
    assert [b["count"] for b in s["score_histogram"]] == [0, 0, 0, 0, 0]

    upload(client, eid, fixture_file("sharp.jpg"))
    upload(client, eid, fixture_file("dark.jpg"))
    s = client.get(f"/api/events/{eid}/stats").json()
    assert s["photo_count"] == 2
    assert sum(s["quality_distribution"].values()) == 2
    assert sum(b["count"] for b in s["score_histogram"]) == 2
    assert sum(h["count"] for h in s["uploads_by_hour"]) == 2


def test_not_found(client):
    assert client.get("/api/events/999/photos").json() == {"detail": "Event not found"}
    assert client.get("/api/events/999/stats").status_code == 404
    assert client.post("/api/events/999/photos", files=[fixture_file("sharp.jpg")]).status_code == 404
    assert client.get("/api/photos/999").status_code == 404
