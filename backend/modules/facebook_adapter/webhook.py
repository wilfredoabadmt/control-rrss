"""
Receptor de Webhooks de Meta (Facebook / Instagram) — GAMEA Social Monitor
Principio XIV: Resiliencia
Principio XV: Ingesta Idempotente
REQ-FBI-005
"""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any

from config import settings
from core.cache import invalidate_all_caches
from core.logging_config import get_logger
from database import get_async_db
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from modules.interactions.matcher import InteractionMatcher, MatchStatus
from modules.interactions.models import Interaction
from modules.interactions.processor import InteractionProcessor
from modules.interactions.schemas import InteractionCreate
from modules.publications.models import Publication
from modules.publications.service import PublicationService
from modules.shared.enums import (
    CaptureMethod,
    DataOriginType,
    InteractionType,
    SocialPlatformType,
    VerificationStatus,
)
from modules.social_accounts.models import SocialPlatform
from modules.verification.models import Verification
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = get_logger(__name__)

router = APIRouter(prefix="/webhooks/facebook", tags=["Webhooks"])


def verify_facebook_signature(payload: bytes, signature_header: str | None, app_secret: str) -> bool:
    """
    Valida la firma HMAC-SHA256 enviada por Meta en el encabezado X-Hub-Signature-256.
    """
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_signature = signature_header[7:]
    mac = hmac.new(app_secret.encode("utf-8"), msg=payload, digestmod=hashlib.sha256)
    computed_signature = mac.hexdigest()

    return hmac.compare_digest(computed_signature, expected_signature)


def _parse_event_timestamp(raw_ts: Any) -> datetime:
    if isinstance(raw_ts, (int, float)):
        try:
            return datetime.fromtimestamp(float(raw_ts), tz=UTC)
        except Exception:
            pass
    if isinstance(raw_ts, str):
        try:
            return datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except Exception:
            pass
    return datetime.now(UTC)


async def _ensure_facebook_platform(db: AsyncSession) -> SocialPlatform:
    plat = (
        await db.execute(select(SocialPlatform).where(SocialPlatform.name == SocialPlatformType.FACEBOOK.value))
    ).scalar_one_or_none()
    if plat:
        return plat
    plat = SocialPlatform(name=SocialPlatformType.FACEBOOK.value, base_url="https://facebook.com", is_active=True)
    db.add(plat)
    await db.flush()
    return plat


async def _ensure_webhook_publication(
    db: AsyncSession,
    platform: SocialPlatform,
    post_id: str,
    created_at: datetime,
    message: str | None = None,
) -> Publication:
    existing = await PublicationService.find_existing_publication(db, platform.id, post_id)
    if existing:
        return existing

    pub = Publication(
        platform_id=platform.id,
        external_post_id=post_id[:100],
        post_url=f"https://facebook.com/{post_id}",
        published_at=created_at,
        content_text=message or "Publicación institucional detectada vía Webhook de Meta",
        media_type="POST",
        is_monitored=True,
    )
    db.add(pub)
    await db.flush()
    return pub


async def _complete_author(db: AsyncSession, interaction: Interaction, author_id: str | None, name: str | None) -> None:
    """Pone autor a un comentario que la consulta periódica guardó sin nombre."""
    if name and (interaction.external_author_name or "Usuario Facebook") == "Usuario Facebook":
        interaction.external_author_name = name
        if author_id:
            interaction.external_author_id = author_id[:100]
        await db.flush()


async def _remove_reaction(db: AsyncSession, publication: Publication, ext_react_id: str) -> None:
    """La persona retiró su reacción: se elimina solo la registrada por este mismo canal."""
    row = (
        await db.execute(
            select(Interaction)
            .where(
                Interaction.publication_id == publication.id,
                Interaction.external_interaction_id == ext_react_id,
                Interaction.capture_method == CaptureMethod.WEBHOOK.value,
            )
            .options(selectinload(Interaction.verifications), selectinload(Interaction.evidences))
        )
    ).scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.flush()


