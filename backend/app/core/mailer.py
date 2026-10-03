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
from pathlib import Path
from typing import Annotated, Protocol

import httpx2
from fastapi import Depends, Request
from jinja2 import Environment, FileSystemLoader, StrictUndefined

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

# The HTML bodies. **Autoescaped**: a name, a job title or a summary is
# whatever a CV, an HR or a model wrote, and markup in it must reach the reader
# as text. Strict, so a variable a template expects and a send forgot is an
# error in a test rather than a blank in somebody's inbox.
_TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "email_templates"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


# What an HR email's "Report a problem" adds to the page it links to: the app
# opens its report form there (`TopBar.tsx`), and the report is stored like one
# sent from the menu. Never in a code email, which carries no link at all.
REPORT_QUERY = "?report=problem"


def render_email(template: str, **values: object) -> str:
    """The HTML body of one email, on the shared layout."""
    return _TEMPLATES.get_template(f"{template}.html").render(**values)


SUBJECT = "Your HR Mitra confirmation code"

# Both bodies, because a mail client shows whichever it can and some people
# read plain text by choice. The HTML one is a template in `email_templates/`,
# on the layout every email shares. **No images, no tracking pixel and no link**: the
# more a verification email looks like marketing, the more often it is filtered
# as marketing, and this is the one email that must arrive (D4, revised).
TEXT_BODY = """Your HR Mitra confirmation code is {code}

Type it on the page you signed up on to finish setting up your account. It is
good for {minutes} minutes. If you did not sign up, ignore this email: nobody
can confirm this address without the code.
"""


CODE_SUBJECT = "Your HR Mitra sign-in code"

# No link at all: a code is typed, and an email that asks for one while
# offering a button is what a phishing email looks like.
CODE_TEXT_BODY = """Your HR Mitra sign-in code is {code}

It is good for {minutes} minutes and can be used once. If you did not just try
to sign in, somebody has your password: change it.
"""


RESET_SUBJECT = "Your HR Mitra password reset code"

# No link, for the reason the other codes have none, and the same warning as
# the sign-in code: somebody who did not ask for this should know.
RESET_TEXT_BODY = """Your HR Mitra password reset code is {code}

Type it on the "Forgot password" page to choose a new password. It is good for
{minutes} minutes and can be used once. If you did not ask to reset your
password, ignore this email: your password has not changed.
"""


CHANGED_SUBJECT = "Your HR Mitra password was changed"

# After a change or a reset (2026-10-03): the HR is told, so a password changed
# by somebody else on an open session does not go unnoticed. The link is the
# "Forgot password" page, which is how they take the account back.
CHANGED_TEXT_BODY = """Hi {name},

The password for your HR Mitra account was just changed{how}. Every other
device was signed out.

If this was you, there is nothing to do.

If it was not you, reset your password now, which signs out everyone using
your account: {link}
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
3. Candidates who pass get the AI phone screen. You shortlist the best.

Your free plan includes {cvs} CVs, {openings} openings and {phone_screens} AI
phone screens.

Open HR Mitra: {link}

Something not working, or an idea for us? Report a problem: {report_link}
Every report is read.
"""


INVITE_SUBJECT = "Your pre-screening interview for {job_title}{at_company}"
# A link this time, because the link is the whole point, and one only: the
# interview. Written as what it is (an AI, remote, on video, how long, recorded)
# so nobody opens it expecting a person or an office.
INVITE_TEXT_BODY = """Hello {candidate_name},

Thank you for applying for {job_title}{at_company}. The next step is a short
pre-screening interview with an AI interviewer.

- Remote: a video call in your browser, from wherever you are.
- Time: {minutes} minutes at most.
- What you need: somewhere quiet, with your camera and microphone on.

It is recorded so the hiring team can watch it. Start it here when you are ready:
{link}

The link works until you finish the interview, or until {expires_on}. If it is
not a good moment once you have started, you can stop and open it again later.

Trouble with the call? Press "Having trouble? Tell us" on the interview page
and we will look into it.
"""


RESULT_SUBJECT = "Interview result: {candidate_name} for {job_title}"

# The result's body (2026-10-03): the plain facts, the model's two sentences,
# then two lists, good signs and what to check before the next round, so the
# HR sees the next step before opening the page. A list with nothing in it is
# left out.
GOOD_SIGNS = "Good signs"
TO_CHECK = "Check before the next round"
RESULT_TEXT_BODY = """{candidate_name} has finished the AI interview for {job_title}.

Result: {result}
{details}
The recording, every answer and the reasons are on the candidate's page:
{link}

Something not working, or an idea for us? Report a problem: {report_link}
"""


