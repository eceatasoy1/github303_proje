"""The full app: the team's backend and frontend plus the toolkit endpoints.

Run from the backend folder:
    uvicorn app.toolkit.server:app --reload --port 8000

Everything from app.main works exactly as before (same database, same frontend
at http://localhost:8000). The toolkit only adds its own /api/... routes.
"""
from app.main import create_app
from app.toolkit.api import install

app = install(create_app())
