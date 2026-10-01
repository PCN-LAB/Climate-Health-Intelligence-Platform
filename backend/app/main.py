from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.data.build import build_database
from app.data import graph_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("chip.main")

app = FastAPI(title="CHIP Serving API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*", "X-CHIP-Reviewer"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    # ApiProblem (app/problems.py) stuffs the full RFC-7807-ish body into
    # `detail` as a dict already; plain HTTPExceptions (e.g. FastAPI's own
    # 404 for unknown routes) carry a string — normalize both to the
    # contract's { title, status, detail } shape.
    if isinstance(exc.detail, dict):
        body = exc.detail
    else:
        body = {"title": str(exc.detail), "status": exc.status_code}
    return JSONResponse(status_code=exc.status_code, content=body, headers={"Cache-Control": "no-store"})


@app.on_event("startup")
def on_startup():
    logger.info("building dataset from %s", config.GOLD_DIR)
    build_database()
    logger.info("dataset ready")
    # Opens the pre-built Oxigraph store read-only (a few ms — the store is
    # already indexed on disk, see app/data/graph_store.py). Never raises:
    # if the store hasn't been built yet, /api/graph* endpoints 503 with a
    # clear message and every other endpoint is unaffected. The knowledge
    # graph's "concept catalog" (the small node/edge projection the /api/graph*
    # endpoints actually serve) is NOT built here — it's built lazily on the
    # first graph request so it never adds to boot time.
    graph_store.try_open()
    # Demo-mode synthetic KG store (see app/data/graph_store.py docstring).
    # Never raises: if the synthetic .nt export doesn't exist yet, this logs
    # a warning and mode=synthetic KG endpoints 4xx until it does.
    graph_store.try_open_synthetic()


# Routers are registered here, one per contract endpoint. Each module is
# router.py (thin) + service.py (logic against the DuckDB tables built in
# app/data/build.py) per ADR-001's modular-monolith shape, scoped down for
# this MVP (no auth/serving-schema modules — out of scope per the brief).
from app.modules.health.router import router as health_router  # noqa: E402
from app.modules.meta.router import router as meta_router  # noqa: E402
from app.modules.map.router import router as map_router  # noqa: E402
from app.modules.timeseries.router import router as timeseries_router  # noqa: E402
from app.modules.district.router import router as district_router  # noqa: E402
from app.modules.top.router import router as top_router  # noqa: E402
from app.modules.national_timeseries.router import router as national_router  # noqa: E402
from app.modules.quality.router import router as quality_router  # noqa: E402
from app.modules.graph.router import router as graph_router  # noqa: E402
from app.modules.trends.router import router as trends_router  # noqa: E402
from app.modules.nlp.router import router as nlp_router  # noqa: E402
from app.modules.pipeline.router import router as pipeline_router  # noqa: E402
from app.modules.forecast.router import router as forecast_router  # noqa: E402
from app.modules.curation.router import router as curation_router  # noqa: E402

app.include_router(health_router)
app.include_router(meta_router)
app.include_router(map_router)
app.include_router(timeseries_router)
app.include_router(district_router)
app.include_router(top_router)
app.include_router(national_router)
app.include_router(quality_router)
app.include_router(graph_router)
app.include_router(nlp_router)
app.include_router(trends_router)
app.include_router(pipeline_router)
app.include_router(forecast_router)
app.include_router(curation_router)
