"""Điểm khởi động. Chạy dev: uv run fastapi dev app/main.py"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.app_logging import configure_app_logging
from app.core.config import settings
from app.realtime.hub import hub

logger = logging.getLogger("queryx.system")
configure_app_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "QueryX backend started",
        extra={"event": "system.backend_started", "environment": settings.environment},
    )
    try:
        yield
    finally:
        await hub.shutdown()
        logger.info(
            "QueryX backend stopped",
            extra={"event": "system.backend_stopped", "environment": settings.environment},
        )


app = FastAPI(
    title=settings.app_name,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api_router, prefix=settings.api_prefix)
