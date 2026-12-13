"""
Programación de Tareas Periódicas (Celery Beat) — GAMEA Social Monitor
"""

from celery.schedules import crontab

BEAT_SCHEDULE = {
    "heartbeat-ping-every-minute": {
        "task": "workers.celery_app.ping",
        "schedule": 60.0,
    },
    "sync-facebook-posts-every-15-min": {
        "task": "workers.sync_tasks.sync_facebook_posts",
        "schedule": 60.0 * 15.0,
    },
    "sync-tiktok-videos-every-30-min": {
        "task": "workers.sync_tasks.sync_tiktok_videos",
        "schedule": 60.0 * 30.0,
    },
    "purge-old-raw-evidences-weekly": {
        "task": "tasks.purge_expired_raw_evidences_task",
        "schedule": 60.0 * 60.0 * 24.0 * 7.0,
        "kwargs": {"retention_days": 180},
    },
    "database-daily-backup": {
        "task": "tasks.backup_database_task",
        "schedule": crontab(hour=2, minute=0),  # 02:00 AM UTC
    },
}
