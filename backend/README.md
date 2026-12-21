# Qever AI – Backend

FastAPI backend for the Qever AI frontend. Contract: `../API.md`.

## Setup

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run

```bash
cd backend
.venv/bin/uvicorn app.toolkit.server:app --reload --port 8000
```

Then open **http://localhost:8000**: the backend also serves the frontend from `../frontend`
(only that folder; backend files are never exposed). The status badge shows **Backend bağlı**.
API routes, `/ws` and `/media` take precedence over the frontend files.
Photos are stored in `backend/media/`, the database in `backend/qever.db`.

## Test

```bash
cd backend
.venv/bin/python -m pytest
```

`tests/make_fixtures.py` regenerates the sample images in `tests/fixtures/`.

## Configuration

All settings live in `app/config.py` and can be overridden with `QEVER_`-prefixed
environment variables or a `.env` file, e.g. `QEVER_MAX_UPLOAD_MB=50`.

The quality thresholds (70 / 40) must stay equal to `classify()` in `app.js`.

## Status

| Milestone | State |
|---|---|
| 1 Skeleton | done |
| 2 Photos | done |
| 3 Analysis (sharpness, exposure, faces) | done |
| 4 Realtime (WebSocket) | done |
| 5 Statistics (Pandas) | done |
| 6 CLIP-IQA | done – open_clip `ViT-B-32-quickgelu` (OpenAI weights), prompts "Good photo." / "Bad photo." and "A high quality photo." / "A low quality photo." |
| 7 Hardening | done – see below |

Notes:
- CLIP weights (~350 MB) download from Hugging Face on the first analysis, then load from
  `~/.cache/huggingface` (about 3 s, once per server start). Each photo then takes ~0.1 s on CPU.
  If the model cannot load, photos are marked `failed`; there is no silent fallback.
  `QEVER_USE_CLIP=false` drops the CLIP part (weights 50 / 25 / 25) – keep it fixed per event.
- OpenCV is pinned to 4.x because 5.x no longer bundles the Haar face cascade.
- HEIC is rejected with `"Unsupported format"`.

## Hardening

- **Upload limits:** files over `max_upload_mb` (25) fail with `"File too large"`; images over
  `max_image_pixels` (100 MP) fail with `"Image too large"` before they are decoded.
  Non-images, SVG, HEIC and broken files fail per file; the rest of the batch still uploads.
- **File names** are reduced to safe ASCII (`Düğün Işık.jpg` → `Dugun_Isik.jpg`), cannot leave the
  event folder, and get `_1`, `_2`… on collisions. The original name is kept in `filename`.
- **Analysis load:** at most `analysis_workers` (2) analyses run at once, off the event loop.
- **Restarts:** photos still `processing` when the server stopped are re-analysed on startup.
- **Failures:** analysis errors mark the photo `failed` with `error` set and still send
  `analysis_done`. Unexpected server errors are logged with a traceback and return
  `{"detail": "Internal server error"}` (500).
- **Logging:** uploads, analysis results and failures are logged to the console.

Tests: `test_api.py` (endpoints), `test_analysis.py` (scores, thresholds, CLIP),
`test_stats.py` (buckets, edge cases), `test_hardening.py` (the points above).
