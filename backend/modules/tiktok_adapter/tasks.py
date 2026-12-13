"""
Tareas Celery para Sincronización de TikTok — GAMEA Social Monitor
Principio XIV: Resiliencia del Sistema
Principio XXIII: Estados de Sincronización
REQ-MON-001, REQ-TKI-001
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


async def _run_tiktok_sync_async(max_posts: int = 20) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        tt_cfg = (
            await db.execute(select(SocialConnectorConfig).where(SocialConnectorConfig.platform_name == "TIKTOK"))
        ).scalar_one_or_none()
        token = ""
        if tt_cfg and tt_cfg.access_token_encrypted:
            with contextlib.suppress(Exception):
                token = decrypt_field(tt_cfg.access_token_encrypted)
        if not token:
            token = (os.environ.get("TIKTOK_ACCESS_TOKEN") or settings.TIKTOK_ACCESS_TOKEN or "").strip()

        if not token or len(token) < 20 or "mock" in token.lower():
            return {"status": "SKIPPED_NO_CREDENTIALS", "platform": "TIKTOK"}

        system_user = (
            await db.execute(select(User).where(User.is_active.is_(True)).order_by(User.created_at.asc()).limit(1))
        ).scalar_one_or_none()
        if not system_user:
            return {"status": "SKIPPED_NO_SYSTEM_USER", "platform": "TIKTOK"}

        req = RunSyncRequest(
            platform="TIKTOK",
            fetch_new_posts=True,
            max_posts=max_posts,
        )
        res = await MonitoringHubService.run_social_sync(db, req, system_user)
        invalidate_all_caches()
        return {
            "status": res.status,
            "platform": "TIKTOK",
            "posts_processed": res.posts_processed,
            "interactions_extracted": res.interactions_extracted,
            "matched_interactions": res.matched_interactions,
        }


@celery_app.task(
    name="workers.sync_tasks.sync_tiktok_videos",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def sync_tiktok_videos_task(self, institutional_account_id: str | None = None) -> dict[str, Any]:
    """
    Sincroniza periódicamente videos y métricas agregadas de la cuenta de TikTok del GAMEA.
    """
    logger.info("sync_tiktok_videos_started", account_id=institutional_account_id or "default")
    try:
        result = asyncio.run(_run_tiktok_sync_async(max_posts=20))
        result["task_id"] = self.request.id
        return result
    except Exception as exc:
        logger.warning("sync_tiktok_videos_failed", error=str(exc))
        return {
            "status": "FAILED_RETRYABLE",
            "account_id": institutional_account_id,
            "error": str(exc),
            "task_id": self.request.id,
        }
