import os
from typing import Any

from celery import Celery, Task
from celery.signals import task_prerun
from django.db import close_old_connections

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("fingo")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@task_prerun.connect
def drop_dead_database_connections(task: Task, **kwargs: Any) -> None:
    """Do for each task what Django does for each request.

    Celery's own version is registered only in the parent process, so workers that
    are spawned instead of forked (macOS) would keep using a lost connection.
    """
    if not task.request.is_eager:
        close_old_connections()
