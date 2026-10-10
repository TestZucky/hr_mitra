"""The HTTP contract for signing in: what a request may contain, and the cookie."""

from collections.abc import Iterable
from typing import Any

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel
from starlette.responses import Response

from app.core.countries import COUNTRIES
from app.core.turnstile import MAX_TOKEN_LENGTH
from app.core.world import WORLD
from app.features.auth.trusted_device import LIFETIME as DEVICE_LIFETIME
from app.features.hr_users.passwords import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    PASSWORD_RULES,
    unmet_rules,
)
from app.features.hr_users.service import Profile, can_use_app
from app.features.sessions.service import SESSION_LIFETIME

__all__ = [
    "MAX_EMAIL_LENGTH",
    "MAX_PASSWORD_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "SESSION_COOKIE",
    "Countries",
    "CurrentUser",
    "LoginRequest",
    "PasswordRules",
    "ProfileChanges",
    "RegisterRequest",
    "ResendVerificationRequest",
    "VerifyRequest",
    "clear_session_cookie",
    "session_token",
    "set_session_cookie",
]

# The browser's copy of the session token.
SESSION_COOKIE = "session"

# The browser's trusted-device token (`trusted_device`): which account it may
# sign in to with the password alone.
DEVICE_COOKIE = "trusted_device"

# The whole address space of the API. Narrowing it would only mean the cookie
# is missing from some request that turns out to need it.
COOKIE_PATH = "/"

# 320 is the longest address RFC 5321 allows. A cap rather than a format check:
# whether it looks like an email is not this endpoint's business, it either
# matches an account or it does not, but an unbounded string is a free way to
# make the server do work.
MAX_EMAIL_LENGTH = 320

# Long enough for any real name, short enough not to be a place to store
# something else.
MAX_NAME_LENGTH = 200

# Same bound as a name: it is one line on a screen either way.
MAX_COMPANY_NAME_LENGTH = MAX_NAME_LENGTH


def _listed(parts: Iterable[str]) -> str:
    """`a, b and c`, the way the sentence is read aloud."""
    items = list(parts)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


class PasswordRules(BaseModel):
    """What a new password must have, as the signup form lists it.

    Served so the form's checklist and the rule the server enforces cannot
    drift: there is one list, in `hr_users.passwords`, and this publishes it.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    rules: list[str]

    @classmethod
    def current(cls) -> "PasswordRules":
        return cls(rules=[rule.label for rule in PASSWORD_RULES])


def new_password(password: str) -> str:
    """A password a new one may be, or every rule it fails, in one message.

    A form told one requirement per attempt is a form somebody submits five
    times. The client shows the same list live as they type, from
    `GET /auth/password-rules`; this is what actually decides.
    """
    unmet = unmet_rules(password)
    if unmet:
        # Only the first letter: the labels carry the letter ranges verbatim,
        # and lowercasing the whole string would quietly turn the uppercase
        # one into the lowercase one, making two rules read identically.
        raise ValueError(
            "needs " + _listed(rule.label[0].lower() + rule.label[1:] for rule in unmet) + "."
        )
    return password


def a_country(country: str) -> str:
    """Any country in the world (`core.world`), as its upper-case code."""
    code = country.strip().upper()
    if code not in WORLD:
        raise ValueError("must be a country")
    return code


class CountryOption(BaseModel):
    """One country the signup form offers, and whether the app can be used
    from it yet."""

    code: str
    name: str
    offered: bool


class Countries(BaseModel):
    """Every country an HR can say they are in, by name, for the signup form.
    Served rather than written out in the client so the list the form shows
    and the one the server checks are the same."""

    countries: list[CountryOption]

    @classmethod
    def current(cls) -> "Countries":
        return cls(
            countries=[
                CountryOption(code=code, name=name, offered=code in COUNTRIES)
                for code, name in sorted(WORLD.items(), key=lambda item: item[1])
            ]
        )


def company_or_none(company_name: str | None) -> str | None:
    """A form posts what is in the box, and an empty box is somebody who did
    not answer, not a company called "". Nulled so the column holds one
    representation of "not said"."""
    if company_name is None:
        return None
    trimmed = company_name.strip()
    return trimmed or None


class RegisterRequest(BaseModel):
    """`extra="forbid"`: a field nobody reads is a field somebody thinks works."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    # The length bound only. What a password must *contain* is one list in
    # `hr_users.passwords`, checked below, spelling a subset of it into a
    # `Field` would be the same rule written twice.
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    # Cloudflare Turnstile's proof that a browser sent this (`core/turnstile.py`).
    # Optional here so a laptop without a site key still signs up; the check
    # itself decides whether it was needed.
    turnstile_token: str | None = Field(default=None, max_length=MAX_TOKEN_LENGTH)

    # **Optional, and asked for at signup rather than only afterwards.** Most
    # people will type it while they are already filling a form; the ones who
    # do not still get an account, because nothing about screening a CV needs
    # to know who they work for.
    company_name: str | None = Field(default=None, max_length=MAX_COMPANY_NAME_LENGTH)

    # Where the HR is (2026-10-11): any country, so we learn where interest
    # comes from; only one we offer can use the app (`can_use_app`).
    country: str = Field(min_length=2, max_length=2)

    @field_validator("password")
    @classmethod
    def _meets_the_rules(cls, password: str) -> str:
        return new_password(password)

    @field_validator("company_name")
    @classmethod
    def _blank_means_absent(cls, company_name: str | None) -> str | None:
        return company_or_none(company_name)

    @field_validator("country")
    @classmethod
    def _a_country(cls, country: str) -> str:
        return a_country(country)


