"""Shared fixtures for the toolkit tests (imported by tests/test_toolkit_*.py)."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings


@pytest.fixture
def toolkit_client(tmp_path, monkeypatch):
    """The team's app + toolkit routes, with an in-memory database and temp media folder.

    CLIP is switched off so the tests run offline (the team's analysis still runs).
    """
    monkeypatch.setattr(settings, "media_dir", tmp_path / "media")
    monkeypatch.setattr(settings, "use_clip", False)
    db.configure("sqlite://")
    from app.main import create_app
    from app.toolkit.api import install

    with TestClient(install(create_app())) as c:
        yield c


@pytest.fixture
def toolkit_event(toolkit_client):
    r = toolkit_client.post("/api/events", json={"name": "Düğün İzmir", "date": "2026-11-02", "guest_count": 50})
    assert r.status_code == 201
    return r.json()
