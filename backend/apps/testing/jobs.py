from typing import Any

from apps.core.execution_client import ExecutionServiceError
from apps.jobs.models import Job
from apps.jobs.registry import job
from apps.testing import pipeline


@job(pipeline.KIND, retry_on=(ExecutionServiceError,), max_attempts=3)
def run_test(job: Job) -> dict[str, Any]:
    return pipeline.run(job)
