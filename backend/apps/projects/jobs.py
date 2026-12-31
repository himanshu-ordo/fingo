"""Background work on projects."""

from typing import Any

from apps.core import execution_client, storage
from apps.jobs.models import Job
from apps.jobs.registry import JobFailed, job
from apps.projects.check import find_problems
from apps.projects.models import Project


# Eight attempts take about 18 hours, enough for a long outage.
@job("storage.delete", retry_on=(storage.StorageError,), max_attempts=8)
def delete_objects(job: Job) -> None:
    storage.delete(job.payload["keys"])


# If it never works, the preview still ends by itself.
@job("preview.close", retry_on=(execution_client.ExecutionServiceError,), max_attempts=3)
def close_preview(job: Job) -> None:
    execution_client.close_preview(job.payload["project_id"])


@job("project.check")
def check_project(job: Job) -> dict[str, Any]:
    project = Project.objects.filter(pk=job.payload["project_id"], owner=job.owner_id).first()
    if not project:
        raise JobFailed("project_deleted", "This project was deleted.")
    # Images are not needed, only their names, and their content is empty here anyway.
    files = dict(project.files.values_list("path", "content"))
    return {"files": len(files), "problems": find_problems(files)}