def _result_details(
    facts: list[str], summary: str, lists: list[tuple[str, list[str], bool]]
) -> str:
    """The plain-text middle of the result email: each part after a blank line."""
    parts = ["\n".join(facts), summary]
    parts += [
        f"{heading}:\n" + "\n".join(f"- {item}" for item in items)
        for heading, items, _ in lists
        if items
    ]
    return "".join(f"\n{part}\n" for part in parts if part)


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

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None: ...

    async def send_password_changed(
        self, *, email: str, name: str, link: str, reset: bool
    ) -> None: ...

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
        company: str | None,
        link: str,
        expires_on: str,
        minutes: int,
    ) -> None: ...

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        facts: list[str],
        good_signs: list[str],
        to_check: list[str],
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

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        logger.info(
            "password reset code not sent",
            extra={"event": "auth.password_reset_code", "code": code},
        )

    async def send_password_changed(self, *, email: str, name: str, link: str, reset: bool) -> None:
        logger.info("password changed email not sent", extra={"event": "auth.password_changed"})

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
        company: str | None,
        link: str,
        expires_on: str,
        minutes: int,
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
        facts: list[str],
        good_signs: list[str],
        to_check: list[str],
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
            render_email("verification", code=code, minutes=minutes),
        )

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
        await self._send(
            "sign_in_code",
            email,
            CODE_SUBJECT,
            CODE_TEXT_BODY.format(code=code, minutes=minutes),
            render_email("sign_in_code", code=code, minutes=minutes),
        )

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        await self._send(
            "password_reset",
            email,
            RESET_SUBJECT,
            RESET_TEXT_BODY.format(code=code, minutes=minutes),
            render_email("password_reset", code=code, minutes=minutes),
        )

    async def send_password_changed(self, *, email: str, name: str, link: str, reset: bool) -> None:
        await self._send(
            "password_changed",
            email,
            CHANGED_SUBJECT,
            CHANGED_TEXT_BODY.format(
                name=name, link=link, how=" with a reset code" if reset else ""
            ),
            render_email("password_changed", name=name, link=link, reset=reset),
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
        values = {
            "name": name,
            "link": link,
            "report_link": link + REPORT_QUERY,
            "cvs": cvs,
            "openings": openings,
            "phone_screens": phone_screens,
        }
        await self._send(
            "welcome",
            email,
            WELCOME_SUBJECT,
            WELCOME_TEXT_BODY.format(**values),
            render_email("welcome", **values),
        )

    async def send_interview_invite(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        company: str | None,
        link: str,
        expires_on: str,
        minutes: int,
    ) -> None:
        # Without a company the email says nothing about one, rather than
        # naming a placeholder in the subject and the header.
        at_company = f" at {company}" if company else ""
        await self._send(
            "interview_invite",
            email,
            INVITE_SUBJECT.format(job_title=job_title, at_company=at_company),
            INVITE_TEXT_BODY.format(
                candidate_name=candidate_name,
                job_title=job_title,
                at_company=at_company,
                link=link,
                expires_on=expires_on,
                minutes=minutes,
            ),
            render_email(
                "interview_invite",
                candidate_name=candidate_name,
                job_title=job_title,
                company=company,
                link=link,
                expires_on=expires_on,
                minutes=minutes,
            ),
        )

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        facts: list[str],
        good_signs: list[str],
        to_check: list[str],
        link: str,
    ) -> None:
        values = {
            "candidate_name": candidate_name,
            "job_title": job_title,
            "result": result,
            "link": link,
            "report_link": link + REPORT_QUERY,
        }
        lists = [(GOOD_SIGNS, good_signs, False), (TO_CHECK, to_check, True)]
        await self._send(
            "interview_result",
            email,
            RESULT_SUBJECT.format(candidate_name=candidate_name, job_title=job_title),
            RESULT_TEXT_BODY.format(**values, details=_result_details(facts, summary, lists)),
            render_email(
                "interview_result",
                **values,
                facts=facts,
                summary=summary,
                lists=[item for item in lists if item[1]],
            ),
        )

    async def send_feedback(
        self, *, inbox: str, subject: str, text: str, reply_to: str | None
    ) -> None:
        """To the owner's inbox, replying to whoever wrote it when they gave an
        address, so answering a complaint is pressing Reply."""
        html = render_email("feedback", subject=subject, text=text)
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
