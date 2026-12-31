from typing import Any

from apps.core.storage import StorageError
from apps.exports import export
from apps.jobs.models import Job
from apps.jobs.registry import job


@job(export.KIND, retry_on=(StorageError,), max_attempts=3)
def run_export(job: Job) -> dict[str, Any]:
    return export.run(job)
