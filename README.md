# Qever AI – Frontend

The user interface of Qever AI, a smart event and photo analysis system.
It is written in Python with Streamlit. This branch contains only the frontend.

```
├── frontend/
│   ├── app.py              # Pages, dialogs and charts
│   ├── api_client.py       # One function per backend endpoint
│   ├── requirements.txt    # Python packages
│   ├── .streamlit/         # Colours and upload limit
│   └── tests/              # Automated tests (no backend needed)
└── API.md                  # API contract between frontend and backend
```

## Running

The frontend needs the backend on port 8000. The complete project, with the
backend, is in the `integration` branch.

```bash
cd frontend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

On Windows, use `python` and `.venv\Scripts\` instead of `python3` and `.venv/bin/`.
Then open http://localhost:8501.

## Tests

```bash
cd frontend
.venv/bin/python -m pytest
```

## Screens

- **Panel:** Event summary, latest photos, delete an event
- **Yükle:** Upload many photos and see the results
- **Galeri:** Filter by quality class, sort, search, photo details
- **İstatistik:** Charts for quality distribution, hourly uploads, and scores