async def _process_meta_feed_events(db: AsyncSession, payload: dict[str, Any]) -> int:
    """
    Procesa eventos reales de Meta (`entry[].changes[]` con `field == "feed"`)
    garantizando ingesta idempotente en PostgreSQL y cruce contra el padrón.
    """
    entries = payload.get("entry") or []
    if not entries or payload.get("object", "page") != "page":
        return 0

    fb_plat = await _ensure_facebook_platform(db)
    match_ctx = await InteractionMatcher.build_match_context(db)
    processed_count = 0

    for entry in entries:
        changes = entry.get("changes") or []
        for change in changes:
            if change.get("field") != "feed":
                continue
            val = change.get("value") or {}
            item = str(val.get("item") or "").lower()
            verb = str(val.get("verb") or "").lower()
            post_id = str(val.get("post_id") or "").strip()
            if not post_id:
                continue

            event_dt = _parse_event_timestamp(val.get("created_time") or entry.get("time"))

            # 1. Publicación nueva de la página
            if item in ("status", "photo", "video", "post", "share") and verb in ("add", "edited"):
                await _ensure_webhook_publication(
                    db=db,
                    platform=fb_plat,
                    post_id=post_id,
                    created_at=event_dt,
                    message=val.get("message"),
                )
                processed_count += 1
                continue

            if verb not in ("add", "edit", "edited") and not (verb == "remove" and item == "reaction"):
                continue

            pub = await _ensure_webhook_publication(
                db=db,
                platform=fb_plat,
                post_id=post_id,
                created_at=event_dt,
            )

            sender_info = val.get("from") or {}
            sender_id = str(sender_info.get("id") or val.get("sender_id") or "").strip() or None
            sender_name = str(sender_info.get("name") or val.get("sender_name") or "").strip() or None

            # 2. Comentario en tiempo real
            if item == "comment":
                comment_id = str(val.get("comment_id") or "").strip()
                if not comment_id:
                    continue
                item_create = InteractionCreate(
                    publication_id=pub.id,
                    platform_id=fb_plat.id,
                    interaction_type=InteractionType.COMMENT.value,
                    external_interaction_id=comment_id[:100],
                    external_post_id=post_id[:100],
                    external_author_id=sender_id[:100] if sender_id else None,
                    external_author_name=sender_name,
                    content_text=val.get("message") or "",
                    external_created_at=event_dt,
                    capture_method=CaptureMethod.WEBHOOK.value,
                    api_version=settings.FACEBOOK_GRAPH_VERSION,
                    data_origin_type=DataOriginType.CITIZEN_COMMENT_ON_OFFICIAL.value,
                    source_platform=SocialPlatformType.FACEBOOK.value,
                    raw_payload=json.dumps(val, ensure_ascii=False),
                )
                interaction = await InteractionProcessor.process_interaction(db, item_create, current_user_id="META_WEBHOOK")
                await _complete_author(db, interaction, sender_id, sender_name)
                match_res = await InteractionMatcher.match_interaction(db, interaction, context=match_ctx)
                if match_res.status == MatchStatus.MATCHED and match_res.employee:
                    interaction.data_origin_type = DataOriginType.EMPLOYEE_INTERACTION_OFFICIAL.value
                    existing_ver = (
                        await db.execute(
                            select(Verification).where(
                                Verification.interaction_id == interaction.id,
                                Verification.employee_id == match_res.employee.employee_id,
                            )
                        )
                    ).scalar_one_or_none()
                    if not existing_ver:
                        db.add(
                            Verification(
                                interaction_id=interaction.id,
                                employee_id=match_res.employee.employee_id,
                                verification_status=VerificationStatus.VERIFIED_AUTOMATIC.value,
                                verification_method="WEBHOOK_AUTO_MATCHER",
                                explanation=(
                                    f"Comentario capturado en tiempo real vía Webhook Meta y cruzado con "
                                    f"{match_res.employee.first_name} {match_res.employee.last_name}."
                                ),
                            )
                        )
                pub.meta_comments_total = (pub.meta_comments_total or 0) + 1
                pub.last_sync_at = datetime.now(UTC)
                processed_count += 1

            # 3. Reacción en tiempo real
            elif item == "reaction":
                reaction_type = str(val.get("reaction_type") or "LIKE").upper()
                ext_react_id = f"wh_react_{post_id}_{sender_id or sender_name}"[:100]
                if verb == "remove":
                    if sender_id or sender_name:
                        await _remove_reaction(db, pub, ext_react_id)
                    pub.meta_reactions_total = max((pub.meta_reactions_total or 0) - 1, 0)
                    processed_count += 1
                    continue
                if sender_id or sender_name:
                    item_create = InteractionCreate(
                        publication_id=pub.id,
                        platform_id=fb_plat.id,
                        interaction_type=InteractionType.LIKE.value,
                        external_interaction_id=ext_react_id,
                        external_post_id=post_id[:100],
                        external_author_id=sender_id[:100] if sender_id else None,
                        external_author_name=sender_name,
                        reaction_type=reaction_type,
                        external_created_at=event_dt,
                        capture_method=CaptureMethod.WEBHOOK.value,
                        api_version=settings.FACEBOOK_GRAPH_VERSION,
                        data_origin_type=DataOriginType.EMPLOYEE_INTERACTION_OFFICIAL.value,
                        source_platform=SocialPlatformType.FACEBOOK.value,
                        raw_payload=json.dumps(val, ensure_ascii=False),
                    )
                    interaction = await InteractionProcessor.process_interaction(
                        db, item_create, current_user_id="META_WEBHOOK"
                    )
                    # Quien ya había reaccionado puede cambiar de "Me gusta" a "Me encanta"
                    interaction.reaction_type = reaction_type
                    match_res = await InteractionMatcher.match_interaction(db, interaction, context=match_ctx)
                    if match_res.status == MatchStatus.MATCHED and match_res.employee:
                        existing_ver = (
                            await db.execute(
                                select(Verification).where(
                                    Verification.interaction_id == interaction.id,
                                    Verification.employee_id == match_res.employee.employee_id,
                                )
                            )
                        ).scalar_one_or_none()
                        if not existing_ver:
                            db.add(
                                Verification(
                                    interaction_id=interaction.id,
                                    employee_id=match_res.employee.employee_id,
                                    verification_status=VerificationStatus.VERIFIED_AUTOMATIC.value,
                                    verification_method="WEBHOOK_AUTO_MATCHER",
                                    explanation=(
                                        f"Reacción {reaction_type} capturada vía Webhook Meta y cruzada con "
                                        f"{match_res.employee.first_name} {match_res.employee.last_name}."
                                    ),
                                )
                            )
                if verb == "add":
                    pub.meta_reactions_total = (pub.meta_reactions_total or 0) + 1
                pub.meta_metrics_synced_at = datetime.now(UTC)
                pub.last_sync_at = datetime.now(UTC)
                processed_count += 1

    if processed_count > 0:
        await db.commit()
        invalidate_all_caches()

    return processed_count


