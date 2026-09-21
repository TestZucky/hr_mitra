"""The storage service, against the emulator the compose stack runs.

All of this could be written against `InMemoryObjectStore` and would prove
nothing: the fake is ours, and a fake agreeing with itself says nothing about
what Cloud Storage does. So the contract is tested against `fake-gcs-server` —
a real round trip through the real SDK — and the fake is tested only for the one
thing it is relied on for, which is behaving the same way.

Signed downloads, and the tests that fetch one, arrive with T09.1b.

**Skips** rather than fails when the emulator is not there, like the
database-backed tests: `make up` is not a prerequisite of `make test`. CI runs
with the stack up, so the skip is never how this suite passes (T27).

Nothing written here can be rolled back the way a transaction is, so the module
empties the bucket when it is done with it.
"""

import asyncio
from collections.abc import Iterator

import pytest
from google.api_core.exceptions import GoogleAPIError, PreconditionFailed
from google.auth.credentials import AnonymousCredentials
from google.cloud.storage import Bucket, Client

from app.core import storage
from app.core.config import AppEnv, Settings
from app.core.db import uuid7
from app.core.storage import (
    GcsObjectStore,
    InMemoryObjectStore,
    ObjectStore,
    create_object_store,
    object_name,
)

# The bucket `conftest.py` configured, in the emulator the compose stack
# publishes — never the dev bucket, which someone is uploading to by hand.
TEST_BUCKET = "hr-mitra-test"
EMULATOR_ENDPOINT = "http://127.0.0.1:14443"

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
        pytest.skip(f"no GCS emulator at {EMULATOR_ENDPOINT} — run `make up` first ({exc})")

    yield bucket

    for blob in bucket.list_blobs():
        blob.delete()


def stored_bytes(bucket: Bucket, name: str) -> bytes:
    """Read an object back through a fresh handle, never through `get_blob`.

    A blob whose metadata has been loaded downloads from the `mediaLink` in that
    metadata, and the emulator writes its own bind address (`0.0.0.0:4443`) into
    it — unreachable from here, and google-api-core spends two minutes retrying
    before saying so. A handle that has loaded nothing uses the endpoint the
    client was configured with.
    """
    data: bytes = bucket.blob(name).download_as_bytes()
    return data


@pytest.fixture
def store(bucket: Bucket) -> GcsObjectStore:
    return GcsObjectStore(bucket)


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


def test_an_upload_never_overwrites_an_object_that_is_already_there(
    store: GcsObjectStore, bucket: Bucket, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Generated names do not collide, so this cannot be provoked through the
    seam — and the day one does collide is exactly the day it matters that the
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
    generated name back, and the bytes and type held under it."""
    store = InMemoryObjectStore()
    seam: ObjectStore = store

    async def check() -> None:
        name = await seam.put(folder=FOLDER, data=b"held", content_type="text/plain")

        assert name.startswith(f"{FOLDER}/")
        assert store.objects[name].data == b"held"
        assert store.objects[name].content_type == "text/plain"

    asyncio.run(check())
