"""Every email the product sends, the two codes (confirming an address, and
an owner's second step at sign-in), a candidate's interview link, and the HR's
interview result, and, in dev, deliberately sending none of them.

Two implementations behind one `Protocol`, chosen by `EMAIL_PROVIDER` at
startup: `LoggingMailer` writes the code to the log and delivers nothing, which
is right for a laptop where a message reaching a real inbox would be a bug, and
`ResendMailer` is the real one (D15). `prod_violations()` refuses to boot prod
on the first, because an instance that cannot send is one where nobody can
finish signing up.

In `app/core/` since interviews became the second feature to send anything;
it was `auth`'s until then.
"""

import logging
from html import escape
from typing import Annotated, Protocol

import httpx2
from fastapi import Depends, Request

from app.core.config import ConfigurationError, Settings
from app.core.metrics import record_email

logger = logging.getLogger(__name__)

# Where Resend takes a send. One endpoint, one verb, there is no SDK here on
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

SUBJECT = "Your HR Mitra confirmation code"

# Both bodies, because a mail client shows whichever it can and some people
# read plain text by choice. **No images, no tracking pixel and no link**: the
# more a verification email looks like marketing, the more often it is filtered
# as marketing, and this is the one email that must arrive (D4, revised).
TEXT_BODY = """Your HR Mitra confirmation code is {code}

Type it on the page you signed up on to finish setting up your account. It is
good for {minutes} minutes. If you did not sign up, ignore this email: nobody
can confirm this address without the code.
"""

HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Your HR Mitra confirmation code is</p>
    <p style="margin: 0 0 16px; font-size: 28px; font-weight: 600; letter-spacing: 4px;">{code}</p>
    <p style="margin: 0; color: #52525b;">Type it on the page you signed up on to finish setting
      up your account. It is good for {minutes} minutes. If you did not sign up, ignore this
      email: nobody can confirm this address without the code.</p>
  </body>
</html>
"""


CODE_SUBJECT = "Your HR Mitra sign-in code"

# No link at all: a code is typed, and an email that asks for one while
# offering a button is what a phishing email looks like.
CODE_TEXT_BODY = """Your HR Mitra sign-in code is {code}

It is good for {minutes} minutes and can be used once. If you did not just try
to sign in, somebody has your password: change it.
"""

CODE_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Your HR Mitra sign-in code is</p>
    <p style="margin: 0 0 16px; font-size: 28px; font-weight: 600; letter-spacing: 4px;">{code}</p>
    <p style="margin: 0; color: #52525b;">It is good for {minutes} minutes and can be used once.
      If you did not just try to sign in, somebody has your password: change it.</p>
  </body>
</html>
"""


RESET_SUBJECT = "Your HR Mitra password reset code"

# No link, for the reason the other codes have none, and the same warning as
# the sign-in code: somebody who did not ask for this should know.
RESET_TEXT_BODY = """Your HR Mitra password reset code is {code}

Type it on the "Forgot password" page to choose a new password. It is good for
{minutes} minutes and can be used once. If you did not ask to reset your
password, ignore this email: your password has not changed.
"""

RESET_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Your HR Mitra password reset code is</p>
    <p style="margin: 0 0 16px; font-size: 28px; font-weight: 600; letter-spacing: 4px;">{code}</p>
    <p style="margin: 0; color: #52525b;">Type it on the "Forgot password" page to choose a new
      password. It is good for {minutes} minutes and can be used once. If you did not ask to
      reset your password, ignore this email: your password has not changed.</p>
  </body>
</html>
"""


EXISTS_SUBJECT = "You already have an HR Mitra account"

# Sent instead of a code when somebody signs up with an address that already
# has an account (D4). The signup page answers the same either way, so this is
# where the real owner finds out, and learns what to do if they have forgotten
# their password. No link, for the reason the codes have none.
EXISTS_TEXT_BODY = """Somebody, probably you, just tried to sign up for HR Mitra with this
address, but it already has an account.

Sign in with your password instead. If you have forgotten it, choose
"Forgot password?" on the sign-in page. If this was not you, you can ignore
this email: nothing about your account has changed.
"""

EXISTS_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Somebody, probably you, just tried to sign up for HR Mitra with
      this address, but it already has an account.</p>
    <p style="margin: 0; color: #52525b;">Sign in with your password instead. If you have
      forgotten it, choose "Forgot password?" on the sign-in page. If this was not you, you can
      ignore this email: nothing about your account has changed.</p>
  </body>
</html>
"""


WELCOME_SUBJECT = "Welcome to HR Mitra"

