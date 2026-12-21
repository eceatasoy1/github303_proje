"""Talks to the FastAPI backend. One function per endpoint in API.md."""
import mimetypes
import os

import requests

BASE_URL = os.environ.get("QEVER_API_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 30  # seconds


class ApiError(Exception):
    """The backend answered with an error or could not be reached."""


def _send(method: str, path: str, **kwargs) -> requests.Response:
    try:
        response = requests.request(method, BASE_URL + path, timeout=TIMEOUT, **kwargs)
    except requests.RequestException as err:
        raise ApiError("Backend'e ulaşılamıyor") from err
    if not response.ok:
        raise ApiError(f"Backend hatası ({response.status_code})")
    return response


def is_online() -> bool:
    try:
        return _send("GET", "/api/health").json() == {"status": "ok"}
    except (ApiError, ValueError):
        return False


# --- Events ---
def get_events() -> list[dict]:
    return _send("GET", "/api/events").json()


def create_event(name: str, date: str | None, location: str | None, guest_count: int) -> dict:
    data = {"name": name, "date": date, "location": location, "guest_count": guest_count}
    return _send("POST", "/api/events", json=data).json()


def delete_event(event_id: int) -> None:
    _send("DELETE", f"/api/events/{event_id}")


def get_stats(event_id: int) -> dict:
    return _send("GET", f"/api/events/{event_id}/stats").json()


# --- Photos ---
def get_photos(event_id: int, quality: str | None = None, sort: str = "newest") -> list[dict]:
    params = {"sort": sort}
    if quality:
        params["quality"] = quality
    return _send("GET", f"/api/events/{event_id}/photos", params=params).json()


def upload_photo(event_id: int, filename: str, content: bytes) -> dict:
    """Returns {"uploaded": [...], "failed": [...]}."""
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    files = {"files": (filename, content, content_type)}
    return _send("POST", f"/api/events/{event_id}/photos", files=files).json()


def delete_photo(photo_id: int) -> None:
    _send("DELETE", f"/api/photos/{photo_id}")


def get_image(url: str) -> bytes:
    """`url` is the relative address from the API, such as /media/1/photo.jpg."""
    return _send("GET", url).content
