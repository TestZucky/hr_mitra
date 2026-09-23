"""Sending the verification link — and, in dev, deliberately not sending it.

Two implementations behind one `Protocol`, chosen by `EMAIL_PROVIDER` at
startup: `LoggingMailer` writes the link to the log and delivers nothing, which
is right for a laptop where a message reaching a real inbox would be a bug, and
`ResendMailer` is the real one (D15). `prod_violations()` refuses to boot prod
on the first, because an instance that cannot send is one where nobody can
finish signing up.

In `auth` because it is the only feature that sends anything. It moves to
`app/core/` when a second one does.
"""

import logging
from typing import Protocol

import httpx2

from app.core.config import ConfigurationError, Settings
from app.core.metrics import record_email
from app.features.auth.tokens import LIFETIME_SECONDS

logger = logging.getLogger(__name__)

# Where Resend takes a send. One endpoint, one verb — there is no SDK here on
# purpose: the official one is synchronous, and a blocking HTTP call inside an
# async request handler stops the event loop for every other request in flight.
#
# `httpx2` rather than `httpx`: it is what the model SDK already brings into
# the image, so this adds no second HTTP stack. Plain `httpx` is the test
# client's, and stays a dev dependency.
RESEND_ENDPOINT = "https://api.resend.com/emails"

# How long one send may take before it is given up on. Seconds rather than the
# model client's minute: a signup is a person waiting on a form, and a provider
# that has said nothing for this long is not slow, it is gone.
REQUEST_TIMEOUT_SECONDS = 10.0

# How long the link in the email is good for, said in the email itself. Derived
# from the token rather than written out, so shortening one cannot leave the
# other telling people something that is no longer true.
LINK_LIFETIME_HOURS = LIFETIME_SECONDS // 3600

SUBJECT = "Confirm your email address"

# Both bodies, because a mail client shows whichever it can and some people
# read plain text by choice. **No images, no tracking pixel and one link**: the
# more a verification email looks like marketing, the more often it is filtered
# as marketing — and this is the one email that must arrive.
TEXT_BODY = """Confirm your email address to finish setting up your HR Mitra account:

{link}

The link is good for {hours} hours. If you did not sign up, ignore this email:
nobody can confirm this address without the link above.
"""

HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Confirm your email address to finish setting up your
      HR Mitra account.</p>
    <p style="margin: 0 0 16px;">
      <a href="{link}" style="display: inline-block; padding: 10px 16px; border-radius: 6px;
        background: #18181b; color: #ffffff; text-decoration: none;">Confirm my email</a>
    </p>
    <p style="margin: 0 0 16px; color: #52525b;">Or paste this into your browser:<br>
      <a href="{link}" style="color: #52525b;">{link}</a></p>
    <p style="margin: 0; color: #52525b;">The link is good for {hours} hours. If you did not
      sign up, ignore this email: nobody can confirm this address without the link above.</p>
  </body>
</html>
"""


class MailerError(Exception):
    """A verification email that did not get sent.

    A plain exception rather than an `AppError`: what a failed send means
    depends on what was being done. Signing up keeps the account and carries
    on; asking for the link again has nothing else to give back, so that one
    becomes a 503. Both decisions are in `service.py`, where the difference
    lives.
    """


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


class ResendMailer:
    """The real one (D15). Sends the verification email through Resend's API.

    Takes its HTTP client rather than building one, the way `OpenAiLlmClient`
    takes the SDK: the credential and the timeout are decided once in
    `create_mailer()`, and a test hands in a transport that answers without a
    network.
    """

    def __init__(self, client: httpx2.AsyncClient, *, sender: str) -> None:
        self._client = client
        self._sender = sender

    async def send_verification_link(self, *, email: str, link: str) -> None:
        """Send it, or raise `MailerError` saying why not.

        **The address never reaches a log or a metric**, on either path. It is
        in the request body because that is what a send is; it is not in what
        we keep afterwards, and a failed send is worth exactly one line saying
        the provider would not take it.
        """
        body = {
            "from": self._sender,
            "to": [email],
            "subject": SUBJECT,
            "text": TEXT_BODY.format(link=link, hours=LINK_LIFETIME_HOURS),
            "html": HTML_BODY.format(link=link, hours=LINK_LIFETIME_HOURS),
        }
        try:
            response = await self._client.post(RESEND_ENDPOINT, json=body)
            response.raise_for_status()
        except httpx2.HTTPStatusError as exc:
            # **Counted before it is raised**, like a refused model call: a
            # send that never happened is the one an alert is written about,
            # and a success-only counter shows an outage as silence.
            record_email("refused")
            # The status is the one thing that says what to do next — 401 is a
            # key to fix, 422 is a sender the domain does not own, 429 is the
            # daily cap. The body is not logged: it quotes the address back.
            logger.warning(
                "the provider refused the verification email",
                extra={
                    "event": "auth.verification_email_failed",
                    "status": exc.response.status_code,
                },
            )
            raise MailerError(
                f"the provider refused the send with HTTP {exc.response.status_code}"
            ) from exc
        except httpx2.HTTPError as exc:
            record_email("unreachable")
            logger.warning(
                "the provider could not be reached to send the verification email",
                extra={"event": "auth.verification_email_failed", "err": type(exc).__name__},
            )
            raise MailerError(f"the provider could not be reached: {type(exc).__name__}") from exc

        record_email("sent")


def create_mailer(settings: Settings) -> Mailer:
    """The mailer this instance uses, chosen once from configuration.

    The shape is `create_llm_client(settings)`'s, so the two places this
    application picks a provider from configuration read alike.

    What keeps `log` out of prod is `prod_violations()`, not a second check
    here — a rule written twice is a rule that gets changed once.
    """
    if settings.email_provider == "log":
        return LoggingMailer()

    # Both are checked here rather than trusted, because the failure otherwise
    # arrives on the first stranger who tries to sign up — hours after the
    # deploy that caused it, and invisible until somebody says they never got
    # the email.
    #
    # **Empty counts as unset.** A variable that is declared and blank is the
    # ordinary way a value goes missing — `RESEND_API_KEY=` in a file, or a
    # compose default for a variable nobody set — and it arrives here as
    # `SecretStr('')` rather than as `None`. This is the third place with that
    # shape, after the model key and the Sentry DSN, and both of those got here
    # by a blank value being read as a configured one.
    if settings.resend_api_key is None or not settings.resend_api_key.get_secret_value():
        raise ConfigurationError("EMAIL_PROVIDER is resend but RESEND_API_KEY is not set")
    if not settings.email_from:
        raise ConfigurationError("EMAIL_PROVIDER is resend but EMAIL_FROM is not set")

    return ResendMailer(
        httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {settings.resend_api_key.get_secret_value()}"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        ),
        sender=settings.email_from,
    )
