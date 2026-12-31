import time

from apps.jobs.registry import job


@job("test.slow_once")
def slow_once(job) -> dict:
    if job.attempts == 1:
        time.sleep(300)
    return {"attempt": job.attempts}
