"""Toolkit endpoints on top of the team's app (their routes must keep working)."""
from app.toolkit import encoding, scraping
from tests.conftest import fixture_file
from tests.toolkit_conftest_helpers import toolkit_client, toolkit_event  # noqa: F401


def upload(client, eid, *names):
    r = client.post(f"/api/events/{eid}/photos", files=[fixture_file(n) for n in names])
    assert r.status_code == 200
    return [p["id"] for p in r.json()["uploaded"]]


def test_team_routes_and_frontend_still_work(toolkit_client):  # noqa: F811
    assert toolkit_client.get("/api/health").json() == {"status": "ok"}
    assert toolkit_client.get("/").status_code == 200  # frontend mount still last


def test_plugins(toolkit_client):  # noqa: F811
    assert "dhash" in toolkit_client.get("/api/toolkit/plugins").json()["analyzers"]


def test_export_csv(toolkit_client, toolkit_event):  # noqa: F811
    eid = toolkit_event["id"]
    upload(toolkit_client, eid, "sharp.jpg", "blurred.jpg")
    r = toolkit_client.get(f"/api/events/{eid}/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert f"event_{eid}_photos.csv" in r.headers["content-disposition"]
    rows = encoding.read_csv(r.content)
    assert [x["filename"] for x in rows] == ["sharp.jpg", "blurred.jpg"]
    assert rows[0]["event_name"] == "Düğün İzmir"
    assert toolkit_client.get("/api/events/999/export.csv").status_code == 404


def test_duplicates_suggest_keeping_the_best(toolkit_client, toolkit_event):  # noqa: F811
    eid = toolkit_event["id"]
    sharp, blurred, dark = upload(toolkit_client, eid, "sharp.jpg", "blurred.jpg", "dark.jpg")
    data = toolkit_client.get(f"/api/events/{eid}/duplicates").json()
    assert data["checked"] == 3
    group = next(g for g in data["groups"] if sharp in g["photo_ids"])
    assert blurred in group["photo_ids"]  # same scene, only blurred
    assert group["keep"] == sharp  # the sharp one has the higher score
    assert toolkit_client.get(f"/api/events/{eid}/duplicates?max_distance=0").json()["groups"] == []


def test_top_and_above_match_team_sorting(toolkit_client, toolkit_event):  # noqa: F811
    eid = toolkit_event["id"]
    upload(toolkit_client, eid, "sharp.jpg", "blurred.jpg", "dark.jpg")
    team = toolkit_client.get(f"/api/events/{eid}/photos?sort=score_desc").json()
    top2 = toolkit_client.get(f"/api/events/{eid}/top?k=2").json()
    assert [p["id"] for p in top2] == [p["id"] for p in team[:2]]

    cutoff = team[1]["quality_score"]
    above = toolkit_client.get(f"/api/events/{eid}/above", params={"min_score": cutoff}).json()
    assert [p["id"] for p in above] == [p["id"] for p in team if p["quality_score"] >= cutoff]
    assert toolkit_client.get(f"/api/events/{eid}/top?k=0").status_code == 422


def test_venue_endpoint(toolkit_client, monkeypatch):  # noqa: F811
    sample = scraping.VenueInfo("Mekan", "Özet", "İzmir", 1.0, 2.0, "https://tr.wikipedia.org/wiki/Mekan")
    monkeypatch.setattr(scraping, "scrape_venue", lambda name, lang="tr": sample)
    assert toolkit_client.get("/api/venues", params={"name": "Mekan"}).json()["location"] == "İzmir"

    def refuse(name, lang="tr"):
        raise scraping.ScrapeNotAllowed("no")

    monkeypatch.setattr(scraping, "scrape_venue", refuse)
    assert toolkit_client.get("/api/venues", params={"name": "Mekan"}).status_code == 403

    def broken(name, lang="tr"):
        raise ConnectionError("offline")

    monkeypatch.setattr(scraping, "scrape_venue", broken)
    assert toolkit_client.get("/api/venues", params={"name": "Mekan"}).status_code == 502
