"""
Tareas Celery para Sincronización de Facebook — GAMEA Social Monitor
Principio XIV: Resiliencia del Sistema
Principio XXIII: Estados de Sincronización
REQ-MON-001, REQ-FBI-001 a REQ-FBI-004
"""

import asyncio
import contextlib
import os
from typing import Any

from config import settings
from core.cache import invalidate_all_caches
from core.logging_config import get_logger
from core.security.encryption import decrypt_field
from database import AsyncSessionLocal
from modules.iam.models import User
from modules.monitoring.models import SocialConnectorConfig
from modules.monitoring.schemas import RunSyncRequest
from modules.monitoring.service import MonitoringHubService
from sqlalchemy import select
from workers.celery_app import celery_app

logger = get_logger(__name__)


async def _run_facebook_sync_async(
    publication_ids: list[str] | None = None,
    fetch_new_posts: bool = True,
    max_posts: int = 15,
) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        fb_cfg = (
            await db.execute(select(SocialConnectorConfig).where(SocialConnectorConfig.platform_name == "FACEBOOK"))
        ).scalar_one_or_none()
        token = ""
        if fb_cfg and fb_cfg.access_token_encrypted:
            with contextlib.suppress(Exception):
                token = decrypt_field(fb_cfg.access_token_encrypted)
        if not token:
            token = (os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN") or settings.FACEBOOK_PAGE_ACCESS_TOKEN or "").strip()

        if not token or len(token) < 20 or "mock" in token.lower():
            return {"status": "SKIPPED_NO_CREDENTIALS", "platform": "FACEBOOK"}

        system_user = (
            await db.execute(select(User).where(User.is_active.is_(True)).order_by(User.created_at.asc()).limit(1))
        ).scalar_one_or_none()
        if not system_user:
            return {"status": "SKIPPED_NO_SYSTEM_USER", "platform": "FACEBOOK"}

        req = RunSyncRequest(
            platform="FACEBOOK",
            publication_ids=publication_ids,
            fetch_new_posts=fetch_new_posts,
            max_posts=max_posts,
            max_comments_per_post=200,
        )
        res = await MonitoringHubService.run_social_sync(db, req, system_user)
        invalidate_all_caches()
        return {
            "status": res.status,
            "platform": "FACEBOOK",
            "posts_processed": res.posts_processed,
            "interactions_extracted": res.interactions_extracted,
            "matched_interactions": res.matched_interactions,
            "new_interactions_created": res.new_interactions_created,
        }


@celery_app.task(
    name="workers.sync_tasks.sync_facebook_posts",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def sync_facebook_posts_task(self, institutional_account_id: str | None = None) -> dict[str, Any]:
    """
    Sincroniza periódicamente publicaciones, comentarios y conteos de Facebook.
    """
    logger.info("sync_facebook_posts_started", account_id=institutional_account_id or "default")
    try:
        result = asyncio.run(_run_facebook_sync_async(fetch_new_posts=True, max_posts=15))
        result["task_id"] = self.request.id
        return result
    except Exception as exc:
        logger.warning("sync_facebook_posts_failed", error=str(exc))
        return {
            "status": "FAILED_RETRYABLE",
            "account_id": institutional_account_id,
            "error": str(exc),
            "task_id": self.request.id,
        }


@celery_app.task(
    name="workers.sync_tasks.sync_facebook_comments",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def sync_facebook_comments_task(self, publication_id: str) -> dict[str, Any]:
    """
    Sincroniza comentarios y métricas de una publicación institucional específica.
    """
    logger.info("sync_facebook_comments_started", publication_id=publication_id)
    try:
        result = asyncio.run(
            _run_facebook_sync_async(
                publication_ids=[publication_id],
                fetch_new_posts=False,
                max_posts=1,
            )
        )
        result["publication_id"] = publication_id
        result["task_id"] = self.request.id
        return result
    except Exception as exc:
        logger.warning("sync_facebook_comments_failed", publication_id=publication_id, error=str(exc))
        return {
            "status": "FAILED_RETRYABLE",
            "publication_id": publication_id,
            "error": str(exc),
            "task_id": self.request.id,
        }
