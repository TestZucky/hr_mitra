"""What the worker's interview tasks are called on the queue (D21).

On their own, importing nothing of any feature, for the reason `applications/screening.py`
holds `SCREENING_TASK`: the features that queue these (applications, jobs) are
imported by this one's service, and a name kept there would make them import
each other.
"""

from uuid import UUID

from app.core.queue import TaskQueue

INVITE_TASK = "interviews.invite"
SCORE_TASK = "interviews.score"
# The sweep that completes a call the server heard to its end but whose
# recording never arrived: our failure, never the candidate's.
UNSENT_TASK = "interviews.complete_unsent"
# The sweep that gives back the AI phone screen of a link that ran out unused.
GIVE_BACK_TASK = "interviews.give_back_expired"

# Labels, not `application_id`: `FailApplicationMiddleware` marks an
# application FAILED when a task carrying *its* labels runs out of retries, and
# an interview that could not be sent or scored is not a CV that could not be
# read.
INTERVIEW_LABEL = "interview_subject"


def queue_interview_invite(queue: TaskQueue, hr_user_id: UUID, application_id: UUID) -> None:
    """Ask the worker to send this candidate their link. The worker checks
    again that they are in the telephonic round and have none yet, so asking
    twice sends one."""
    queue.enqueue(
        INVITE_TASK,
        labels={INTERVIEW_LABEL: str(application_id)},
        application_id=str(application_id),
        hr_user_id=str(hr_user_id),
    )
