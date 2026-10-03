from enum import StrEnum
from ipaddress import ip_network
from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ASYNC_POSTGRES_SCHEME = "postgresql+asyncpg"

# Above this, a signup allowance stops being one. Dev sets a number in the
# hundreds so a form can be tested; prod reaching that number means dev's
# configuration has been deployed.
MAX_PROD_SIGNUP_ATTEMPTS = 20

# The secret every example file and compose ships. Long enough to pass the
# length check, and printed in the repository, so prod must never run on it.
DEV_SECRET_KEY = "local-dev-only-not-a-real-secret-key"  # noqa: S105 - the published dev value

# Below this a metrics token is a password somebody picked, not a random one.
# `openssl rand -hex 32` gives sixty-four characters.
MIN_PROD_METRICS_TOKEN_LENGTH = 32


class AppEnv(StrEnum):
    """Which deployment this process is.

    The only thing that selects configuration. Business code never branches on
    it: environments differ by the values they are given and by which provider
    implementation is wired in at startup, so `if env == "dev"` in a service is
    always the wrong answer.
    """

    DEV = "dev"
    PROD = "prod"
    TEST = "test"


class ConfigurationError(Exception):
    """The environment does not hold a valid configuration."""


class Settings(BaseSettings):
    """Application configuration, read from the environment (and `.env` locally).

    Defaults must be the production-safe ones. A setting without a safe default
    has no default at all, so a missing value stops the app at startup.

    Build it with `load_settings()` rather than calling this directly: that is
    where the prod guards run, so a new entrypoint that skips it is a prod
    deploy with nothing checking it.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Prod is the default because it is the strict one. An environment that
    # forgets to say what it is then gets the guards below rather than escaping
    # them, and the startup log line makes the mistake visible immediately.
    app_env: AppEnv = AppEnv.PROD

    # Used by `python -m app`. Loopback unless told otherwise; a container sets HOST=0.0.0.0.
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    docs_enabled: bool = False

    # Whether responses carry `Strict-Transport-Security` (T29.1a). On by
    # default, like every other setting here whose safe answer is the strict
    # one, and turned off in dev.
    #
    # **Not because dev would break.** A browser must ignore an HSTS header
    # that arrived over plain HTTP, so `http://localhost` is unaffected by it
    # either way. It is a setting so that prod cannot quietly ship without the
    # header, `prod_violations()` refuses that below, and so that a dev stack
    # somebody puts behind TLS does not start pinning a hostname it shares with
    # other work.
    hsts_enabled: bool = True

    # Who may scrape `/metrics` (T28.1). Unset leaves the endpoint open, which
    # is right for a stack on a laptop and wrong for anything reachable from
    # the internet: the numbers are not personal data, but request rates, error
    # counts and model spend are nobody else's business. `prod_violations()`
    # below refuses to boot prod without one.
    #
    # `SecretStr` for the reason the API key is: it is compared against a header
    # and must not reach a traceback.
    metrics_token: SecretStr | None = None

    # Where the *worker* serves its own metrics (T28.1). It has no HTTP server
    # otherwise, and it is where the screening happens, so without this every
    # task and most model calls are counted into a void. Unpublished in compose
    # and unexposed in the deploy, which is why it carries no token.
    worker_metrics_port: int = Field(default=9100, ge=1, le=65535)

    # Where unhandled errors are reported (T28.2). **Unset means nothing is
    # sent anywhere**, which is right for a laptop and for the test suite: an
    # error tracker that reports a developer's own crashes buries the ones that
    # happened to a real person. Prod is refused without one below.
    sentry_dsn: SecretStr | None = None

    # What version is running, so errors group by the deploy that caused them.
    # The container is built with `--build-arg GIT_SHA`, which becomes this.
    # `unknown` outside a built image, which is honest: a working tree is not a
    # release.
    git_sha: str = "unknown"

    # What share of errors to report. **One**, until a volume exists that makes
    # turning it down worth the cost, sampling errors is how the rare one goes
    # missing, and the rare one is usually the interesting one.
    sentry_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # No default: there is no database that is safe to connect to by accident.
    database_url: PostgresDsn

    # Same reasoning, and no default either: Redis holds the rate-limit
    # counters, and login refuses rather than skipping them.
    redis_url: RedisDsn

    # The application's signing secret. **Signs nothing today**: it signed the
    # verification links until D4 was revised to emailed codes (2026-09-25), and
    # is kept for the interview links T45 will sign rather than removed from
    # every environment and put back. No default: a known secret is a link
    # anybody can forge.
    secret_key: str = Field(min_length=32)

    # Where a link in an email points, the frontend, not the API. The codes
    # carry no link (D4 revised, D22); a candidate's interview link does, and
    # so does the HR's result email.
    public_base_url: str

    # Which origins the browser may call this API from, comma-separated. The
    # frontend is served from one and the API from another, so without at least
    # one entry here a browser refuses every request before it is sent.
    #
    # **Empty by default, and `*` is refused outright.** A wildcard cannot be
    # combined with credentials by the spec, and this API is nothing but
    # credentialed requests, so an allow-list is the only shape that works, and
    # an environment that forgets to set one gets a frontend that cannot reach it
    # rather than an API the whole web can call.
    cors_allowed_origins: Annotated[list[str], NoDecode] = []

    # Which hops in front of this service may be believed about who the caller
    # is, comma-separated CIDRs (D11). **Empty by default, which believes
    # nobody**, every environment until one puts a proxy in front, and the
    # behaviour this had before the frontend began serving the API under its
    # own origin.
    #
    # `X-Real-IP` from an untrusted peer is whatever the caller typed, and a
    # rate-limit key the caller chooses is no limit at all. Naming the proxy's
    # network is what makes the header worth reading: a caller cannot arrive
    # from an address they do not have.
    trusted_proxy_cidrs: Annotated[list[str], NoDecode] = []

    # Who may read `/admin` (D19), comma-separated. An allowlist rather than a
    # role: the owner signs in with an ordinary HR account, and nothing an HR
    # can do grants this. Changing it is a config change and a redeploy.
    #
    # **Empty by default, which is nobody**, never everybody. Blank is a value
    # here like everywhere else (T28.2, T34): `OWNER_EMAILS=` names no owner,
    # and `app/main.py` says so at startup. Kept lowercased, because the
    # address is compared with what an HR typed at signup.
    owner_emails: Annotated[frozenset[str], NoDecode] = frozenset()

    # The OpenAI key screening uses (D5). Optional, because dev runs against the
    # fake by default; a key is added here when prompt work needs a real one,
    # and `LLM_PROVIDER=openai` is what makes it required.
    #
    # `SecretStr` so it cannot be printed by accident: it is handed to a
    # third-party library, and a credential that reaches a traceback or a log
    # costs money as well as data. Read it with `.get_secret_value()`.
    openai_api_key: SecretStr | None = None

    # Which mailer is wired in at startup. `log` writes the link to the log and
    # delivers nothing, which is right for dev and refused in prod below.
    # `resend` is the real one (D15) and needs `RESEND_API_KEY` and
    # `EMAIL_FROM` below; `create_mailer()` refuses to build it without them
    # rather than failing on the first stranger who tries to sign up.
    email_provider: Literal["log", "resend"] = "log"

    # The Resend key (D15). Optional, because dev delivers nothing by default;
    # `EMAIL_PROVIDER=resend` is what makes it required.
    #
    # `SecretStr` for the reason `OPENAI_API_KEY` is one: it is handed to a
    # third party, and a credential in a traceback is a credential to rotate.
    resend_api_key: SecretStr | None = None

    # Who the verification email comes from, `HR Mitra <noreply@example.com>`,
    # or a bare address. **Not defaulted**: it has to be an address on the
    # domain whose DNS was set up for it (T34.3), and a default would be a
    # guess that every environment inherited and the provider then rejected.
    email_from: str | None = None

    # Cloudflare Turnstile's secret key: signup, "send a new code" and "forgot
    # password" each prove they came from a real browser before an email goes
    # (`app/core/turnstile.py`). Unset is no check, which is local and the
    # tests; prod refuses to boot without it. The site key is the web build's
    # `VITE_TURNSTILE_SITE_KEY`.
    turnstile_secret_key: SecretStr | None = None

    # Where a report, a rating or a message from the contact page is emailed,
    # as well as being kept in `feedback`. **Unset is nobody**, which is local:
    # a laptop keeps the row and sends nothing. Dev and prod name the product
    # owner's inbox.
    feedback_inbox: str | None = None

    # Which LLM client is wired in at startup. `fake` answers from a script and
    # calls nothing, which is right for dev and test and refused in prod below.
    # `openai` is the real one (D5) and needs `OPENAI_API_KEY` above and
    # `OPENAI_MODEL` below; `create_llm_client()` refuses to build it without
    # them rather than failing on the first CV somebody paid to have screened.
    llm_provider: Literal["fake", "openai"] = "fake"

    # Which model answers. **Deliberately not defaulted.** D5 leaves the choice
    # to a measurement against the T18 evaluation set rather than to reputation,
    # and a default here would be a guess that every environment inherited and
    # nobody revisited, with the failure being not an error but a cheaper model
    # quietly screening CVs. Unset is fine until `LLM_PROVIDER` is `openai`.
    openai_model: str | None = None

    # The candidate's interview (D6, D21): a speech-to-speech model the
    # candidate's browser talks to directly, with a key minted per attempt, and
    # the transcription of their side afterwards. Defaulted, unlike the model
    # above: nothing is screened with these, and the interview is the one place
    # a smaller model is the point, it only acknowledges, clarifies and asks
    # the next of our own questions.
    openai_realtime_model: str = "gpt-realtime-2.1-mini"
    openai_realtime_voice: str = "marin"
    # How eagerly a pause is taken as the end of the candidate's turn. "high"
    # since 2026-10-01 (on "medium" a short answer waited out ~4.7 s,
    # measured); a knob since 2026-10-03, so echoey rooms can be tried on a
    # calmer setting without a deploy.
    openai_realtime_vad_eagerness: Literal["low", "medium", "high", "auto"] = "high"
    openai_transcription_model: str = "whisper-1"
    # What the line into a live call transcribes the candidate with (D21), as
    # OpenAI hears them; the interview is scored from this. A realtime
    # transcription model, which `whisper-1` for recordings is not always.
    # `gpt-4o-transcribe` since 2026-10-03: the mini heard "It's 30 days. 30."
    # as "The study is 13", and the call is scored from this.
    openai_call_transcription_model: str = "gpt-4o-transcribe"
    # How the interviewer runs a call (2026-10-03). "simple": by herself, from
    # one prompt with the JD and the candidate's questions, replying in about
    # a second (`simple_call.py`). "guided": the server decides every turn and
    # gives her the words (`conductor.py`), two to five seconds a reply. Kept
    # for one release, so prod can go back without a deploy.
    interview_style: Literal["simple", "guided"] = "simple"

    # How long an interview link lasts if nobody completes it, and how long one
    # attempt may run (D21): the link is used up only by a completed interview.
    interview_link_days: int = Field(default=10, ge=1, le=60)
    interview_max_seconds: int = Field(default=600, ge=60, le=1800)

    # What that model charges, per million tokens, so a screening's cost can be
    # logged (T12.3). **Configuration rather than a table in the code**: a table
    # goes stale silently and keeps reporting a number, and the number is what a
    # per-resume price gets set from (D10), a wrong one is worse than none.
    # Unset means the cost field is logged as null; the tokens still are.
    openai_input_price_per_mtok: float | None = Field(default=None, ge=0)
    openai_output_price_per_mtok: float | None = Field(default=None, ge=0)

    # How many signup attempts one address may make an hour. **Five in prod**,
    # and deliberately generous in dev: inside compose every request from the
    # host arrives from the Docker bridge, so one developer testing a form
    # spends the whole allowance for the machine.
    #
    # The default is the strict one, so an environment that says nothing gets
    # prod's answer, and `prod_violations()` below refuses a value that is not
    # a limit, in case dev's reaches prod.
    signup_max_attempts: int = Field(default=5, ge=1)

    # How many signup codes, "you already have an account" notes and password
    # reset codes the **whole site** may send in a UTC day. A fuse for whatever
    # gets past Turnstile: below Resend's free 100 a day, so interview links,
    # welcomes and owners' sign-in codes, which are not counted, still go out
    # when it blows. Past it, those three forms say to come back later.
    auth_email_daily_cap: int = Field(default=50, ge=1)

    # How many CVs an HR may have screened before paying (D10), the number the
    # pricing page promises. Pricing is per resume and there is no payment
    # yet; the allowance is claimed against `free_plan_usage`, a counter per
    # person that erasing or deleting nothing gives back.
    #
    # Configuration rather than a constant because it is a commercial number,
    # not an engineering one: it is the thing that gets changed for a pilot
    # customer, and a change to it should not need a release.
    # Raised for the experimenting phase (2026-10-02): 500 CVs, 10 openings
    # and 50 AI phone screens, back to 50 / 5 / 5 once established. The same
    # numbers are the defaults in `compose.yaml` and are shown on the landing
    # page from `frontend/src/features/plan/payAsYouScan.ts`.
    free_cv_allowance: int = Field(default=500, ge=0)

    # How many openings an HR may create on the free plan, counted over every
    # opening they have ever made, so archiving one does not free a slot. A
    # commercial number, like the CV allowance, for the same reason.
    free_job_allowance: int = Field(default=10, ge=0)

    # How many candidates an HR may send the AI phone screen (D21) on the free
    # plan. A call costs about thirty CV screenings, so it has its own limit.
    # Past it the candidate still reaches the telephonic round, and the HR
    # calls them instead of the AI.
    free_interview_allowance: int = Field(default=50, ge=0)

    # How long a candidate's CV and parsed data are kept before the purge
    # forgets them (T30.1). **The row survives**, what goes is the file and
    # the fields that say who the person was, so the HR keeps the record that a
    # screening happened and what it decided.
    #
    # Configuration rather than a constant for the reason `FREE_CV_ALLOWANCE`
    # is: it is a commercial and legal number, not an engineering one, and it
    # is the kind of thing a pilot customer is given differently without a
    # release. Six months covers a hiring cycle and a re-open.
    retention_days: int = Field(default=180, ge=1)

    # The private bucket this environment's files live in. No default: dev and
    # prod share no file (D9), and a bucket name guessed wrong is either an
    # upload that fails or, worse, one that lands somewhere it should not.
    storage_bucket: str

    # Where the Cloud Storage API is. Unset is real GCS, which is what prod
    # wants; dev points it at the emulator on the compose network.
    storage_api_endpoint: str | None = None

    # Where a signed download link points. Unset is real GCS again. It is
    # separate from the endpoint above because locally they differ: the API
    # reaches the emulator by its service name, and the browser that follows the
    # link reaches it on a published port.
    storage_public_endpoint: str | None = None

    # What signs those links. `dev-key` mints a throwaway RSA key at first use,
    # which the emulator accepts and real GCS refuses, right for dev and
    # refused in prod below. `iam` is prod's: the IAM Credentials API signs as
    # `STORAGE_SIGNING_ACCOUNT`, the VM's own service account, so there is no
    # key file anywhere to leak or rotate. That account needs the Service
    # Account Token Creator role on itself.
    storage_signer: Literal["dev-key", "iam"] = "dev-key"
    storage_signing_account: str | None = None

    @field_validator("trusted_proxy_cidrs", mode="before")
    @classmethod
    def _split_cidrs(cls, value: object) -> object:
        """`TRUSTED_PROXY_CIDRS=172.20.0.0/16,10.0.0.0/8`, for the reason
        `cors_allowed_origins` below needs the same treatment."""
        if isinstance(value, str):
            return [cidr.strip() for cidr in value.split(",") if cidr.strip()]
        return value

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def _must_be_networks(cls, cidrs: list[str]) -> list[str]:
        """Checked at startup, not at the first request. A typo here does not
        fail loudly later, it silently trusts nothing, and every rate limit
        quietly goes back to counting the proxy."""
        for cidr in cidrs:
            try:
                ip_network(cidr)
            except ValueError as exc:
                raise ValueError(f"{cidr!r} is not a network: {exc}") from None
        return cidrs

    @field_validator("openai_input_price_per_mtok", "openai_output_price_per_mtok", mode="before")
    @classmethod
    def _blank_price_is_unset(cls, value: object) -> object:
        """Blank is unset, as it is for every other optional setting here: compose
        forwards these as `${…:-}`, so an `.env` without a price hands over an
        empty string, which would otherwise stop the service from starting."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("owner_emails", mode="before")
    @classmethod
    def _split_owners(cls, value: object) -> object:
        """`OWNER_EMAILS=a@example.com, B@Example.com`, lowercased the way
        `citext` compares addresses, blanks dropped, so a trailing comma is not
        an owner called nothing."""
        if isinstance(value, str):
            return frozenset(email.strip().lower() for email in value.split(",") if email.strip())
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """`CORS_ALLOWED_ORIGINS=http://localhost:13000,https://app.example`.

        `NoDecode` on the field is what makes this reachable: without it,
        pydantic-settings tries to JSON-decode a list-typed setting before any
        validator runs, and a plain comma-separated value fails there, which is
        the form a `.env` file and a compose environment both actually use.
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def _no_wildcard(cls, origins: list[str]) -> list[str]:
        """A wildcard is not a thing this API can honour: `Access-Control-Allow-Origin: *`
        is invalid alongside credentials, and every request here carries a session
        cookie. Refused in every environment, not only prod, a laptop that
        accepts any origin is a laptop whose bugs nobody else can reproduce."""
        if "*" in origins:
            raise ValueError("cannot be *; list the origins explicitly")
        return origins

    @field_validator("database_url")
    @classmethod
    def _must_be_async(cls, url: PostgresDsn) -> PostgresDsn:
        """`postgresql://` would work until the first query, then block the event loop."""
        if url.scheme != ASYNC_POSTGRES_SCHEME:
            raise ValueError(f"must use the {ASYNC_POSTGRES_SCHEME} driver")
        return url


def prod_violations(settings: Settings) -> list[str]:
    """Everything that must never be true in prod, in one list.

    Checked at startup rather than trusted to a deployment checklist: a
    convenience left switched on by accident is exactly the kind of thing that
    survives a rushed release. Refusing to boot is safe, the previous revision
    keeps serving, while booting with debug logging on is not.

    **A story that adds an external provider adds its line here**, so that its
    fake or sandbox client cannot reach real users. Each entry names the
    variable and says what the risk is, because whoever reads it is mid-deploy.
    """
    if settings.app_env is not AppEnv.PROD:
        return []

    problems = []
    if settings.docs_enabled:
        problems.append("DOCS_ENABLED is on, which publishes the API schema")
    # Blank counts as missing, for the reason `init_error_reporting` spells
    # out, otherwise prod boots believing it reports errors when it does not,
    # which is worse than knowing it does not.
    if settings.sentry_dsn is None or not settings.sentry_dsn.get_secret_value():
        problems.append(
            "SENTRY_DSN is not set, so an unhandled error is a log line nobody is watching"
        )
    if settings.git_sha == "unknown":
        problems.append(
            "GIT_SHA is unknown, so errors cannot be grouped by the deploy that caused them"
        )
    if (
        settings.turnstile_secret_key is None
        or not settings.turnstile_secret_key.get_secret_value()
    ):
        problems.append(
            "TURNSTILE_SECRET_KEY is not set, so a script can sign up in bulk and spend the "
            "day's email allowance"
        )
    # Blank counts as missing here too: a blank token is one anybody can send.
    metrics_token = (
        settings.metrics_token.get_secret_value().strip() if settings.metrics_token else ""
    )
    if not metrics_token:
        problems.append(
            "METRICS_TOKEN is not set, which leaves /metrics open to anyone who can reach the "
            "service"
        )
    elif len(metrics_token) < MIN_PROD_METRICS_TOKEN_LENGTH:
        problems.append(
            f"METRICS_TOKEN is shorter than {MIN_PROD_METRICS_TOKEN_LENGTH} characters, which "
            "is a password somebody could guess rather than a random token"
        )
    if settings.secret_key == DEV_SECRET_KEY:
        problems.append(
            "SECRET_KEY is the dev value printed in the repository, so anybody can sign with it"
        )
    if not settings.public_base_url.startswith("https://"):
        problems.append(
            "PUBLIC_BASE_URL is not https, so every emailed link would send a candidate over "
            "plain HTTP"
        )
    insecure_origins = [
        origin for origin in settings.cors_allowed_origins if not origin.startswith("https://")
    ]
    if insecure_origins:
        problems.append(
            f"CORS_ALLOWED_ORIGINS lists {', '.join(insecure_origins)}, which is not https, so a "
            "page anybody on the network can rewrite may call the API with a session"
        )
    if not settings.trusted_proxy_cidrs:
        problems.append(
            "TRUSTED_PROXY_CIDRS is empty, so every rate limit counts the proxy in front rather "
            "than the caller, and one busy user locks out everybody"
        )
    elif public := [
        cidr
        for cidr in settings.trusted_proxy_cidrs
        if not (ip_network(cidr).is_private or ip_network(cidr).is_loopback)
    ]:
        # The proxy in front is the web container, on the compose network: a
        # public range there is somebody on the internet being believed about
        # their own address, `0.0.0.0/0` or split into halves to get past a
        # check for it.
        problems.append(
            f"TRUSTED_PROXY_CIDRS trusts {', '.join(public)}, which is not a private network, "
            "so a caller there can choose the address its rate limits are counted against"
        )
    if settings.log_level == "DEBUG":
        problems.append("LOG_LEVEL is DEBUG, which puts detail meant for a developer in the logs")
    if not settings.hsts_enabled:
        problems.append(
            "HSTS_ENABLED is off, so a browser that has only ever been told about this service "
            "over HTTP will keep trying HTTP"
        )
    if settings.email_provider == "log":
        problems.append(
            "EMAIL_PROVIDER is log, which delivers nothing: nobody could verify an address"
        )
    if settings.signup_max_attempts > MAX_PROD_SIGNUP_ATTEMPTS:
        problems.append(
            f"SIGNUP_MAX_ATTEMPTS is {settings.signup_max_attempts}, which is not a limit: "
            "dev's value has reached prod"
        )
    if settings.llm_provider == "fake":
        problems.append(
            "LLM_PROVIDER is fake, which answers from a script: every CV would be "
            "screened by nothing"
        )
    if settings.storage_signer == "dev-key":
        problems.append(
            "STORAGE_SIGNER is dev-key, which signs with a throwaway key real GCS rejects: "
            "no download would work"
        )
    if settings.storage_signer == "iam" and not settings.storage_signing_account:
        problems.append(
            "STORAGE_SIGNING_ACCOUNT is unset, so STORAGE_SIGNER=iam has no account to sign "
            "as: no download would work"
        )
    if settings.storage_api_endpoint or settings.storage_public_endpoint:
        problems.append(
            "STORAGE_API_ENDPOINT or STORAGE_PUBLIC_ENDPOINT is set, which points prod's files "
            "at an emulator"
        )
    return problems


def require_dev(settings: Settings, command: str) -> None:
    """Refuse a command that only makes sense against throwaway data.

    Seeding and resetting both write or destroy wholesale, so they are gated on
    the environment rather than on a confirmation prompt, a prompt is answered
    by reflex, and by a CI runner not at all. Dev alone, never `test`: the suite
    must not be able to reach a real database either.
    """
    if settings.app_env is not AppEnv.DEV:
        raise ConfigurationError(
            f"Refusing to run {command}: it rebuilds data from nothing, "
            f"and APP_ENV is {settings.app_env}, not {AppEnv.DEV}"
        )


def load_settings() -> Settings:
    try:
        settings = Settings()
    except ValidationError as exc:
        # Name the variable and the problem, never the rejected value: it may be a secret.
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']).upper()}: {error['msg']}"
            for error in exc.errors()
        )
        raise ConfigurationError(f"Invalid configuration: {problems}") from None

    if violations := prod_violations(settings):
        raise ConfigurationError(f"Refusing to start in prod: {'; '.join(violations)}")
    return settings


async def app_settings(request: Request) -> Settings:
    """The configuration this instance was built with.

    For the few endpoints that need a value from it, the verification link
    needs the signing secret and the front door's address. Depend on it with
    `settings: Annotated[Settings, Depends(app_settings)]`.
    """
    settings: Settings = request.app.state.settings
    return settings
