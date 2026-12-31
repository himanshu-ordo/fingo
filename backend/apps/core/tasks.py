from typing import Any

from celery import Task, shared_task
from django.utils import timezone

from apps.core.checks import check_database


@shared_task(bind=True, name="core.heartbeat")
def heartbeat(self: Task) -> dict[str, Any]:
    """Prove that a worker picks up jobs and can reach the database itself."""
    check_database()
    return {"worker": self.request.hostname, "completed_at": timezone.now().isoformat()}