class ResendVerificationRequest(BaseModel):
    """Who to send a new code to, for a caller with no session.

    **The whole body is optional.** A signed-in HR sends nothing and the
    address comes from their session, which is the case with nobody to
    enumerate. Somebody who was refused a sign-in for an unconfirmed address
    has no session yet and has to say which address, and gets the same 202
    whatever it turns out to be.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    email: str | None = Field(default=None, min_length=1, max_length=MAX_EMAIL_LENGTH)
    # Needed only without a session, the case with an address to type.
    turnstile_token: str | None = Field(default=None, max_length=MAX_TOKEN_LENGTH)


class VerifyRequest(BaseModel):
    """The address, the six digits emailed to it, and **the password the
    account is made with** (D4, revised 2026-09-27).

    The password comes here rather than at signup because this is the request
    that proves who reads the address, so only that person ever sets it. The
    name, company and country come too, for a new account; they are ignored when an
    address confirmed long ago already has them.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=MAX_NAME_LENGTH)
    company_name: str | None = Field(default=None, max_length=MAX_COMPANY_NAME_LENGTH)
    country: str | None = Field(default=None, min_length=2, max_length=2)

    @field_validator("password")
    @classmethod
    def _meets_the_rules(cls, password: str) -> str:
        return new_password(password)

    @field_validator("company_name")
    @classmethod
    def _blank_means_absent(cls, company_name: str | None) -> str | None:
        return company_or_none(company_name)

    @field_validator("country")
    @classmethod
    def _a_country(cls, country: str | None) -> str | None:
        return None if country is None else a_country(country)


class PasswordResetRequest(BaseModel):
    """The address to send a reset code to. Nothing else: the answer is 202
    whoever it belongs to."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    turnstile_token: str | None = Field(default=None, max_length=MAX_TOKEN_LENGTH)


class PasswordResetConfirmation(BaseModel):
    """The address, the reset code emailed to it, and the new password."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("password")
    @classmethod
    def _meets_the_rules(cls, password: str) -> str:
        return new_password(password)


class PasswordChange(BaseModel):
    """A signed-in HR's current password, and the one to replace it with."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("new_password")
    @classmethod
    def _meets_the_rules(cls, password: str) -> str:
        return new_password(password)


class LoginRequest(BaseModel):
    """`extra="forbid"`: a field nobody reads is a field somebody thinks works."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class LoginChallenge(BaseModel):
    """`202` from `POST /auth/login`: a code is on its way, for an owner (D22)
    or on a browser not yet remembered. Send it with this id to
    `POST /auth/login/code`. `canRemember` is false for an owner, who is asked
    every time, so the screen offers no "Remember this device"."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    challenge_id: str
    can_remember: bool


class SignInCodeRequest(BaseModel):
    """The id from the challenge, the six digits from the email, and whether
    to remember this browser so the next sign-in needs only the password."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    challenge_id: str = Field(min_length=1, max_length=64)
    code: str = Field(pattern=r"^\d{6}$")
    remember: bool = False


