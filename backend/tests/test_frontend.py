"""The backend serves only the API: the frontend is a separate Streamlit app."""


def test_root_points_to_the_frontend(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["frontend"] == "http://localhost:8501"


def test_old_static_pages_are_gone(client):
    for path in ("/index.html", "/app.js", "/style.css"):
        assert client.get(path).status_code == 404, path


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
                 "/../backend/app/config.py", "/%2e%2e/backend/app/config.py", "/API.md", "/app.py"):
        assert client.get(path).status_code == 404, path
