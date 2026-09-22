"""The `/metrics` endpoint. Wiring only — the instruments live in `metrics.py`."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.config import Settings, app_settings
from app.core.metrics import exposition

METRICS_PATH = "/metrics"

router = APIRouter(tags=["health"], include_in_schema=False)

AppSettings = Annotated[Settings, Depends(app_settings)]


@router.get(METRICS_PATH)
async def metrics(request: Request, settings: AppSettings) -> Response:
    """Everything counted so far, in the text format every scraper reads.

    **Behind a token whenever one is configured**, and prod refuses to boot
    without one (`prod_violations`). None of this is personal data, but request
    rates, error counts and what the product spends on a model are nobody
    else's business — and an open `/metrics` is a free description of how a
    service is doing to whoever is deciding whether to attack it.

    Compared with `compare_digest`, because a plain `==` on a secret returns
    sooner for a wrong first character than a wrong last one, and that
    difference is enough to guess a token one byte at a time.

    Left off the schema: it is not part of the product's API, and it answers in
    a format nothing else here speaks.
    """
    expected = settings.metrics_token
    if expected is not None:
        offered = request.headers.get("authorization", "")
        wanted = f"Bearer {expected.get_secret_value()}"
        if not secrets.compare_digest(offered, wanted):
            # 404, not 401: an endpoint that answers "wrong token" has
            # confirmed it is there and worth attacking. To anybody without the
            # token this service simply does not serve metrics.
            return Response(status_code=404)

    body, content_type = exposition()
    return Response(content=body, media_type=content_type)
