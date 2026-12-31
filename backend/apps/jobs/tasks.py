from uuid import UUID

from celery import shared_task

from apps.jobs import housekeeping, service


@shared_task(name="jobs.run", ignore_result=True)
def run(job_id: str) -> None:
    service.run(UUID(job_id))


@shared_task(name="jobs.relay", ignore_result=True)
def relay() -> None:
    service.relay()
    housekeeping.sign_of_life()
