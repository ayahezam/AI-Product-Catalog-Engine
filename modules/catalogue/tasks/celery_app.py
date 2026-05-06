"""
ExportConnect — Celery application configuration.
Broker: Redis. Backend: Redis. Serializer: JSON.
"""

from celery import Celery

from config import get_settings

settings = get_settings()

celery_app = Celery(
    "exportconnect",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["tasks.generation_task"],
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Time limits
    task_time_limit=300,        # Hard limit: 5 minutes
    task_soft_time_limit=240,   # Soft limit: 4 minutes

    # Retry defaults
    task_default_retry_delay=10,
    task_max_retries=3,

    # Concurrency (from config)
    worker_concurrency=settings.CELERY_WORKER_CONCURRENCY,

    # Timezone
    timezone="UTC",
    enable_utc=True,

    # Task tracking
    task_track_started=True,
    result_expires=86400,  # 24 hours
)
