"""Object storage: the private bucket, and the fake that stands in for it.

Files are the most sensitive thing this product holds — a CV is somebody's whole
employment history — so the bucket is private and nothing is ever served from it
directly. A download will be a signed URL that expires, minted only once the
caller has been shown to own the row pointing at the object (T09.1b). One bucket
per environment (D9): dev and prod share no file.

Google Cloud Storage through the native SDK (D3). That SDK is synchronous, so
every call here goes through `asyncio.to_thread` — a blocking HTTP call on the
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
from typing import Protocol

from google.auth.credentials import AnonymousCredentials
from google.cloud.storage import Bucket, Client

from app.core.config import Settings
from app.core.db import uuid7

logger = logging.getLogger(__name__)

# Set on the object, so it travels with every response GCS serves for it: a CV
# must not sit in a shared proxy or on disk after the browser is done with it.
PRIVATE_CACHE_CONTROL = "private, no-store"

# The emulator wants *a* project on the client and does nothing with it; real
# GCS takes the project from the credentials. Only reached when an emulator is
# configured, which prod refuses to be.
EMULATOR_PROJECT = "local-dev"


class ObjectStore(Protocol):
    """What the rest of the application is allowed to know about stored files."""

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        """Store `data` and return the name it was given."""
        ...


def object_name(folder: str) -> str:
    """A name of our own making, under a prefix.

    Never the uploaded filename. A name is a path, so user input there is a
    directory to climb out of and a file of somebody else's to overwrite — and
    the filename is usually personal data in its own right
    ("priya-sharma-cv.pdf"), which would then be in every URL and every log line
    that mentions the object. What HR uploaded is a column on the row instead.

    The prefix is a literal from the calling code, and is what prod's lifecycle
    rules match on when they expire a class of file wholesale (T30).
    """
    return f"{folder}/{uuid7()}"


class GcsObjectStore:
    """Google Cloud Storage, or the emulator — the same code against both.

    Which one it talks to is the endpoint it was built with, never a branch in
    here: the emulator serves the JSON API faithfully enough that nothing below
    this line has to know.
    """

    def __init__(self, bucket: Bucket) -> None:
        self._bucket = bucket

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


@dataclass(frozen=True)
class StoredObject:
    """One object the fake below is holding."""

    data: bytes
    content_type: str


class InMemoryObjectStore:
    """**Tests only.** The same contract, held in a dict.

    For the tests of everything else, which need a store that works and no
    network at all. What the real one does is proved against the emulator in
    `tests/test_storage.py`, because a fake agreeing with itself proves nothing.
    """

    def __init__(self) -> None:
        self.objects: dict[str, StoredObject] = {}

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        name = object_name(folder)
        self.objects[name] = StoredObject(data=data, content_type=content_type)
        return name


def create_object_store(settings: Settings) -> ObjectStore:
    """The store this instance uses, chosen once from configuration.

    Building the client opens no connection and makes no call, like the database
    engine and the Redis client — the first upload does.
    """
    endpoint = settings.storage_api_endpoint
    client = Client(
        # An emulator authenticates nobody. Real GCS gets the instance's own
        # credentials, which on Cloud Run is Workload Identity and on a laptop
        # is whatever `gcloud auth` left behind.
        project=EMULATOR_PROJECT if endpoint else None,
        credentials=AnonymousCredentials() if endpoint else None,
        client_options={"api_endpoint": endpoint} if endpoint else None,
    )
    return GcsObjectStore(client.bucket(settings.storage_bucket))