# Sent once, when an address is confirmed and the account is made. What the
# product does and the first three steps, because a new HR otherwise meets an
# empty overview and has to guess where to begin. **One link, to the app**:
# this is the email most likely to be read as marketing, and every extra link
# and image makes that likelier.
WELCOME_TEXT_BODY = """Hello {name},

Welcome to HR Mitra. Your account is ready.

HR Mitra screens CVs for you. You add an opening with its job description,
upload the CVs you have, and every CV is read against the role: how well it
matches, and the reasons why. Candidates who pass can take a short AI phone
screen in their browser, and you get the recording and the result.

To get started:
1. Create an opening and add its job description.
2. Upload the CVs you have for it.
3. Send the AI phone screen to the candidates who pass, then shortlist the best.

Your free plan includes {cvs} CVs, {openings} openings and {phone_screens} AI
phone screens.

Open HR Mitra: {link}

Something not working, or an idea for us? Choose "Report a problem" in the
menu under your name. Every report is read.
"""

WELCOME_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Hello {name},</p>
    <p style="margin: 0 0 16px;">Welcome to HR Mitra. Your account is ready.</p>
    <p style="margin: 0 0 16px;">HR Mitra screens CVs for you. You add an opening with its job
      description, upload the CVs you have, and every CV is read against the role: how well it
      matches, and the reasons why. Candidates who pass can take a short AI phone screen in
      their browser, and you get the recording and the result.</p>
    <p style="margin: 0 0 8px;">To get started:</p>
    <ol style="margin: 0 0 16px; padding-left: 20px;">
      <li>Create an opening and add its job description.</li>
      <li>Upload the CVs you have for it.</li>
      <li>Send the AI phone screen to the candidates who pass, then shortlist the best.</li>
    </ol>
    <p style="margin: 0 0 24px;">Your free plan includes {cvs} CVs, {openings} openings and
      {phone_screens} AI phone screens.</p>
    <p style="margin: 0 0 24px;"><a href="{link}" style="display: inline-block; padding: 10px
      18px; border-radius: 8px; background: #166534; color: #fff; text-decoration: none;">Open
      HR Mitra</a></p>
    <p style="margin: 0; color: #52525b;">Something not working, or an idea for us? Choose
      "Report a problem" in the menu under your name. Every report is read.</p>
  </body>
</html>
"""


INVITE_SUBJECT = "Your interview for {job_title} at {company}"
# A link this time, because the link is the whole point, and one only: the
# interview. Written as what it is (an AI, spoken, recorded, ten minutes) so
# nobody opens it expecting a person.
INVITE_TEXT_BODY = """Hello {candidate_name},

Thank you for applying for {job_title} at {company}. The next step is a short
spoken interview with an AI assistant, in your browser: about ten questions,
ten minutes at most. It is recorded so the hiring team can listen to it.

Start it here when you are ready, somewhere quiet, with a microphone:
{link}

The link works until you finish the interview, or until {expires_on}. If it is
not a good moment once you have started, you can stop and open it again later.
"""

INVITE_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;">Hello {candidate_name},</p>
    <p style="margin: 0 0 16px;">Thank you for applying for <strong>{job_title}</strong> at
      {company}. The next step is a short spoken interview with an AI assistant, in your
      browser: about ten questions, ten minutes at most. It is recorded so the hiring team
      can listen to it.</p>
    <p style="margin: 0 0 24px;"><a href="{link}" style="display: inline-block; padding: 10px
      18px; border-radius: 8px; background: #166534; color: #fff; text-decoration: none;">Start
      the interview</a></p>
    <p style="margin: 0; color: #52525b;">Start it somewhere quiet, with a microphone. The link
      works until you finish the interview, or until {expires_on}. If it is not a good moment
      once you have started, you can stop and open it again later.</p>
  </body>
</html>
"""

RESULT_SUBJECT = "Interview result: {candidate_name} for {job_title}"
RESULT_TEXT_BODY = """{candidate_name} has finished the AI interview for {job_title}.

Result: {result}

{summary}

The recording, every answer and the reasons are on the candidate's page:
{link}
"""

RESULT_HTML_BODY = """<!doctype html>
<html>
  <body style="margin: 0; padding: 24px; font-family: system-ui, sans-serif; color: #18181b;">
    <p style="margin: 0 0 16px;"><strong>{candidate_name}</strong> has finished the AI interview
      for {job_title}.</p>
    <p style="margin: 0 0 16px;">Result: <strong>{result}</strong></p>
    <p style="margin: 0 0 16px; color: #3f3f46;">{summary}</p>
    <p style="margin: 0;"><a href="{link}">The recording, every answer and the reasons</a></p>
  </body>
</html>
"""


# Somebody's own words, kept as they wrote them: line breaks and all.
FEEDBACK_HTML_BODY = (
    '<pre style="font-family: system-ui, sans-serif; white-space: pre-wrap;">{text}</pre>'
)


