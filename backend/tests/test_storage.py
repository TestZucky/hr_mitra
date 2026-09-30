"""The storage service, against the emulator the compose stack runs.

All of this could be written against `InMemoryObjectStore` and would prove
nothing: the fake is ours, and a fake agreeing with itself says nothing about
what Cloud Storage does. So the contract is tested against `fake-gcs-server`,
a real round trip through the real SDK, and the fake is tested only for the one
thing it is relied on for, which is behaving the same way.

**Skips** rather than fails when the emulator is not there, like the
database-backed tests: `make up` is not a prerequisite of `make test`. CI runs
with the stack up, so the skip is never how this suite passes (T27).

Nothing written here can be rolled back the way a transaction is, so the module
empties the bucket when it is done with it.
"""

import asyncio
from collections.abc import Iterator
from urllib.parse import parse_qs, unquote, urlparse

import httpx
import pytest
from google.api_core.exceptions import GoogleAPIError, PreconditionFailed
from google.auth.credentials import AnonymousCredentials
from google.cloud.storage import Bucket, Client

from app.core import storage
from app.core.config import AppEnv, Settings
from app.core.db import uuid7
from app.core.storage import (
    DOWNLOAD_URL_TTL,
    PRIVATE_CACHE_CONTROL,
    GcsObjectStore,
    InMemoryObjectStore,
    ObjectNotFound,
    ObjectStore,
    attachment,
    create_object_store,
    development_signing_credentials,
    object_name,
)

# The bucket `conftest.py` configured, in the emulator the compose stack
# publishes, never the dev bucket, which someone is uploading to by hand.
TEST_BUCKET = "hr-mitra-test"
EMULATOR_ENDPOINT = "http://127.0.0.1:14443"
PUBLIC_ENDPOINT = "http://localhost:14443"

FOLDER = "job-descriptions"


@pytest.fixture(scope="module")
def bucket() -> Iterator[Bucket]:
    """The test bucket, created if it is missing, and emptied afterwards."""
    client = Client(
        project="local-dev",
        credentials=AnonymousCredentials(),
        client_options={"api_endpoint": EMULATOR_ENDPOINT},
    )
    bucket = client.bucket(TEST_BUCKET)
    try:
        if not bucket.exists():
            client.create_bucket(bucket)
    except (OSError, GoogleAPIError) as exc:
        pytest.skip(f"no GCS emulator at {EMULATOR_ENDPOINT}, run `make up` first ({exc})")

    yield bucket

    for blob in bucket.list_blobs():
        blob.delete()


def stored_bytes(bucket: Bucket, name: str) -> bytes:
    """Read an object back through a fresh handle, never through `get_blob`.

    A blob whose metadata has been loaded downloads from the `mediaLink` in that
    metadata, and the emulator writes its own bind address (`0.0.0.0:4443`) into
    it, unreachable from here, and google-api-core spends two minutes retrying
    before saying so. A handle that has loaded nothing uses the endpoint the
    client was configured with.
    """
    data: bytes = bucket.blob(name).download_as_bytes()
    return data


@pytest.fixture
def store(bucket: Bucket) -> GcsObjectStore:
    return GcsObjectStore(
        bucket,
        signing_credentials=development_signing_credentials(),
        public_endpoint=PUBLIC_ENDPOINT,
    )


def test_a_generated_name_sits_under_the_prefix_and_is_never_reused() -> None:
    """The prefix is what prod's lifecycle rules expire a class of file by; the
    rest is ours, so that nothing a user typed can become a path."""
    names = {object_name(FOLDER) for _ in range(100)}

    assert len(names) == 100
    assert all(name.startswith(f"{FOLDER}/") for name in names)


def test_an_object_comes_back_with_the_bytes_and_the_type_it_went_in_with(
    store: GcsObjectStore, bucket: Bucket
) -> None:
    async def check() -> str:
        return await store.put(
            folder=FOLDER, data=b"%PDF-1.7 a job description", content_type="application/pdf"
        )

    name = asyncio.run(check())

    assert stored_bytes(bucket, name) == b"%PDF-1.7 a job description"
    stored = bucket.get_blob(name)
    assert stored is not None
    assert stored.content_type == "application/pdf"


def test_the_worker_reads_an_object_back_as_bytes(store: GcsObjectStore) -> None:
    """What the worker needs and a signed URL is the wrong shape for (T15.2):
    the CV itself, in this process, without a round trip over the internet for
    a file it has credentials to read directly."""

    async def check() -> bytes:
        name = await store.put(folder=FOLDER, data=b"%PDF-1.7 a CV", content_type="application/pdf")
        return await store.get(name=name)

    assert asyncio.run(check()) == b"%PDF-1.7 a CV"


