"""The HTTP contract for reports, ratings and contact messages."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.features.feedback.model import FeedbackTopic

MAX_MESSAGE_LENGTH = 2000
MAX_REASON_LENGTH = 120
MAX_NAME_LENGTH = 200
MAX_EMAIL_LENGTH = 320
MAX_PAGE_LENGTH = 300
# The link's token, generously: it is 43 characters of base64.
MAX_TOKEN_LENGTH = 128

# An address and nothing else. **No whitespace anywhere**, because this one is
# the email's `Reply-To`, and a line break in a header is a second header.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class _Body(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ReportRequest(_Body):
    """Something the product did that is wrong. A `reason` from the buttons, a
    `message`, or both; at least one."""

    topic: FeedbackTopic
    subject_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=MAX_REASON_LENGTH)
    message: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    page: str | None = Field(default=None, max_length=MAX_PAGE_LENGTH)


class RatingRequest(_Body):
    """The faces, 1 to 5, or `null` for "not now", which is not asked again."""

    milestone: int = Field(ge=1)
    rating: Literal[1, 2, 3, 4, 5] | None


class RatingPrompt(_Body):
    """The milestone to ask about now, or `null` when there is none."""

    milestone: int | None


class ContactRequest(_Body):
    """A message from the contact page, or a candidate's report from a call."""

    topic: FeedbackTopic
    name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    email: str | None = Field(default=None, max_length=MAX_EMAIL_LENGTH, pattern=EMAIL_PATTERN)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    interview_token: str | None = Field(default=None, max_length=MAX_TOKEN_LENGTH)
    page: str | None = Field(default=None, max_length=MAX_PAGE_LENGTH)
