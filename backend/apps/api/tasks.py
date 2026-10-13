from celery import shared_task


@shared_task
def ping() -> str:
    """Round-trip check that a worker is consuming from the broker — used by
    `make worker-check`, and the one task that exists before any real
    background work (crawling, embedding) has been moved onto the queue."""
    return 'pong'
