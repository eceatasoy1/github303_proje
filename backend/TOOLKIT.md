# Qever AI – Toolkit (advanced Python layer)

The toolkit adds the course topics that the backend did not cover yet.
It lives in its own package, `backend/app/toolkit/`, and **does not change any existing file**.
It only imports from the team's code (`models`, `db`, `config`, `services/analysis`).

## Course topics and where they are

| Course topic | Where | What it does in Qever |
|---|---|---|
| Python OOP | `analyzers.py`, `scraping.py`, `concurrency.py` | `PhotoImage`, `Analyzer` class hierarchy, `VenueInfo`, `ThreadedBatchAnalyzer` |
| Data structures & algorithms | `algorithms.py` | Merge sort, quick sort, binary search, heap top-k, perceptual hash (dHash), union-find duplicate groups |
| Performance comparison | `benchmark.py` | Same job done in different ways, timed, results checked to be equal |
| Virtual environment | `requirements-toolkit.txt` | Installed into the same `.venv` as the backend |
| Decorators | `decorators.py` | `@timed`, `@logged`, `@memoize` (hand-written thread-safe LRU), `@rate_limited` |
| Metaclasses | `analyzers.py` | `AnalyzerMeta` registers every new analysis plugin automatically and validates it |
| Threading | `concurrency.py` | Worker threads analyse a batch of photos |
| Thread synchronization | `concurrency.py`, `decorators.py` | `queue.Queue` (producer/consumer), `threading.Lock`, `threading.Barrier` |
| Race condition | `concurrency.py` | `UnsafeTally` loses updates, `SafeTally` fixes it with a Lock |
| Multiprocessing | `parallel.py` | `multiprocessing.Pool` analyses photos on several CPU cores |
| Data encoding | `encoding.py` | CSV (UTF-8 with BOM for Excel) and JSON export/import, Turkish letters kept |
| Socket programming | (team) `routers/ws.py` | already done with WebSocket |
| Web scraping | `scraping.py` | Venue info from Wikipedia, with allow-list, robots.txt and rate limit |
| Data science | (team) `services/stats.py` | already done with Pandas / NumPy |
| Machine learning | (team) `services/analysis.py` | already done with CLIP-IQA |

## Setup (once)

```bash
cd backend
python3 -m venv .venv                                  # skip if .venv already exists
.venv/bin/pip install -r requirements-toolkit.txt      # backend packages + requests + beautifulsoup4
```

## Run the app with the toolkit endpoints

```bash
cd backend
.venv/bin/uvicorn app.toolkit.server:app --reload --port 8000
```

Open http://localhost:8000. The frontend and every team endpoint work as before.
`app.main:app` still works too; `app.toolkit.server:app` only adds these routes:

| Method | Path | Returns |
|---|---|---|
| GET | `/api/events/{id}/export.csv` | Photos as a CSV download |
| GET | `/api/events/{id}/duplicates?max_distance=6` | Groups of near-duplicate photos and which one to keep |
| GET | `/api/events/{id}/top?k=5` | The k best analysed photos |
| GET | `/api/events/{id}/above?min_score=70` | Analysed photos with score ≥ min_score, best first |
| GET | `/api/venues?name=Çırağan Sarayı&lang=tr` | Venue summary, location and coordinates |
| GET | `/api/toolkit/plugins` | Names of the registered analyzer plugins |

## Command line

```bash
cd backend
.venv/bin/python -m app.toolkit plugins
.venv/bin/python -m app.toolkit analyze tests/fixtures --mode thread --workers 4   # or seq / process
.venv/bin/python -m app.toolkit duplicates tests/fixtures
.venv/bin/python -m app.toolkit race-demo
.venv/bin/python -m app.toolkit benchmark --folder tests/fixtures --csv benchmark.csv
.venv/bin/python -m app.toolkit export 1 --out event1.csv          # event id 1 from qever.db
.venv/bin/python -m app.toolkit venue "Çırağan Sarayı"
```

## Tests

```bash
cd backend
.venv/bin/python -m pytest tests/test_toolkit_*.py     # toolkit only: 56 tests, offline
.venv/bin/python -m pytest                             # whole project
```

The toolkit tests turn CLIP off and use local test data (including a sample HTML page),
so they need no internet. The team's CLIP tests download the model on their first run.

## Files added

```
backend/
├── TOOLKIT.md
├── requirements-toolkit.txt
├── app/toolkit/
│   ├── __init__.py      topic map
│   ├── __main__.py      command line
│   ├── decorators.py
│   ├── algorithms.py
│   ├── analyzers.py     metaclass plugins
│   ├── concurrency.py   threads, Queue, Lock, race condition
│   ├── parallel.py      multiprocessing
│   ├── benchmark.py
│   ├── encoding.py
│   ├── scraping.py
│   ├── api.py           APIRouter + install()
│   └── server.py        team app + toolkit routes
└── tests/
    ├── toolkit_conftest_helpers.py
    ├── test_toolkit_decorators.py
    ├── test_toolkit_algorithms.py
    ├── test_toolkit_analyzers.py
    ├── test_toolkit_concurrency.py
    ├── test_toolkit_parallel_benchmark.py
    ├── test_toolkit_encoding.py
    ├── test_toolkit_scraping.py
    ├── test_toolkit_api.py
    └── fixtures/venue_sample.html
```
