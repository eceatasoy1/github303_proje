from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    db.configure("sqlite://")  # fresh in-memory database per test
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def event(client):
    r = client.post("/api/events", json={"name": "Test", "date": "2026-11-02", "guest_count": 89})
    assert r.status_code == 201
    return r.json()


def fixture_file(name: str, ctype: str = "image/jpeg"):
    return ("files", (name, (FIXTURES / name).read_bytes(), ctype))
