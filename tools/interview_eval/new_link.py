"""A fresh interview link for the eval's test candidate, on the local stack only.

Run inside the API container, as `run.mjs` does:

    docker compose exec -T -e PYTHONPATH=/app api python - < tools/interview_eval/new_link.py

Takes the candidate of the most recent interview, puts them back in the
telephonic round (a call scored FAIL moves them out), clears the hourly resend
limit (twenty calls in a row would pass it), and sends a new link, which the
log mailer prints and this prints as `LINK <url>`. Refuses anything but dev.
"""

import asyncio
import logging

from sqlalchemy import select, update

from app.core.config import load_settings, require_dev
from app.core.db import create_database_engine, create_session_factory
from app.core.llm import create_llm_client
from app.core.mailer import create_mailer
from app.core.ownership import Scope
from app.core.redis import create_redis_client
from app.features.applications.model import Application, ApplicationStatus
from app.features.interviews import service
from app.features.interviews.model import Interview
from app.features.interviews.rate_limit import INTERVIEW_RESEND


class _Link(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        link = getattr(record, "link", None)
        if link:
            print("LINK", link, flush=True)


async def main() -> None:
    settings = load_settings()
    require_dev(settings, "the interview eval")
    logging.getLogger().addHandler(_Link())
    logging.getLogger().setLevel(logging.INFO)
    redis = create_redis_client(str(settings.redis_url))
    sessions = create_session_factory(create_database_engine(str(settings.database_url)))
    async with sessions() as db:
        latest = (
            await db.scalars(select(Interview).order_by(Interview.created_at.desc()).limit(1))
        ).one()
        await db.execute(
            update(Application)
            .where(Application.id == latest.application_id)
            .values(status=ApplicationStatus.TELEPHONIC_ROUND)
        )
        async for key in redis.scan_iter(f"{INTERVIEW_RESEND.name}:*"):
            await redis.delete(key)
        await service.resend(
            db,
            Scope(db, latest.hr_user_id),
            redis,
            create_mailer(settings),
            create_llm_client(settings),
            settings,
            "127.0.0.1",
            latest.application_id,
        )
        await db.commit()


asyncio.run(main())
