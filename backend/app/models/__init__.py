"""The database tables, one module per table, as drawn in `docs/database-schema.md`.

Importing this package is what puts every table on `Base.metadata`, which is
what Alembic's autogenerate diffs against — so a new model must be re-exported
here or its table will be quietly missing from the next migration.
"""

from app.models.audit_log import AuditLog
from app.models.hr_user import HrUser
from app.models.job import Job, JobStatus, RequirementsStatus

__all__ = ["AuditLog", "HrUser", "Job", "JobStatus", "RequirementsStatus"]
