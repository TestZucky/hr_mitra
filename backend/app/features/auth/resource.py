"""The HTTP contract for signing in: what a request may contain, and the cookie."""

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from starlette.responses import Response

from app.features.hr_users.service import Profile
from app.features.sessions.service import SESSION_LIFETIME

# The browser's copy of the session token.
SESSION_COOKIE = "session"

# The whole address space of the API. Narrowing it would only mean the cookie
# is missing from some request that turns out to need it.
COOKIE_PATH = "/"

# 320 is the longest address RFC 5321 allows. A cap rather than a format check:
# whether it looks like an email is not this endpoint's business — it either
# matches an account or it does not — but an unbounded string is a free way to
# make the server do work.
MAX_EMAIL_LENGTH = 320

# Long enough for any passphrase a person types, short enough that nobody can
# hand Argon2 a megabyte to chew on. Argon2 itself has no length limit, so this
# is the only thing standing between a login form and a CPU bill.
MAX_PASSWORD_LENGTH = 1024


# Long enough for any real name, short enough not to be a place to store
# something else.
MAX_NAME_LENGTH = 200

# Short passwords are the ones that get guessed. Eight is the floor every
# guideline agrees on; the cap above is what stops the other extreme.
MIN_PASSWORD_LENGTH = 8


class RegisterRequest(BaseModel):
    """`extra="forbid"`: a field nobody reads is a field somebody thinks works.

    No company name — that is typed in at onboarding, after the account exists.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


class VerifyRequest(BaseModel):
    """The token out of the link, posted back by the frontend."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=512)


class LoginRequest(BaseModel):
    """`extra="forbid"`: a field nobody reads is a field somebody thinks works."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


def set_session_cookie(response: Response, token: str) -> None:
    """Put the session token where the browser will send it back, and where
    script cannot read it.

    - `httponly` — the token is invisible to JavaScript, so a cross-site
      scripting bug cannot walk off with it. This is the reason a cookie beats
      `localStorage` for anything that authenticates.
    - `secure` — never sent over plain HTTP. Browsers treat `localhost` as a
      secure context, so this is on everywhere rather than configurable: a flag
      that can be turned off is a flag that gets turned off in production.
    - `samesite="lax"` — not attached to cross-site POSTs, which is what stops
      another site from spending the session on the user's behalf. `lax` rather
      than `strict` so that following a link into the app does not land the HR
      on a login screen they do not need.
    - `max_age` matches the row's own lifetime, so the browser stops sending a
      token the server would refuse anyway.
    """
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="lax",
    )


class CurrentUser(BaseModel):
    """Who the caller is, as the client sees it.

    Built from `Profile`, never from the model: a DTO assembled from the row
    publishes whatever column gets added to it next. camelCase because that is
    what the rest of the API already emits — `traceId`, `durationMs`.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    name: str
    email: str
    company_name: str | None

    @classmethod
    def of(cls, profile: Profile) -> "CurrentUser":
        return cls(name=profile.name, email=profile.email, company_name=profile.company_name)


def clear_session_cookie(response: Response) -> None:
    """Take the cookie back.

    Every attribute has to match the one that was set, or the browser treats it
    as a different cookie, deletes nothing, and keeps sending the old one. The
    server-side revocation is what actually ends the session; this only stops
    the browser from presenting a token it will be refused for.
    """
    response.delete_cookie(
        SESSION_COOKIE, path=COOKIE_PATH, httponly=True, secure=True, samesite="lax"
    )


def session_token(request: Request) -> str | None:
    """The token the browser presented, if it presented one."""
    return request.cookies.get(SESSION_COOKIE)


def client_ip(request: Request) -> str:
    """The address a request came from, for the rate limiter to count against.

    The peer address, **not** `X-Forwarded-For`: that header is whatever the
    client typed, and a rate-limit key the caller chooses is no limit at all.

    Nothing runs behind a proxy yet. When something does (T27.3), this is the
    one place to revisit — every request would otherwise arrive from the same
    front end and share one bucket — and it needs that proxy's own header
    rules, not a guess made here in advance.
    """
    return request.client.host if request.client else "unknown"
