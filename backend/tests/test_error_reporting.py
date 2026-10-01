"""What leaves this product when it crashes (T28.2).

The interesting tests here are all about **subtraction**. An error tracker's
defaults exist to capture the context that solves a bug, request bodies, stack
frame locals, who was signed in, and for this product those are a candidate's
CV, a password and somebody's identity leaving for a third party's servers.

So: nothing is sent without a DSN, and what is sent has been through `scrub`.
"""

import pytest
from pydantic import SecretStr

from app.core.config import AppEnv, Settings, prod_violations
from app.core.error_reporting import REDACTED, init_error_reporting, scrub
from app.core.queue import TryLater


def _settings(**overrides: object) -> Settings:
    overrides.setdefault("app_env", AppEnv.DEV)
    return Settings(
        database_url="postgresql+asyncpg://unused:unused@127.0.0.1:1/unused",
        redis_url="redis://127.0.0.1:1/0",
        secret_key="error-reporting-tests-sign-nothing-here",  # noqa: S106
        public_base_url="http://unused.invalid",
        storage_bucket="unused",
        **overrides,
    )


def test_nothing_is_reported_anywhere_without_a_dsn() -> None:
    """A tracker that reports a developer's own crashes buries the ones that
    happened to a real person, and the suite must never send anything."""
    assert init_error_reporting(_settings()) is False


def test_a_blank_dsn_is_no_dsn_rather_than_a_claim_that_reporting_is_on() -> None:
    """A variable declared and blank is how a value actually goes missing, a
    compose default nobody set, or `SENTRY_DSN=` in a file. The SDK treats it as
    disabled and says nothing, so a check for `None` alone leaves the process
    logging "error tracking on" while nothing is reported anywhere.

    Found by reading the dev stack's own startup line, not by a test.
    """
    assert init_error_reporting(_settings(sentry_dsn=SecretStr(""))) is False
    assert any(
        "SENTRY_DSN" in problem
        for problem in prod_violations(
            _settings(app_env=AppEnv.PROD, sentry_dsn=SecretStr(""), git_sha="abc123")
        )
    )


def test_a_request_body_never_leaves_this_product() -> None:
    """For this API a body is a CV, a password or a candidate's details."""
    event = {
        "request": {
            "url": "https://api.test/applications",
            "data": {"password": "correct horse battery staple"},
            "cookies": {"session": "a-live-session-token"},
            "query_string": "email=asha@northwind.test",
            "env": {"REMOTE_ADDR": "203.0.113.7"},
        }
    }

    scrubbed = scrub(event, {})  # type: ignore[arg-type]

    assert scrubbed["request"] == {"url": "https://api.test/applications"}


def test_a_candidates_interview_token_never_leaves_in_a_report() -> None:
    """The token in the link is all a candidate has to get into their
    interview, so an error on that page must not hand a working link to the
    error tracker."""
    event = {
        "request": {"url": "https://hrmitra.test/api/interviews/Abc_123-xyz/recording"},
        "breadcrumbs": {
            "values": [{"category": "httplib", "data": {"url": "/interview/Abc_123-xyz"}}]
        },
    }

    scrubbed = scrub(event, {})  # type: ignore[arg-type]

    assert scrubbed["request"]["url"] == "https://hrmitra.test/api/interviews/***/recording"
    assert scrubbed["breadcrumbs"]["values"][0]["data"]["url"] == "/interview/***"


def test_a_header_that_carries_a_credential_is_redacted_not_sent() -> None:
    event = {
        "request": {
            "headers": {
                "Authorization": "Bearer a-real-token",
                "Cookie": "session=a-live-session-token",
                "User-Agent": "Mozilla/5.0",
            }
        }
    }

    headers = scrub(event, {})["request"]["headers"]  # type: ignore[arg-type,index]

    assert headers["Authorization"] == REDACTED
    assert headers["Cookie"] == REDACTED
    # And what is not a credential survives, because a report with nothing in
    # it is a report nobody can act on.
    assert headers["User-Agent"] == "Mozilla/5.0"


def test_a_report_says_a_crash_happened_not_who_it_happened_to() -> None:
    """The trace id already ties a session's requests together in the logs, and
    it names nobody."""
    event = {"user": {"id": "01a0c906-…", "email": "asha@northwind.test"}, "message": "boom"}

    scrubbed = scrub(event, {})  # type: ignore[arg-type]

    assert "user" not in scrubbed
    assert scrubbed["message"] == "boom"


def test_extra_context_goes_through_the_same_list_the_logs_use() -> None:
    """A field name cannot be sensitive in a log line and fine in a crash
    report, the list is imported, not repeated."""
    event = {
        "extra": {"api_key": "sk-live-1234", "applicationId": "01a0c906-…"},
        "tags": {"secret_name": "signing", "route": "/jobs/{job_id}"},
    }

    scrubbed = scrub(event, {})  # type: ignore[arg-type]

    assert scrubbed["extra"]["api_key"] == REDACTED
    assert scrubbed["tags"]["secret_name"] == REDACTED
    # Ids and route templates are the whole point of a report.
    assert scrubbed["extra"]["applicationId"] == "01a0c906-…"
    assert scrubbed["tags"]["route"] == "/jobs/{job_id}"


def test_an_event_with_nothing_to_scrub_survives_unchanged() -> None:
    """The scrubber must not be the reason a report is useless."""
    event = {"message": "boom", "exception": {"values": [{"type": "ValueError"}]}}

    assert scrub(event, {}) == event  # type: ignore[arg-type]


def test_a_task_that_will_try_later_is_not_reported_but_a_real_failure_is() -> None:
    """taskiq logs every failed attempt at ERROR, including a task saying it is
    not ready yet (an interview whose call the server is still hearing). That
    is the retry working, and reporting it buries the crashes."""
    event = {"message": "Exception found while executing function."}

    try_later = TryLater("01a0f5ee-…")
    assert scrub(dict(event), {"exc_info": (TryLater, try_later, None)}) is None  # type: ignore[arg-type]

    boom = ValueError("boom")
    assert scrub(dict(event), {"exc_info": (ValueError, boom, None)}) == event  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("missing", "expected"),
    [("SENTRY_DSN", {"sentry_dsn": None}), ("GIT_SHA", {"git_sha": "unknown"})],
)
def test_prod_refuses_to_boot_without_somewhere_to_report_and_something_to_blame(
    missing: str, expected: dict[str, object]
) -> None:
    """An unhandled error in prod with no tracker is a log line nobody is
    watching; one with no release cannot be tied to the deploy that caused it."""
    # Everything else configured, so the only thing missing is the one under
    # test, otherwise the assertion passes on somebody else's violation.
    configured: dict[str, object] = {
        "sentry_dsn": SecretStr("https://public@sentry.invalid/1"),
        "git_sha": "abc123",
    }
    settings = _settings(app_env=AppEnv.PROD, **(configured | expected))

    assert any(missing in problem for problem in prod_violations(settings))
