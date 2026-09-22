"""Reading requirements out of a job description, on the worker (T13.1).

The first task this product registers. It is glue and nothing else: a session
of its own, the `Scope` that says whose job this is, and the service call that
holds the rules — the same shape a route handler has, with the queue in place
of HTTP.

**A task is built with its collaborators rather than reaching for them.** There
is no request here to hang a session or a model client off, and a module-level
one would be built at import time by whatever imported this — including the
API, which never runs it. `app/worker.py` calls the factory below once, with
the things that process owns, and registers what it returns under
`requirements.EXTRACTION_TASK`.
"""

from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.llm import LlmClient
from app.core.ownership import Scope
from app.features.jobs import service


def extract_requirements_task(
    session_factory: async_sessionmaker[AsyncSession], llm: LlmClient
) -> Callable[[str, str], Awaitable[None]]:
    """Build the task that fills `jobs.requirements` for one job.

    The arguments arrive as strings: they travel through Redis as JSON, so a
    UUID goes in as text and would come back as text whatever it was sent as.
    Parsing them here means a malformed one fails at the edge of the task
    rather than inside a query.
    """

    async def extract_job_requirements(job_id: str, hr_user_id: str) -> None:
        async with session_factory() as session:
            scope = Scope(session, UUID(hr_user_id))
            await service.extract_requirements(session, scope, llm, UUID(job_id))
            # The task is the unit of work, the way a request is for the API:
            # what the service wrote lands here or not at all.
            await session.commit()

    return extract_job_requirements
