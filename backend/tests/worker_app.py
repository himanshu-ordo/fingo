"""The normal worker plus the job in worker_jobs.py."""

from config.celery import app

# An include, because on macOS worker children start fresh and load only what the app names.
app.conf.include = ["tests.worker_jobs"]
