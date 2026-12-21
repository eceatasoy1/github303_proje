# Qever AI – Changes

> **Update, 21 December 2026:** the HTML/CSS/JS frontend described below was replaced by a
> Streamlit app in `frontend/`. The backend no longer serves pages at `/`. See `README.md`.

This document lists everything that was added or changed in the project: the new backend, the
changes to the frontend, and the project-level files.

**Starting point:** five files in the project root: `index.html`, `style.css`, `app.js`, `API.md`
and `README.md`. There was no backend.

**Status:** all 7 backend milestones from the specification are done. 44 automated tests pass.
Nothing has been committed; the folder is not a git repository yet.

---

## Contents

1. [Project structure](#1-project-structure)
2. [Backend](#2-backend)
3. [Frontend](#3-frontend)
4. [Project-level files](#4-project-level-files)
5. [Running the project](#5-running-the-project)
6. [Known limitations and open points](#6-known-limitations-and-open-points)

---

## 1. Project structure

```
comp_303_Proje/
├── .gitignore            NEW
├── API.md                unchanged
├── README.md             changed (Running section)
├── CHANGES.md            NEW (this file)
├── frontend/             NEW folder – the three frontend files were moved here
│   ├── index.html        unchanged
│   ├── style.css         changed (1 line)
│   └── app.js            changed ("Analizde" fix)
└── backend/              NEW – the whole backend
    ├── .gitignore
    ├── README.md
    ├── requirements.txt
    ├── pytest.ini
    ├── app/
    │   ├── main.py, config.py, db.py, models.py, schemas.py,
    │   │   serializers.py, tasks.py
    │   ├── routers/      events.py, photos.py, stats.py, ws.py
    │   └── services/     storage.py, analysis.py, stats.py, realtime.py
    └── tests/
        ├── conftest.py, make_fixtures.py
        ├── test_api.py, test_analysis.py, test_stats.py,
        │   test_hardening.py, test_frontend.py
        └── fixtures/     sharp.jpg, blurred.jpg, dark.jpg
```

Created at runtime and not part of the code (ignored by git): `backend/.venv/`,
`backend/qever.db`, `backend/media/`, Python caches.

---

## 2. Backend

### 2.1 Technology

| Concern | Tool | Version installed |
|---|---|---|
| Language | Python | 3.14 |
| Web framework | FastAPI (Starlette) | 0.165 |
| Server | Uvicorn | 0.55 |
| Validation, settings | Pydantic, pydantic-settings | 2.14, 2.16 |
| Database | SQLAlchemy + SQLite | 2.1 |
| File uploads | python-multipart | 0.0.34 |
| Images | Pillow | 13.0 |
| Image analysis | OpenCV (headless) + NumPy | 4.14, 2.5 |
| AI quality model | PyTorch + open_clip (CLIP-IQA) | 2.15, 4.2 |
| Statistics | Pandas | 3.1 |
| Tests | pytest + httpx | 9.2, 0.29 |

### 2.2 Files and what they do

| File | Purpose |
|---|---|
| `app/main.py` | Creates the app: CORS, routers, `/media` files, the frontend at `/`, error handler. On startup it creates the database tables and media folder and resumes unfinished analyses. |
| `app/config.py` | All settings in one place: paths, upload limits, quality thresholds (70 / 40), analysis weights, CLIP model and prompts. Each can be overridden with a `QEVER_…` environment variable or a `.env` file. |
| `app/db.py` | Database connection and session. Turns on foreign keys in SQLite so deleting an event deletes its photos. |
| `app/models.py` | Database tables `events` and `photos`, with the indexes from the specification. |
| `app/schemas.py` | The JSON shapes from `API.md` (event, photo, upload result, statistics). |
| `app/serializers.py` | Turns a database row into the photo JSON and builds the WebSocket messages. |
| `app/tasks.py` | Background pipeline: analyse → save → broadcast. Limits parallel analyses and resumes interrupted ones. |
| `app/routers/events.py` | `GET /api/health`, `GET /api/events`, `POST /api/events` |
| `app/routers/photos.py` | Upload, list (filter and sort), get, delete photos |
| `app/routers/stats.py` | `GET /api/events/{id}/stats` |
| `app/routers/ws.py` | `WS /ws/events/{id}` |
| `app/services/storage.py` | Saves originals and thumbnails, makes file names safe and unique, builds `/media/...` URLs |
| `app/services/analysis.py` | Image quality analysis (pure function, no database or web code) |
| `app/services/stats.py` | Statistics with Pandas |
| `app/services/realtime.py` | Keeps track of open WebSocket connections per event and sends messages to them |

### 2.3 API

All routes follow `API.md`. Errors use the shape `{"detail": "..."}`.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | `{"status": "ok"}`; the frontend uses it to choose online or demo mode |
| GET | `/api/events` | Newest date first |
| POST | `/api/events` | 422 if `name` is missing |
| POST | `/api/events/{id}/photos` | Field `files`, many allowed; returns `{"uploaded": [...], "failed": [...]}` before analysis finishes |
| GET | `/api/events/{id}/photos` | `quality` = good / medium / bad, `sort` = newest / score_desc / score_asc |
| GET | `/api/photos/{id}` | 404 if missing |
| DELETE | `/api/photos/{id}` | Deletes the row, the original and the thumbnail |
| GET | `/api/events/{id}/stats` | Counts, average, distribution, uploads per hour, score histogram |
| WS | `/ws/events/{id}` | Sends `photo_uploaded`, then `analysis_done` |

### 2.4 Upload rules

Each file is handled on its own; one bad file never stops the others.

| Case | Result |
|---|---|
| Not an image, HEIC/HEIF | `"Unsupported format"` |
| Larger than 25 MB | `"File too large"` |
| More than 100 megapixels | `"Image too large"` (checked before decoding) |
| Broken, empty or SVG file | `"Unreadable image"` |
| Name already used | Saved with `_1`, `_2`, … |
| Name with Turkish letters or path parts | Made safe: `../Düğün Işık.jpg` → `Dugun_Isik.jpg` (the original name is kept in `filename`) |

### 2.5 Analysis and AI

The score is a weighted sum on a 0–100 scale, classified at 70 / 40 into good / medium / bad (the
same rule as `classify()` in the frontend).

| Part | Weight | Method |
|---|---|---|
| Sharpness of the whole photo | 40% | Variance of the Laplacian (OpenCV) |
| Sharpness of the faces | 20% | Faces found with OpenCV's Haar cascade; the blurriest face counts |
| Exposure | 20% | Mean brightness and the share of pure black / white pixels |
| CLIP-IQA | 20% | CLIP ViT-B-32 compares the photo with "Good photo." / "Bad photo." and "A high quality photo." / "A low quality photo." |

- The CLIP model is loaded once, on the first analysis. The first time ever it downloads about
  350 MB from Hugging Face. After that it loads in about 3 s per server start, and each photo
  takes about 0.1 s on the CPU.
- Results are deterministic: the same file always gets the same score.
- If CLIP cannot be loaded, the photo is marked `failed`. There is no silent fallback.
  `QEVER_USE_CLIP=false` turns CLIP off on purpose (weights then 50 / 25 / 25).

### 2.6 Reliability

- Analysis runs in background threads, at most 2 at a time, so the server stays responsive.
- Photos left in `processing` when the server stopped are analysed again on the next start.
- A failed analysis sets `status: "failed"` and `error`, and still sends `analysis_done`.
- If an upload fails halfway, its saved files are removed.
- Unexpected errors are logged with a traceback and return `{"detail": "Internal server error"}`.
- Uploads, analysis results and failures are logged to the console.
- The frontend is served from `frontend/` only; backend files (`qever.db`, `.env`, source code)
  cannot be downloaded through the web server.

### 2.7 Decisions that differ from or add to the specification

| Topic | Decision | Reason |
|---|---|---|
| OpenCV version | Pinned to 4.x | OpenCV 5 no longer includes the Haar face detector file |
| CLIP model name | `ViT-B-32-quickgelu` | OpenAI's weights were trained with QuickGELU; the plain `ViT-B-32` lowers accuracy |
| CLIP prompts | Two prompt pairs, averaged | More stable than a single pair |
| Default paths | `qever.db` and `media/` inside `backend/`, whatever folder the server is started from | Avoids creating a second database by accident |
| Frontend serving | The backend serves `frontend/` at `/` | One command and one address for everything (suggested in `API.md` §6.3) |
| Extra settings | `max_image_pixels`, `analysis_workers`, `frontend_dir`, `use_clip`, sharpness and exposure bounds | All tunable from `config.py` |
| Video | `video_count` comes from a `videos` column on the event (default 0); no video upload | As recommended in the specification |

### 2.8 Tests

Run with `cd backend && .venv/bin/python -m pytest` → **44 passed**.

| File | Tests | Covers |
|---|---|---|
| `test_api.py` | 12 | Health, events, uploads (mixed batch, too large, duplicate names), background analysis, WebSocket messages, filter and sort, delete, statistics, 404 cases |
| `test_analysis.py` | 13 | Sharp beats blurred, dark is darker, result shape, determinism, class thresholds at 39.9 / 40 / 69.9 / 70, CLIP ranking, CLIP load failure, CLIP turned off |
| `test_stats.py` | 4 | Histogram edges 0–100, empty event, only `processing` photos, failed photos ignored |
| `test_hardening.py` | 10 | Unusual image modes, unsafe file names, oversized images, SVG and empty files, failed analysis, delete during analysis, missing file, resume after restart, error shape |
| `test_frontend.py` | 5 | Page and assets served, API and WebSocket still reachable, backend files not exposed |

The tests use an in-memory database and a temporary media folder, so they never touch real data.

---

## 3. Frontend

### 3.1 Files moved into `frontend/`

`index.html`, `style.css` and `app.js` moved from the project root into `frontend/`, so the backend
can serve them. Their contents did not change because of the move; the page links its files with
relative paths.

### 3.2 `index.html`

No changes.

### 3.3 `style.css` – one line added

```css
.badge.failed { background: var(--red-soft); color: var(--red); }
```

The red style for the new "Analiz hatası" (analysis error) badge.

### 3.4 `app.js` – "Analizde" fix (59 lines added, 10 removed)

**Problem:** on the upload screen, photos stayed on "Analizde" (analyzing) forever, even after the
backend had finished them. The backend answers an upload before analysis is done, so the upload row
starts as "Analizde". When the `analysis_done` message arrived, the app refreshed the dashboard,
gallery and statistics, but never the upload list.

| Change | What it does |
|---|---|
| `failed: "Analiz hatası"` in `QUALITY_LABELS` | A label for photos whose analysis failed (before, they showed "undefined") |
| New `badgeClass()` and `badgeHtml()` | One place that decides which badge a photo shows: Analizde, Analiz hatası, or İyi / Orta / Kötü with the score |
| New `state.uploadItems` and `state.finished` | Remember which upload rows are waiting, and results that arrive before the upload response |
| New `finishPhoto()` | On `analysis_done`, updates the photo's upload row and the open detail window (the main fix) |
| New `watchUntilAnalysed()` | Backup: if the live message is missed, asks the server every 3 s (up to 2 minutes) until the photo is done |
| `handleLiveMessage()` | Calls `finishPhoto()`; shows a red message if analysis failed |
| `uploadOne()` | Uses `badgeHtml()` and starts tracking the row while it is analysed |
| `photoCard()` | Shows a score only for finished photos (failed ones no longer show "0") |
| `openPhoto()` | Uses `badgeClass()`; refreshing an already open detail window no longer throws an error |

**Verified in the browser:** with the live connection open, the row changed from "Analizde" to
"İyi · 88" within about 2.5 s; with the connection closed on purpose, the backup check updated it
within about 4.5 s. No console errors.

**Not changed:** the backend address (`http://localhost:8000`), demo mode, charts and layout. The
frontend still follows `API.md`.

---

## 4. Project-level files

| File | Change |
|---|---|
| `.gitignore` (root) | New. Ignores Python caches, `.venv/`, `*.db`, `backend/media/`, `.env`, `.claude/`, editor folders, `.DS_Store`, logs |
| `backend/.gitignore` | New. Same rules for the backend folder (redundant with the root file, kept on purpose) |
| `README.md` | "Running" section rewritten: one command starts backend and frontend |
| `backend/README.md` | New: setup, run, test, configuration, milestone status, hardening notes |

With these rules a commit contains 39 files (about 0.5 MB). `.venv`, photos, databases and caches
stay on the local machine.

---

## 5. Running the project

First time only:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Every time:

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open **http://localhost:8000**. The badge at the top right shows **Backend bağlı**.

To run the API only, without the page: `QEVER_FRONTEND_DIR=/nonexistent` in front of the command.

---

## 6. Known limitations and open points

- **HEIC** (iPhone default format) is rejected. Support can be added with `pillow-heif`.
- **Video upload** is not implemented; `video_count` is always 0 unless set in the database.
- **CLIP weights** need internet the first time (about 350 MB).
- **500 errors** come back without CORS headers, so when the frontend runs on another port the
  browser shows "Sunucuya ulaşılamadı" instead of the error text. The server log has the details.
- **Score tuning:** the weights and the CLIP prompts were checked on three synthetic test images
  only. They should be checked on real event photos.
- **`requirements.txt`** gives minimum versions (`>=`). For fully reproducible installs, save the
  exact tested versions as well (`pip freeze`).
- **No favicon:** browsers request `/favicon.ico` and get a harmless 404.
- **Docker** is not set up yet.