@router.get("", include_in_schema=False)
@router.get("/", summary="Verificación de suscripción a Webhooks de Meta (REQ-FBI-005)")
async def verify_webhook_subscription(
    hub_mode: str = Query(..., alias="hub.mode"),
    hub_challenge: str = Query(..., alias="hub.challenge"),
    hub_verify_token: str = Query(..., alias="hub.verify_token"),
):
    """
    Endpoint de desafío (challenge) para registro y verificación de webhooks en Meta Developers.
    """
    if hub_mode == "subscribe" and hub_verify_token == settings.FACEBOOK_VERIFY_TOKEN:
        return Response(content=hub_challenge, media_type="text/plain", status_code=status.HTTP_200_OK)

    logger.warning("facebook_webhook_subscription_failed", hub_mode=hub_mode)
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token de verificación inválido")


@router.post("", include_in_schema=False)
@router.post("/", summary="Recepción de eventos asíncronos de Meta (REQ-FBI-005)")
async def receive_facebook_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_async_db),
):
    """
    Recepción de notificaciones de publicaciones, comentarios y reacciones en tiempo real.
    Persiste los eventos de forma idempotente en PostgreSQL y cruza contra el padrón.
    """
    raw_body = await request.body()

    # Validar firma si app_secret está configurado
    if (
        settings.FACEBOOK_APP_SECRET
        and settings.FACEBOOK_APP_SECRET != "mock_facebook_app_secret"
        and not verify_facebook_signature(raw_body, x_hub_signature_256, settings.FACEBOOK_APP_SECRET)
    ):
        logger.error("facebook_webhook_invalid_signature")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Firma criptográfica de webhook inválida",
        )

    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        logger.error("facebook_webhook_payload_decode_error", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payload no es un JSON válido",
        ) from exc

    entries = payload.get("entry", [])
    processed_events = 0
    try:
        processed_events = await _process_meta_feed_events(db, payload)
    except Exception as exc:
        await db.rollback()
        logger.warning("facebook_webhook_processing_warning", error=str(exc), exc_info=True)

    logger.info(
        "facebook_webhook_received",
        entries_count=len(entries),
        processed_events=processed_events,
    )

    # Retornar 200 OK inmediatamente a Meta conforme a los requisitos de su protocolo
    return {
        "status": "EVENT_RECEIVED",
        "entries_count": len(entries),
        "processed_events": processed_events,
    }