class MailerError(Exception):
    """An email that did not get sent.

    A plain exception rather than an `AppError`: what a failed send means
    depends on what was being done, and that decision belongs to the caller.
    The signup emails are sent after the response and only logged when they
    fail; an owner's sign-in code is a 503.
    """


class Mailer(Protocol):
    """What the rest of the feature is allowed to know about sending email."""

    async def send_verification_code(self, *, email: str, code: str, minutes: int) -> None: ...

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None: ...

    async def send_account_exists(self, *, email: str) -> None: ...

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None: ...

    async def send_welcome(
        self,
        *,
        email: str,
        name: str,
        link: str,
        cvs: int,
        openings: int,
        phone_screens: int,
    ) -> None: ...

    async def send_interview_invite(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        company: str,
        link: str,
        expires_on: str,
    ) -> None: ...

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        link: str,
    ) -> None: ...

    async def send_feedback(
        self, *, inbox: str, subject: str, text: str, reply_to: str | None
    ) -> None: ...


class LoggingMailer:
    """**Dev only.** Writes each code where a developer can read it (`make logs`).

    The address is not logged, even here: the rule against personal data in
    logs does not have a dev exemption, and a dev log is the one most likely to
    be pasted into a chat. On a laptop the newest code is the one just asked for.
    """

    async def send_verification_code(self, *, email: str, code: str, minutes: int) -> None:
        logger.info(
            "verification code not sent",
            extra={"event": "auth.verification_code", "code": code},
        )

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
        """**Dev only**, like the one above: never on a path that reaches prod,
        `prod_violations()` refuses this mailer there."""
        logger.info(
            "sign-in code not sent",
            extra={"event": "auth.sign_in_code", "code": code},
        )

    async def send_account_exists(self, *, email: str) -> None:
        logger.info("account-exists notice not sent", extra={"event": "auth.account_exists"})

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        logger.info(
            "password reset code not sent",
            extra={"event": "auth.password_reset_code", "code": code},
        )

    async def send_welcome(
        self,
        *,
        email: str,
        name: str,
        link: str,
        cvs: int,
        openings: int,
        phone_screens: int,
    ) -> None:
        logger.info("welcome email not sent", extra={"event": "auth.welcome"})

    async def send_interview_invite(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        company: str,
        link: str,
        expires_on: str,
    ) -> None:
        """**Dev only.** The link, where a developer can open it, it is the
        candidate's only credential, which is why this is never on a path that
        reaches prod."""
        logger.info("interview invite not sent", extra={"event": "interviews.invite", "link": link})

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        link: str,
    ) -> None:
        logger.info(
            "interview result not sent",
            extra={"event": "interviews.result", "result": result, "link": link},
        )

    async def send_feedback(
        self, *, inbox: str, subject: str, text: str, reply_to: str | None
    ) -> None:
        # The subject only: the body is somebody's own words, and may quote a CV.
        logger.info("feedback not sent", extra={"event": "feedback.email", "subject": subject})


