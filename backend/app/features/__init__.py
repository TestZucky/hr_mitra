"""The features the API is made of, one folder each.

A feature owns its own routes, resource, service, repository and model, and is
reached from another feature only through that feature's service.

Importing this package imports every feature's model, which is what puts its
table on `Base.metadata`, what Alembic's autogenerate diffs against. A feature
missing from the list below gets no migration and no warning about it.
"""

from app.features.applications import model as applications_model  # noqa: F401
from app.features.audit_logs import model as audit_logs_model  # noqa: F401
from app.features.billing import model as billing_model  # noqa: F401
from app.features.cv_screenings import model as cv_screenings_model  # noqa: F401
from app.features.feedback import model as feedback_model  # noqa: F401
from app.features.hr_users import model as hr_users_model  # noqa: F401
from app.features.interviews import model as interviews_model  # noqa: F401
from app.features.jobs import model as jobs_model  # noqa: F401
from app.features.sessions import model as sessions_model  # noqa: F401
from app.features.task_runs import model as task_runs_model  # noqa: F401
