"""Close timed exam attempts even when the student has left the page."""

import asyncio
import logging

from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal
from app.modules.workspace.realtime import publish_change
from app.modules.workspace.repository import attempts as attempt_repo
from app.modules.workspace.services import attempts as attempt_service

logger = logging.getLogger("app.modules.workspace.expiration")
BATCH_SIZE = 50


def _due_attempts(after_id: int) -> list[dict]:
    with SessionLocal() as db:
        return attempt_repo.expired_exam_attempts(db, after_id, BATCH_SIZE)


def _finish_and_publish(attempt_id: int, user_id: int) -> None:
    with SessionLocal() as db:
        result = attempt_service.finish_attempt(db, attempt_id, user_id, expired_only=True)
    if result is not None:
        publish_change("attempt_finished", int(result["roomId"]), result, user_id)


async def finalize_expired_attempts(stop: asyncio.Event) -> None:
    after_id = 0
    while not stop.is_set():
        try:
            attempts = await run_in_threadpool(_due_attempts, after_id)
        except Exception as error:
            logger.warning("Could not load expired exam attempts: %s", type(error).__name__)
            attempts = []

        # Continue past a failed attempt and retry it on the next scan.
        after_id = attempts[-1]["attempt_id"] if len(attempts) == BATCH_SIZE else 0
        for attempt in attempts:
            if stop.is_set():
                return
            attempt_id = attempt["attempt_id"]
            try:
                await run_in_threadpool(_finish_and_publish, attempt_id, attempt["user_id"])
            except Exception as error:
                logger.warning(
                    "Could not finalize expired exam attempt %s: %s",
                    attempt_id,
                    type(error).__name__,
                )

        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5 if after_id else 5)
        except TimeoutError:
            pass
