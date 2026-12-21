# Qever AI

A smart event and photo analysis system based on Python.

## Folder structure


QEVER-AI/
├── backend/        # FastAPI (Python) – analysis, database, statistics
├── frontend/       # User interface (HTML/CSS/JS)
│   ├── index.html
│   ├── style.css
│   └── app.js
└── API.md          # API contract between frontend and backend


## Running

One command starts everything (backend API + frontend):

```bash
cd backend
.venv/bin/uvicorn app.toolkit.server:app --reload --port 8000
```

Then open **http://localhost:8000**. The badge at the top right shows **Backend bağlı**.
First-time setup (virtual environment, packages) is in `backend/README.md`.

You can still open `frontend/index.html` directly from disk. If the backend is not running,
**Demo modu** appears at the top right and the app works with sample data.

You can change the backend address in the `CONFIG` part at the top of the `frontend/app.js` file.

## Screens

- **Dashboard:** Event summary and the latest uploaded photos
- **Upload:** Upload many photos with drag and drop
- **Gallery:** Filter by quality class, sort, and search
- **Statistics:** Charts for quality distribution, hourly uploads, and scores
- **Live notifications:** Instant update with WebSocket when a new photo is uploaded

For API addresses and data formats, see the `API.md` file.
