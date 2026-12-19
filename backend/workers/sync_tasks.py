"""
Tareas de Sincronización Síncrona para Celery Beat — GAMEA Social Monitor
Wrappers que exponen las funciones async de los adapters como tareas Celery.
"""

from typing import Any

from celery import shared_task


@shared_task(name="workers.sync_tasks.sync_facebook_posts")
def sync_facebook_posts(institutional_account_id: str | None = None, max_posts: int = 15) -> dict[str, Any]:
    """
    Sincroniza periódicamente publicaciones, comentarios y métricas de Facebook.
    Wrapper que ejecuta la lógica async en un contexto síncrono.
    """
    import asyncio

    from backend.modules.facebook_adapter.tasks import _run_facebook_sync_async

    async def _runner():
        return await _run_facebook_sync_async(
            publication_ids=None,
            fetch_new_posts=True,
            max_posts=max_posts,
        )

    try:
        result = asyncio.run(_runner())
        result["institutional_account_id"] = institutional_account_id or "default"
        return result
    except Exception as e:
        return {
            "status": "FAILED",
            "error": str(e),
            "institutional_account_id": institutional_account_id or "default",
        }


@shared_task(name="workers.sync_tasks.sync_facebook_comments")
def sync_facebook_comments(publication_id: str) -> dict[str, Any]:
    """
    Sincroniza comentarios y métricas de una publicación institucional específica.
    """
    import asyncio

    from backend.modules.facebook_adapter.tasks import _run_facebook_sync_async

    async def _runner():
        return await _run_facebook_sync_async(
            publication_ids=[publication_id],
            fetch_new_posts=False,
            max_posts=1,
        )

    try:
        result = asyncio.run(_runner())
        result["publication_id"] = publication_id
        return result
    except Exception as e:
        return {
            "status": "FAILED",
            "error": str(e),
            "publication_id": publication_id,
        }


@shared_task(name="workers.sync_tasks.sync_tiktok_videos")
def sync_tiktok_videos(max_videos: int = 50, max_comments_per_video: int = 100) -> dict[str, Any]:
    """
    Sincroniza periódicamente videos y comentarios de TikTok.
    Wrapper que ejecuta la lógica async en un contexto síncrono.
    """
    import asyncio

    from backend.modules.tiktok_adapter.tasks import _run_tiktok_sync_async

    async def _runner():
        return await _run_tiktok_sync_async(max_posts=max_videos)

    try:
        result = asyncio.run(_runner())
        result["type"] = "tiktok_sync"
        result["max_comments_per_video"] = max_comments_per_video
        return result
    except Exception as e:
        return {
            "status": "FAILED",
            "error": str(e),
            "type": "tiktok_sync",
        }


@shared_task(name="workers.sync_tasks.sync_all_social_posts")
def sync_all_social_posts(platform: str | None = None) -> dict[str, Any]:
    """
    Sincroniza todos los posts de redes sociales activas.
    Si platform es None, sincroniza de todas las plataformas.
    """
    import asyncio

    async def _runner():
        from backend.modules.monitoring.service import MonitoringHubService
        from config import settings
        from database import AsyncSessionLocal
        from modules.social_accounts.models import SocialPlatform
        from modules.monitoring.schemas import RunSyncRequest

        async with AsyncSessionLocal() as db:
            platforms = [SocialPlatform.FACEBOOK, SocialPlatform.TIKTOK]
            results = {}

            for platform_enum in platforms:
                if platform and platform_enum.value.upper() != platform.upper():
                    continue

                try:
                    req = RunSyncRequest(
                        platform=platform_enum.value,
                        publication_ids=None,
                        fetch_new_posts=True,
                        max_posts=15,
                        max_comments_per_post=100,
                    )
                    result = await MonitoringHubService.run_social_sync(db, req, None)
                    results[platform_enum.value] = {
                        "status": result.status,
                        "posts_processed": result.posts_processed,
                    }
                except Exception as e:
                    results[platform_enum.value] = {"status": "FAILED", "error": str(e)}

            return results

    try:
        result = asyncio.run(_runner())
        return {"status": "COMPLETED", "results": result}
    except Exception as e:
        return {"status": "FAILED", "error": str(e)}