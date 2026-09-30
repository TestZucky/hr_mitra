"""Object storage: the private bucket, and the fake that stands in for it.

Files are the most sensitive thing this product holds, a CV is somebody's whole
employment history, so the bucket is private and nothing is ever served from it
directly. A download is a signed URL that stops working shortly afterwards,
minted only once the caller has been shown to own the row pointing at the
object. One bucket per environment (D9): dev and prod share no file.

Google Cloud Storage through the native SDK (D3). That SDK is synchronous, so
every call here goes through `asyncio.to_thread`, a blocking HTTP call on the
event loop would stall every other request this instance is serving, which is
the one mistake in this module that nothing would report.

Deliberately **not** a readiness dependency, unlike PostgreSQL and Redis. GCS is
a managed service reached over the internet; failing readiness on it would take
every instance out of rotation at once, and answer 503 to logins and job edits
that touch no file at all. An upload that cannot reach the bucket fails as that
one request instead.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated, Protocol
from urllib.parse import quote

from fastapi import Depends, Request
from google.api_core.exceptions import NotFound
from google.auth import default as default_credentials
from google.auth.credentials import AnonymousCredentials, Signing
from google.auth.iam import Signer
from google.auth.transport.requests import Request as AuthRequest
from google.cloud.storage import Bucket, Client
from google.oauth2.service_account import Credentials

from app.core.config import Settings
from app.core.db import uuid7

logger = logging.getLogger(__name__)

# Long enough for a phone on a slow connection to finish (T20), short enough
# that a link which leaks, into a chat, a browser history, a proxy log, is
# worth little by the time anyone finds it.
DOWNLOAD_URL_TTL = timedelta(minutes=15)

# V4 is the current signing scheme. V2 is deprecated and its URLs can be minted
# with no expiry at all.
SIGNING_VERSION = "v4"

# Set on the object, so it travels with every response GCS serves for it: a CV
# must not sit in a shared proxy or on disk after the browser is done with it.
PRIVATE_CACHE_CONTROL = "private, no-store"

# What the VM's own credentials ask for when they call the IAM Credentials API.
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"

# The emulator wants *a* project on the client and does nothing with it; real
# GCS takes the project from the credentials. Only reached when an emulator is
# configured, which prod refuses to be.
EMULATOR_PROJECT = "local-dev"


class ObjectNotFound(Exception):
    """No object of that name. The row pointing at it outlived the file, a
    lifecycle rule that swept too early (T30), or a bucket restored from a
    backup taken before the upload."""


class ObjectStore(Protocol):
    """What the rest of the application is allowed to know about stored files."""

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        """Store `data` and return the name it was given."""
        ...

    async def download_url(self, *, name: str, as_file_name: str | None = None) -> str:
        """A URL that serves the object, and stops working shortly after.

        `as_file_name` is what the browser should save it as. Without one it
        saves the generated object name, which is a uuid.
        """
        ...

    async def get(self, *, name: str) -> bytes:
        """The object's bytes, for this process rather than for a browser.

        The worker needs the CV itself to read the text out of it (T15), and a
        signed URL is the wrong shape for that: it is minted for somebody else
        to fetch over the internet, and a worker that followed one would be
        going out and back for a file it has credentials to read directly.

        Raises `ObjectNotFound` when there is no such object.
        """
        ...

    async def delete(self, *, name: str) -> None:
        """Remove the object. **Deleting one that is not there is a success.**

        Retention (T30.1) and erasure (T30.2) both remove a file and then the
        row that named it, and neither pair can be made atomic. So both are
        written to be safe to run again, and "run again" means the second
        attempt finds the file already gone. Treating that as an error would
        make the retry the thing that fails.
        """
        ...


def attachment(file_name: str) -> str:
    """A `Content-Disposition` that makes a browser save the file under a name
    the HR recognises, rather than render it or save a uuid.

    **`attachment`, not `inline`, whatever the type is.** These files come from
    outside; a PDF rendered in the tab would be running on Google's domain with
    a link anybody holding it can open.

    Both spellings of the name: `filename` is all a client understands if it
    predates RFC 5987, and it has to be ASCII, so anything else becomes `?`.
    `filename*` is the percent-encoded UTF-8 one that every current browser
    prefers, which is what keeps a Devanagari or accented name intact.

    A quote would end the quoted string early and a control character would split
    the header, so both are dropped here rather than assumed to have been dealt
    with. Callers do sanitise the names they store, `jobs` has its own rules
    about what a filename may be, but a function that builds a header is the
    wrong place to depend on that.
    """
    safe = "".join(char for char in file_name if char.isprintable() and char != '"')
    ascii_fallback = safe.encode("ascii", "replace").decode("ascii")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(safe)}"


def object_name(folder: str) -> str:
    """A name of our own making, under a prefix.

    Never the uploaded filename. A name is a path, so user input there is a
    directory to climb out of and a file of somebody else's to overwrite, and
    the filename is usually personal data in its own right
    ("priya-sharma-cv.pdf"), which would then be in every URL and every log line
    that mentions the object. What HR uploaded is a column on the row instead.

    The prefix is a literal from the calling code, and is what prod's lifecycle
    rules match on when they expire a class of file wholesale (T30).
    """
    return f"{folder}/{uuid7()}"


class GcsObjectStore:
    """Google Cloud Storage, or the emulator, the same code against both.

    Which one it talks to is the endpoint it was built with, never a branch in
    here: the emulator serves the JSON API faithfully enough that nothing below
    this line has to know.
    """

    def __init__(
        self,
        bucket: Bucket,
        *,
        signing_credentials: Signing,
        public_endpoint: str | None,
    ) -> None:
        self._bucket = bucket
        self._signing_credentials = signing_credentials
        # The host the *browser* fetches a signed URL from, which locally is not
        # the host the API uploads through, the emulator answers on the compose
        # network, the browser on a published port. `None` is real GCS, where
        # both are the same address and the SDK's default is right.
        self._public_endpoint = public_endpoint

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        name = object_name(folder)
        blob = self._bucket.blob(name)
        blob.cache_control = PRIVATE_CACHE_CONTROL
        await asyncio.to_thread(
            blob.upload_from_string,
            data,
            content_type=content_type,
            # Refuse rather than overwrite. A generated name should never
            # collide, and on the day one does, the second upload must not
            # quietly replace another HR's file with this one.
            if_generation_match=0,
        )
        logger.info(
            "object stored",
            extra={"event": "storage.object_stored", "object": name, "bytes": len(data)},
        )
        return name

    async def get(self, *, name: str) -> bytes:
        """Download the object into this process.

        `to_thread` like everything else here: the SDK is synchronous, and a
        multi-megabyte download on the event loop would stall every other task
        this worker is running.
        """
        blob = self._bucket.blob(name)
        try:
            data: bytes = await asyncio.to_thread(blob.download_as_bytes)
        except NotFound:
            raise ObjectNotFound(name) from None
        logger.info(
            "object read",
            extra={"event": "storage.object_read", "object": name, "bytes": len(data)},
        )
        return data

    async def delete(self, *, name: str) -> None:
        """Remove the object, or do nothing if it has already gone.

        `to_thread` for the reason `get` is: the SDK is synchronous, and the
        purge deletes in a loop.
        """
        blob = self._bucket.blob(name)
        try:
            await asyncio.to_thread(blob.delete)
        except NotFound:
            # Already gone, which is the state this was asked to reach.
            logger.info(
                "object already gone",
                extra={"event": "storage.object_absent", "object": name},
            )
            return
        logger.info("object deleted", extra={"event": "storage.object_deleted", "object": name})

    async def download_url(self, *, name: str, as_file_name: str | None = None) -> str:
        """Signing is local arithmetic, it neither reaches GCS nor checks that
        the object is there. A URL for a name that does not exist is a valid URL
        that 404s, so the caller's ownership check is what makes this safe.

        `as_file_name` goes into the URL as `response-content-disposition`, which
        GCS then sends as that header. It is **signed along with everything
        else**, so it is not something the holder of a link can change to make
        the file arrive as something it is not.
        """
        blob = self._bucket.blob(name)
        url: str = await asyncio.to_thread(
            blob.generate_signed_url,
            version=SIGNING_VERSION,
            expiration=DOWNLOAD_URL_TTL,
            method="GET",
            credentials=self._signing_credentials,
            api_access_endpoint=self._public_endpoint,
            response_disposition=attachment(as_file_name) if as_file_name else None,
        )
        return url


@dataclass(frozen=True)
class StoredObject:
    """One object the fake below is holding."""

    data: bytes
    content_type: str


class InMemoryObjectStore:
    """**Tests only.** The same contract, held in a dict.

    For the tests of everything else, which need a store that works and no
    network at all. The URL it hands back is not reachable by anything; what the
    real one does is proved against the emulator in `tests/test_storage.py`,
    because a fake agreeing with itself proves nothing.
    """

    def __init__(self) -> None:
        self.objects: dict[str, StoredObject] = {}

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        name = object_name(folder)
        self.objects[name] = StoredObject(data=data, content_type=content_type)
        return name

    async def get(self, *, name: str) -> bytes:
        stored = self.objects.get(name)
        if stored is None:
            raise ObjectNotFound(name)
        return stored.data

    async def delete(self, *, name: str) -> None:
        self.objects.pop(name, None)

    async def download_url(self, *, name: str, as_file_name: str | None = None) -> str:
        # Not a lookup, and no error for a name that is missing: the real thing
        # signs without asking GCS anything, and a fake that is stricter than
        # what it stands in for hides the failure until production.
        expires_at = datetime.now(UTC) + DOWNLOAD_URL_TTL
        disposition = f"&disposition={quote(attachment(as_file_name))}" if as_file_name else ""
        return f"memory://{name}?expires={int(expires_at.timestamp())}{disposition}"


@lru_cache(maxsize=1)
def development_signing_credentials() -> Credentials:
    """**Dev only.** A throwaway key, generated here and written down nowhere.

    Signing a URL needs a private key, and dev has no service account to take
    one from. Prod signs through IAM instead (`IamSigningCredentials`, against
    the VM's service account, which holds no key material to hand out, that
    being the point of it, D3). So: the emulator checks no signature and
    accepts anything this mints, real GCS rejects all of it, and
    `prod_violations()` refuses to boot prod with `STORAGE_SIGNER=dev-key` so
    the two can never meet.

    Cached for the life of the process: generating an RSA key takes long enough
    to notice, and `create_app()` runs once per test in the suite, which would
    otherwise be one key each.
    """
    # Imported here rather than at module scope: `cryptography` is only needed
    # by the environment that has no real signer, and a prod instance should not
    # pay to import it.
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        NoEncryption,
        PrivateFormat,
    )

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()
    logger.warning(
        "signing download links with a throwaway key (dev only)",
        extra={"event": "storage.development_signer"},
    )
    credentials: Credentials = Credentials.from_service_account_info(
        {
            "type": "service_account",
            "client_email": "local-dev@hr-mitra.invalid",
            "private_key_id": "local-dev",
            "private_key": pem,
            # Never dialled: this credential signs and is used for nothing else.
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )
    return credentials


class IamSigningCredentials(Signing):
    """**Prod.** Signs download links through the IAM Credentials API's
    `signBlob`, as `account`, the VM's own service account.

    Google holds that account's key and never hands it out, so there is no key
    file on the VM, in an env var or in a backup to leak or rotate (D3). The
    VM's credentials call the API; the account needs the Service Account Token
    Creator role on itself, and the IAM Credentials API enabled.

    Built lazily: finding the VM's credentials asks its metadata server, and
    `create_object_store` makes no call, so the first download link does. A
    race on that first link builds two signers, and either works.
    """

    def __init__(self, account: str) -> None:
        self._account = account
        self._signer: Signer | None = None

    @property
    def signer_email(self) -> str:
        return self._account

    @property
    def signer(self) -> Signer:
        if self._signer is None:
            source, _ = default_credentials(scopes=[CLOUD_PLATFORM_SCOPE])
            self._signer = Signer(AuthRequest(), source, self._account)
        return self._signer

    def sign_bytes(self, message: bytes) -> bytes:
        signature: bytes = self.signer.sign(message)
        return signature


def signing_credentials_for(settings: Settings) -> Signing:
    """What signs this instance's download links, from `STORAGE_SIGNER`."""
    if settings.storage_signer == "iam":
        if not settings.storage_signing_account:
            # `prod_violations` refuses this at boot; anywhere else it is a
            # configuration mistake worth stopping on rather than a first
            # download that fails.
            raise ValueError("STORAGE_SIGNER=iam needs STORAGE_SIGNING_ACCOUNT")
        return IamSigningCredentials(settings.storage_signing_account)
    return development_signing_credentials()


def create_object_store(settings: Settings) -> ObjectStore:
    """The store this instance uses, chosen once from configuration.

    Building the client opens no connection and makes no call, like the database
    engine and the Redis client, the first upload does.
    """
    endpoint = settings.storage_api_endpoint
    client = Client(
        # An emulator authenticates nobody. Real GCS gets the instance's own
        # credentials, which on the prod VM is its service account and on a laptop
        # is whatever `gcloud auth` left behind.
        project=EMULATOR_PROJECT if endpoint else None,
        credentials=AnonymousCredentials() if endpoint else None,
        client_options={"api_endpoint": endpoint} if endpoint else None,
    )
    return GcsObjectStore(
        client.bucket(settings.storage_bucket),
        signing_credentials=signing_credentials_for(settings),
        public_endpoint=settings.storage_public_endpoint,
    )


async def store_of(request: Request) -> ObjectStore:
    """The instance's object store, chosen at startup.

    Started in `features/jobs/routes.py`, which was the only place that took a
    file, and came down here when `applications` became the second (T14.1),
    the same move `documents.py` made, for the same reason.
    """
    store: ObjectStore = request.app.state.object_store
    return store


# What a route handler depends on: `store: Store`.
Store = Annotated[ObjectStore, Depends(store_of)]