def test_reading_an_object_that_is_not_there_says_so(store: GcsObjectStore) -> None:
    """A row can outlive its file, a lifecycle rule that swept too early
    (T30), or a bucket restored from before the upload. The worker turns this
    into something the HR can act on, which it cannot do with a raw SDK error
    it would have to know the shape of."""

    async def check() -> bytes:
        return await store.get(name=f"{FOLDER}/{uuid7()}")

    with pytest.raises(ObjectNotFound):
        asyncio.run(check())


def test_a_signed_url_downloads_the_object(store: GcsObjectStore) -> None:
    """The whole point of the module: a bucket nothing can read, that a browser
    can still be handed exactly one file out of."""

    async def check() -> None:
        name = await store.put(folder=FOLDER, data=b"signed bytes", content_type="text/plain")

        url = await store.download_url(name=name)

        async with httpx.AsyncClient() as client:
            response = await client.get(url)
        assert response.status_code == httpx.codes.OK
        assert response.content == b"signed bytes"
        # Asserted on the response rather than on the object's metadata: it is
        # what reaches the browser, and it is the emulator's answer to what the
        # upload set (`cacheControl` is one of the fields it does not echo back).
        assert response.headers["Cache-Control"] == PRIVATE_CACHE_CONTROL

    asyncio.run(check())


def test_a_signed_url_expires_and_is_addressed_to_the_host_the_browser_uses(
    store: GcsObjectStore,
) -> None:
    """A link that never expired would be a permanent, unauthenticated copy of
    somebody's CV. One on the address the API uploads through would not resolve
    from a browser at all, locally they are different hosts."""

    async def check() -> str:
        name = await store.put(folder=FOLDER, data=b"x", content_type="text/plain")
        return await store.download_url(name=name)

    url = asyncio.run(check())

    assert url.startswith(PUBLIC_ENDPOINT)
    query = parse_qs(urlparse(url).query)
    assert query["X-Goog-Expires"] == [str(int(DOWNLOAD_URL_TTL.total_seconds()))]
    # V4. V2 is deprecated, and its URLs can be minted with no expiry at all.
    assert query["X-Goog-Algorithm"] == ["GOOG4-RSA-SHA256"]


def test_a_signed_url_can_say_what_the_browser_should_save_the_file_as(
    store: GcsObjectStore,
) -> None:
    """Without this the browser saves the object's generated name, which is a
    uuid. It goes in as a signed query parameter, so it is not something the
    holder of a link can change to make the file arrive as something else.

    **The emulator ignores `response-content-disposition`**, it serves the bytes
    and sends no such header, so what can be proved here is that the URL carries
    it. Real GCS turns it into the response header, and there is no local way to
    show that.
    """

    async def check() -> tuple[str, str]:
        name = await store.put(folder=FOLDER, data=b"named", content_type="application/pdf")
        return (
            await store.download_url(name=name, as_file_name="अभियंता résumé.pdf"),
            await store.download_url(name=name),
        )

    named, unnamed = asyncio.run(check())

    disposition = parse_qs(urlparse(named).query)["response-content-disposition"][0]
    assert disposition.startswith("attachment;")
    # Both spellings: the ASCII one for any client that predates RFC 5987, and
    # the percent-encoded UTF-8 one that keeps the name intact.
    assert 'filename="' in disposition
    assert unquote(disposition.split("filename*=UTF-8''")[1]) == "अभियंता résumé.pdf"
    # Nothing added when no name was asked for.
    assert "response-content-disposition" not in parse_qs(urlparse(unnamed).query)


def test_a_name_that_would_break_the_header_is_made_safe_here_too() -> None:
    """`jobs` already cleans what it stores, but a function that builds a header
    does not get to assume that: a quote would end the filename early and a
    control character would split the header in two."""
    disposition = attachment('say "hello"\r\nX-Injected: 1.pdf')

    assert "\r" not in disposition and "\n" not in disposition
    assert disposition.count('"') == 2  # the pair around the ASCII fallback, no more


