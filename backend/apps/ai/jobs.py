from typing import Any

from apps.ai import generate
from apps.ai.providers.base import AIUnavailable
from apps.jobs.models import Job
from apps.jobs.registry import job


# Three attempts take a few minutes, as long as someone may still be waiting.
@job(generate.BUILD, retry_on=(AIUnavailable,), max_attempts=3)
@job(generate.CHANGE, retry_on=(AIUnavailable,), max_attempts=3)
def run_task(job: Job) -> dict[str, Any]:
    return generate.run(job)