class ResendMailer:
    """The real one (D15). Sends both emails through Resend's API.

    Takes its HTTP client rather than building one, the way `OpenAiLlmClient`
    takes the SDK: the credential and the timeout are decided once in
    `create_mailer()`, and a test hands in a transport that answers without a
    network.
    """

    def __init__(self, client: httpx2.AsyncClient, *, sender: str) -> None:
        self._client = client
        self._sender = sender

    async def send_verification_code(self, *, email: str, code: str, minutes: int) -> None:
        await self._send(
            "verification",
            email,
            SUBJECT,
            TEXT_BODY.format(code=code, minutes=minutes),
            HTML_BODY.format(code=code, minutes=minutes),
        )

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
        await self._send(
            "sign_in_code",
            email,
            CODE_SUBJECT,
            CODE_TEXT_BODY.format(code=code, minutes=minutes),
            CODE_HTML_BODY.format(code=code, minutes=minutes),
        )

    async def send_account_exists(self, *, email: str) -> None:
        await self._send(
            "account_exists", email, EXISTS_SUBJECT, EXISTS_TEXT_BODY, EXISTS_HTML_BODY
        )

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        await self._send(
            "password_reset",
            email,
            RESET_SUBJECT,
            RESET_TEXT_BODY.format(code=code, minutes=minutes),
            RESET_HTML_BODY.format(code=code, minutes=minutes),
        )

    async def send_welcome(
        self,
        *,
        email: str,
        name: str,
        link: str,
        cvs: int,
        openings: int,
        phone_screens: int,
    ) -> None:
        counts = {"cvs": cvs, "openings": openings, "phone_screens": phone_screens}
        await self._send(
            "welcome",
            email,
            WELCOME_SUBJECT,
            WELCOME_TEXT_BODY.format(name=name, link=link, **counts),
            # The name is whatever was typed on the signup form.
            WELCOME_HTML_BODY.format(name=escape(name), link=escape(link), **counts),
        )

    async def send_interview_invite(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        company: str,
        link: str,
        expires_on: str,
    ) -> None:
        # Escaped for the HTML body: a name or a title is whatever a CV or an
        # HR typed, and markup in it must reach the reader as text.
        plain = {
            "candidate_name": candidate_name,
            "job_title": job_title,
            "company": company,
            "link": link,
            "expires_on": expires_on,
        }
        await self._send(
            "interview_invite",
            email,
            INVITE_SUBJECT.format(job_title=job_title, company=company),
            INVITE_TEXT_BODY.format(**plain),
            INVITE_HTML_BODY.format(**{key: escape(value) for key, value in plain.items()}),
        )

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        link: str,
    ) -> None:
        plain = {
            "candidate_name": candidate_name,
            "job_title": job_title,
            "result": result,
            "summary": summary,
            "link": link,
        }
        await self._send(
            "interview_result",
            email,
            RESULT_SUBJECT.format(candidate_name=candidate_name, job_title=job_title),
            RESULT_TEXT_BODY.format(**plain),
            RESULT_HTML_BODY.format(**{key: escape(value) for key, value in plain.items()}),
        )

    async def send_feedback(
        self, *, inbox: str, subject: str, text: str, reply_to: str | None
    ) -> None:
        """To the owner's inbox, replying to whoever wrote it when they gave an
        address, so answering a complaint is pressing Reply."""
        html = FEEDBACK_HTML_BODY.format(text=escape(text))
        await self._send("feedback", inbox, subject, text, html, reply_to=reply_to)

    async def _send(
        self,
        kind: str,
        email: str,
        subject: str,
        text: str,
        html: str,
        *,
        reply_to: str | None = None,
    ) -> None:
        """Send it, or raise `MailerError` saying why not.

        **The address never reaches a log or a metric**, on either path, nor
        the body, which holds the code. It is in the request
        because that is what a send is; it is not in what we keep afterwards,
        and a failed send is worth exactly one line saying the provider would
        not take it.
        """
        body: dict[str, object] = {
            "from": self._sender,
            "to": [email],
            "subject": subject,
            "text": text,
            "html": html,
        }
        if reply_to:
            body["reply_to"] = reply_to
        # Under the feature that sent it, so a log search for either finds its own.
        if kind.startswith("interview"):
            event = f"interviews.{kind}_email_failed"
        elif kind == "feedback":
            event = "feedback.email_failed"
        else:
            event = f"auth.{kind}_email_failed"
        try:
            response = await self._client.post(RESEND_ENDPOINT, json=body)
            response.raise_for_status()
        except httpx2.HTTPStatusError as exc:
            # **Counted before it is raised**, like a refused model call: a
            # send that never happened is the one an alert is written about,
            # and a success-only counter shows an outage as silence.
            record_email(kind, "refused")
            # The status is the one thing that says what to do next, 401 is a
            # key to fix, 422 is a sender the domain does not own, 429 is the
            # daily cap. The body is not logged: it quotes the address back.
            logger.warning(
                f"the provider refused the {kind.replace('_', ' ')} email",
                extra={"event": event, "status": exc.response.status_code},
            )
            raise MailerError(
                f"the provider refused the send with HTTP {exc.response.status_code}"
            ) from exc
        except httpx2.HTTPError as exc:
            record_email(kind, "unreachable")
            logger.warning(
                f"the provider could not be reached to send the {kind.replace('_', ' ')} email",
                extra={"event": event, "err": type(exc).__name__},
            )
            raise MailerError(f"the provider could not be reached: {type(exc).__name__}") from exc

        record_email(kind, "sent")


def create_mailer(settings: Settings) -> Mailer:
    """The mailer this instance uses, chosen once from configuration.

    The shape is `create_llm_client(settings)`'s, so the two places this
    application picks a provider from configuration read alike.

    What keeps `log` out of prod is `prod_violations()`, not a second check
    here, a rule written twice is a rule that gets changed once.
    """
    if settings.email_provider == "log":
        return LoggingMailer()

    # Both are checked here rather than trusted, because the failure otherwise
    # arrives on the first stranger who tries to sign up, hours after the
    # deploy that caused it, and invisible until somebody says they never got
    # the email.
    #
    # **Empty counts as unset.** A variable that is declared and blank is the
    # ordinary way a value goes missing, `RESEND_API_KEY=` in a file, or a
    # compose default for a variable nobody set, and it arrives here as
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


async def mailer_of(request: Request) -> Mailer:
    """The instance's mailer, chosen at startup in `app/main.py`."""
    mailer: Mailer = request.app.state.mailer
    return mailer


MailerDep = Annotated[Mailer, Depends(mailer_of)]