def test_an_upload_never_overwrites_an_object_that_is_already_there(
    store: GcsObjectStore, bucket: Bucket, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Generated names do not collide, so this cannot be provoked through the
    seam, and the day one does collide is exactly the day it matters that the
    second upload fails instead of replacing another HR's file with this one."""
    collision = f"{FOLDER}/{uuid7()}"
    monkeypatch.setattr(storage, "object_name", lambda folder: collision)

    async def check() -> None:
        await store.put(folder=FOLDER, data=b"first", content_type="text/plain")
        with pytest.raises(PreconditionFailed):
            await store.put(folder=FOLDER, data=b"second", content_type="text/plain")

    asyncio.run(check())

    assert stored_bytes(bucket, collision) == b"first"


def test_the_store_is_built_from_the_settings_it_is_given(bucket: Bucket) -> None:
    """Which Cloud Storage an instance talks to is configuration, so that
    nothing below the composition root has to know which environment it is in.
    Through `create_object_store`, because that wiring is the part that can be
    quietly missing."""
    settings = Settings(
        app_env=AppEnv.TEST,
        storage_bucket=TEST_BUCKET,
        storage_api_endpoint=EMULATOR_ENDPOINT,
        storage_public_endpoint=PUBLIC_ENDPOINT,
    )

    async def check() -> str:
        return await create_object_store(settings).put(
            folder=FOLDER, data=b"wired", content_type="text/plain"
        )

    name = asyncio.run(check())

    assert stored_bytes(bucket, name) == b"wired"


def test_the_in_memory_store_holds_the_same_contract() -> None:
    """Everything outside this file that needs a store gets the fake, so what is
    worth asserting is that it does not lie about the shape of the real one: a
    generated name back, the bytes held under it, and a URL even for a name that
    was never stored, signing asks GCS nothing, so a fake that raised there
    would hide a 404 until production."""
    store = InMemoryObjectStore()
    seam: ObjectStore = store

    async def check() -> None:
        name = await seam.put(folder=FOLDER, data=b"held", content_type="text/plain")

        assert name.startswith(f"{FOLDER}/")
        assert store.objects[name].data == b"held"
        assert store.objects[name].content_type == "text/plain"
        assert await seam.download_url(name=name)
        assert await seam.download_url(name=f"{FOLDER}/never-stored")
        # Reading back, which `get` does and `download_url` deliberately does
        # not: here the fake *is* stricter, because the real one really does go
        # and look.
        assert await seam.get(name=name) == b"held"
        with pytest.raises(ObjectNotFound):
            await seam.get(name=f"{FOLDER}/never-stored")

    asyncio.run(check())


SIGNING_ACCOUNT = "hr-mitra-vm@hr-mitra-prod.iam.gserviceaccount.com"


class RecordingSigner:
    """Stands in for IAM's `signBlob`: remembers what it was asked to sign and
    answers with a fixed signature, so the URL can be checked for it."""

    def __init__(self) -> None:
        self.messages: list[bytes] = []

    def sign(self, message: bytes) -> bytes:
        self.messages.append(message)
        return b"\x0b\xad\xc0\xde"


def iam_settings(account: str | None = SIGNING_ACCOUNT) -> Settings:
    return Settings(
        app_env=AppEnv.TEST,
        storage_bucket=TEST_BUCKET,
        storage_signer="iam",
        storage_signing_account=account,
    )


def test_prod_signs_links_as_the_vm_account_through_iam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The whole path but the network: the SDK builds a V4 URL, IAM's signature
    is what lands in it, and the account named is the VM's, which is what real
    GCS checks the signature against."""
    signer = RecordingSigner()
    monkeypatch.setattr(storage, "default_credentials", lambda scopes: (object(), None))
    monkeypatch.setattr(storage, "Signer", lambda request, source, account: signer)
    store = GcsObjectStore(
        Client(project="hr-mitra-prod", credentials=AnonymousCredentials()).bucket(TEST_BUCKET),
        signing_credentials=storage.signing_credentials_for(iam_settings()),
        public_endpoint=None,
    )

    url = asyncio.run(store.download_url(name="cvs/one"))

    query = parse_qs(urlparse(url).query)
    assert query["X-Goog-Credential"][0].startswith(f"{SIGNING_ACCOUNT}/")
    assert query["X-Goog-Signature"] == ["0badc0de"]
    assert len(signer.messages) == 1


def test_the_vm_credentials_are_found_at_the_first_link_not_at_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Finding them asks the VM's metadata server; building the store must not,
    as it asks nothing of the database or Redis either."""
    found: list[list[str]] = []
    made: list[str] = []

    def fake_default(scopes: list[str]) -> tuple[object, None]:
        found.append(scopes)
        return object(), None

    def fake_signer(request: object, source: object, account: str) -> RecordingSigner:
        made.append(account)
        return RecordingSigner()

    monkeypatch.setattr(storage, "default_credentials", fake_default)
    monkeypatch.setattr(storage, "Signer", fake_signer)

    credentials = storage.signing_credentials_for(iam_settings())
    assert found == []

    credentials.sign_bytes(b"one")
    credentials.sign_bytes(b"two")

    assert found == [[storage.CLOUD_PLATFORM_SCOPE]]
    assert made == [SIGNING_ACCOUNT]


def test_iam_signing_without_an_account_stops_at_startup() -> None:
    with pytest.raises(ValueError, match="STORAGE_SIGNING_ACCOUNT"):
        storage.signing_credentials_for(iam_settings(account=None))
