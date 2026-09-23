"""Sending the verification link — and, in dev, deliberately not sending it.

The seam a real provider lands on, and the reason `prod_violations()` refuses
to boot prod until one does: the implementation here writes the link to the log
and delivers nothing. That is right for dev, where a message reaching a real
inbox would be a bug, and unusable in prod, where nobody would ever verify.

In `auth` because it is the only feature that sends anything. It moves to
`app/core/` when a second one does.
"""

import logging
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)


class Mailer(Protocol):
    """What the rest of the feature is allowed to know about sending email."""

    async def send_verification_link(self, *, email: str, link: str) -> None: ...


class LoggingMailer:
    """**Dev only.** Writes the link where a developer can click it.

    The address is not logged, even here: the rule against personal data in
    logs does not have a dev exemption, and a dev log is the one most likely to
    be pasted into a chat. The link identifies the account well enough — it is
    the only one being registered on a laptop.
    """

    async def send_verification_link(self, *, email: str, link: str) -> None:
        logger.info(
            "verification link not sent",
            extra={"event": "auth.verification_link", "link": link},
        )


def create_mailer(settings: Settings) -> Mailer:
    """The mailer this instance uses, chosen once from configuration.

    One arm, and that is the point: until now `main.py` constructed the dev
    mailer itself, so `EMAIL_PROVIDER` was a setting nothing consulted and a
    real provider would have meant changing the composition root rather than
    adding to this. The shape is `create_llm_client(settings)`'s, so the two
    places this application picks a provider from configuration read alike.

    What keeps `log` out of prod is `prod_violations()`, not a second check
    here — a rule written twice is a rule that gets changed once.
    """
    if settings.email_provider == "log":
        return LoggingMailer()