def set_session_cookie(response: Response, token: str) -> None:
    """Put the session token where the browser will send it back, and where
    script cannot read it.

    - `httponly`, the token is invisible to JavaScript, so a cross-site
      scripting bug cannot walk off with it. This is the reason a cookie beats
      `localStorage` for anything that authenticates.
    - `secure`, never sent over plain HTTP. Browsers treat `localhost` as a
      secure context, so this is on everywhere rather than configurable: a flag
      that can be turned off is a flag that gets turned off in production.
    - `samesite="lax"`, not attached to cross-site POSTs, which is what stops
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
    what the rest of the API already emits, `traceId`, `durationMs`.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    name: str
    email: str
    company_name: str | None
    # Whether, not when: the timestamp is ours, and a client only ever asks
    # whether the address is confirmed, which is what decides whether the app
    # can tell them what to do about it before they are refused something.
    email_verified: bool
    # Whether this HR may also read `/admin` (D19), so the app knows whether to
    # link to it. Only a hint: `/admin` checks for itself on every request.
    is_owner: bool
    # Where they are, and whether the app can be used from there yet
    # (2026-10-11): false shows the waiting screen. Only a hint too: making
    # an opening checks for itself.
    country: str
    can_use_app: bool

    @classmethod
    def of(cls, profile: Profile, *, is_owner: bool) -> "CurrentUser":
        return cls(
            name=profile.name,
            email=profile.email,
            company_name=profile.company_name,
            email_verified=profile.email_verified,
            is_owner=is_owner,
            country=profile.country,
            can_use_app=can_use_app(profile.country),
        )


class SessionState(BaseModel):
    """Whether anybody is signed in, and who.

    `GET /auth/me`'s answer wrapped so that "nobody" is a 200 with `user: null`
    rather than a 401: the app asks this on every page load, the public ones
    included, and a visitor who has never signed in is not an error.
    """

    user: CurrentUser | None


class ProfileChanges(BaseModel):
    """What an HR may change about themselves: their name, and their company.

    **Not their email.** It is the login, and moving it would have to prove the
    new address belongs to whoever typed it before anything changed, that is a
    verification flow, not a field on this form. **Not whether it is verified**
    either: that is evidence, and evidence a subject can edit is not evidence.

    Every field is optional, so `model_dump(exclude_unset=True)` separates
    "leave this alone" from "set this to null", the whole difference between
    PATCH and PUT, and the only way `companyName` can be cleared.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    company_name: str | None = Field(default=None, max_length=MAX_COMPANY_NAME_LENGTH)

    @field_validator("name")
    @classmethod
    def _a_name_cannot_be_taken_away(cls, name: str | None) -> str | None:
        """Runs only when `name` was actually sent, Pydantic does not validate
        a default, so this is where an explicit `null`, or a box holding
        nothing but spaces, is refused. An account with no name has nothing to
        put in the menu that opens this page.
        """
        if name is None or not name.strip():
            raise ValueError("must not be empty")
        return name.strip()

    @field_validator("company_name")
    @classmethod
    def _blank_means_absent(cls, company_name: str | None) -> str | None:
        """The same rule signup applies: a form posts what is in the box, and
        an empty box is somebody who does not have one, not a company called
        "". So the column holds one representation of "not said", and clearing
        the field is how an HR says they have left."""
        if company_name is None:
            return None
        trimmed = company_name.strip()
        return trimmed or None

    def changes(self) -> dict[str, Any]:
        """Only what was actually sent, `None` included, when it was meant."""
        return self.model_dump(exclude_unset=True)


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


def set_device_cookie(response: Response, token: str) -> None:
    """Remember this browser, with the session cookie's attributes and for
    `trusted_device.LIFETIME`. Kept across sign-out on purpose: signing out
    ends the session, not the HR's trust in their own laptop."""
    response.set_cookie(
        DEVICE_COOKIE,
        token,
        max_age=int(DEVICE_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="lax",
    )


def device_token(request: Request) -> str | None:
    """The trusted-device token the browser presented, if any."""
    return request.cookies.get(DEVICE_COOKIE)
