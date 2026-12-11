"""Điểm khởi động. Chạy dev: uv run fastapi dev app/main.py"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.app_logging import configure_app_logging
from app.core.config import settings
from app.modules.workspace.jobs.expiration import finalize_expired_attempts
from app.modules.workspace.jobs.sepolia import publish_grade_proofs
from app.realtime.hub import hub

logger = logging.getLogger("queryx.system")
configure_app_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    started_at = datetime.now(UTC)
    stop_workers = asyncio.Event()
    workers = [asyncio.create_task(finalize_expired_attempts(stop_workers))]
    if settings.sepolia_configured:
        workers.append(asyncio.create_task(publish_grade_proofs(stop_workers, started_at)))
    logger.info(
        "QueryX backend started",
        extra={"event": "system.backend_started", "environment": settings.environment},
    )
    try:
        yield
    finally:
        stop_workers.set()
        await asyncio.gather(*workers)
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
