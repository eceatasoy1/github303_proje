# Qever AI

A smart event and photo analysis system based on Python.

## Folder structure


```
github303_proje/
├── backend/        # FastAPI (Python) – analysis, database, statistics
├── frontend/       # User interface in Python (Streamlit)
├── database.sql    # Optional PostgreSQL / Supabase schema
└── API.md          # API contract between frontend and backend
```

## Setup (once)

Python 3.13 is tested. The packages need an internet connection.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -r ../frontend/requirements.txt
```

On Windows, use `python` and `.venv\Scripts\` instead of `python3` and `.venv/bin/`.

## Running

The backend and the frontend run at the same time, each in its own terminal.

Terminal 1, backend:

```bash
cd backend
.venv/bin/uvicorn app.main:app --port 8000
```

Terminal 2, frontend:

```bash
cd frontend
../backend/.venv/bin/python -m streamlit run app.py
```

Then open **http://localhost:8501**. **Backend bağlı** appears on the left.

The first photo analysis downloads the CLIP model (about 350 MB, once).

## Tests

```bash
cd backend && .venv/bin/python -m pytest
cd ../frontend && ../backend/.venv/bin/python -m pytest
```

## Screens

- **Dashboard (Panel):** Event summary, latest photos, delete an event
- **Upload (Yükle):** Upload many photos and see the results
- **Gallery (Galeri):** Filter by quality class, sort, search, photo details
- **Statistics (İstatistik):** Charts for quality distribution, hourly uploads, and scores
- The page refreshes by itself while photos are being analysed

For API addresses and data formats, see the `API.md` file.
