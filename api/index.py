"""Vercel entrypoint (and local server): the analysis API is mounted under /api.

Vercel serves public/ as static files and routes /api/* here (see vercel.json).
Locally, `uvicorn api.index:app` serves both the API and the UI.
"""
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kvis.api import create_app  # noqa: E402

core = create_app()
app = FastAPI(title="Kasparro AI-visibility service", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api", include_in_schema=False)
def api_root():
    return RedirectResponse("/api/docs")


app.mount("/api", core)


if (ROOT / "public").is_dir():  # local convenience; on Vercel the CDN serves public/
    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="ui")
