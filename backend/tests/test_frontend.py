"""The backend serves the static frontend at "/" without exposing backend files."""
from app.config import settings


def test_index_served_at_root(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert '<script src="app.js"></script>' in r.text


def test_assets_served(client):
    assert "const CONFIG" in client.get("/app.js").text
    assert client.get("/style.css").status_code == 200


def test_api_and_media_still_win(client, event):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/events").json()[0]["id"] == event["id"]
    # Unknown API paths keep the JSON error shape.
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}


def test_websocket_still_reachable(client, event):
    with client.websocket_connect(f"/ws/events/{event['id']}"):
        pass


def test_backend_files_not_exposed(client):
    for path in ("/backend/qever.db", "/backend/.env", "/backend/app/config.py",
                 "/../backend/app/config.py", "/%2e%2e/backend/app/config.py", "/API.md"):
        assert client.get(path).status_code == 404, path
    assert settings.frontend_dir.name == "frontend"
