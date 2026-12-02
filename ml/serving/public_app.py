"""The public demo as one web service: the built website at / and the prediction API under /api.

    VERITAS_PUBLIC=1 uvicorn public_app:app --app-dir ml/serving

Local use is unchanged (run_frontend.py). Importing this module turns public mode on, so a hosted copy can
never serve saved cases or real-company examples by a missing setting.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

os.environ["VERITAS_PUBLIC"] = "1"

import api  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

MAX_BODY_BYTES = 3_000_000  # a little over the longest filing text the API accepts


def site_dir() -> Path:
    return Path(os.environ.get("VERITAS_SITE", Path(__file__).resolve().parents[2] / "frontend" / "dist")).resolve()


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with api.app.router.lifespan_context(api.app):  # a mounted app does not start itself: load the model
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method in ("POST", "PATCH", "PUT"):
        length = request.headers.get("content-length", "")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "the request is too large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


app.mount("/api", api.app)


@app.get("/{path:path}")
def website(path: str) -> FileResponse:
    """A built file, or the page itself for any other address (the website does its own routing)."""
    root = site_dir()
    wanted = (root / path).resolve()
    if wanted.is_file() and wanted.is_relative_to(root):
        return FileResponse(wanted)
    if path.startswith("assets/") or not (root / "index.html").is_file():
        raise HTTPException(404, detail="not found")
    return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
