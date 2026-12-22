import contextlib
import os
import re
import uuid
from datetime import UTC, datetime
from typing import Any, cast

import httpx
from config import settings
from core.audit.service import record_audit_event
from core.cache import invalidate_all_caches
from core.logging_config import get_correlation_id
from modules.employees.models import OrganizationalUnit
from modules.iam.models import User
from modules.interactions.models import Interaction
from modules.publications.models import (
    MonitoringCampaign,
    MonitoringTarget,
    Publication,
)
from modules.publications.schemas import (
    FacebookRecentPostItem,
    ImportPostFromUrlRequest,
    MonitoringCampaignCreate,
    MonitoringTargetCreate,
    PublicationCreate,
)
from modules.shared.enums import AuditAction
from modules.shared.exceptions import EntityNotFoundException
from modules.social_accounts.models import SocialPlatform
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class PublicationService:

    # -------------------------------------------------------------------------
    # Publicaciones
    # -------------------------------------------------------------------------

    @staticmethod
    def canonical_post_key(external_post_id: str | None) -> str:
        """
        Clave canónica de un post para detectar duplicados equivalentes.

        Meta devuelve el mismo post como `1417185383929434` (extraído de la URL) o como
        `1612864202296619_1417185383929434` (id completo de página). Ambas formas
        deben resolver a la misma publicación.
        """
        ext = (external_post_id or "").strip()
        if not ext:
            return ""
        if "_" in ext:
            return ext.rsplit("_", 1)[-1]
        return ext if ext.isdigit() else f"#{ext}"

    @staticmethod
    async def find_existing_publication(
        db: AsyncSession,
        platform_id: uuid.UUID,
        external_post_id: str,
    ) -> Publication | None:
        """Busca una publicación por id exacto o por su forma canónica equivalente."""
        stmt = select(Publication).where(Publication.platform_id == platform_id).options(
            selectinload(Publication.platform)
        )
        wanted = (external_post_id or "").strip()
        wanted_key = PublicationService.canonical_post_key(wanted)
        for candidate in (await db.execute(stmt)).scalars().all():
            if candidate.external_post_id == wanted or (
                wanted_key and PublicationService.canonical_post_key(candidate.external_post_id) == wanted_key
            ):
                return candidate
        return None

    @staticmethod
    async def find_by_post_link(
        db: AsyncSession,
        platform_id: uuid.UUID,
        post_url: str | None,
        external_post_id: str | None = None,
    ) -> Publication | None:
        """
        Busca la publicación por cualquiera de los números que la identifican.

        Un mismo reel tiene dos: el del video (en su dirección) y el del post (en la API de
        Meta). Compara ambos contra el id y contra la dirección guardados. Si ya está
        registrada más de una vez, elige la que reúne más actividad verificada.
        """
        from modules.interactions.models import Interaction
        from modules.verification.models import Verification

        media_re = r"(?:/(?:posts|videos|reel|reels|photos|permalink|video)/(?:[^/?#]+/)*?|[?&](?:story_fbid|fbid|v)=)([0-9]{6,})"
        wanted = set(re.findall(media_re, post_url or ""))
        if external_post_id:
            wanted.add(PublicationService.canonical_post_key(external_post_id))
        wanted.discard("")
        if not wanted:
            return None

        rows = (
            await db.execute(
                select(Publication.id, Publication.external_post_id, Publication.post_url).where(
                    Publication.platform_id == platform_id
                )
            )
        ).all()
        ids = [
            pub_id
            for pub_id, ext, url in rows
            if PublicationService.canonical_post_key(ext) in wanted or wanted & set(re.findall(media_re, url or ""))
        ]
        if not ids:
            return None
        if len(ids) > 1:
            verified = dict(
                (
                    await db.execute(
                        select(Interaction.publication_id, func.count(Verification.id))
                        .join(Verification, Verification.interaction_id == Interaction.id)
                        .where(Interaction.publication_id.in_(ids))
                        .group_by(Interaction.publication_id)
                    )
                ).all()
            )
            ids.sort(key=lambda pub_id: (-verified.get(pub_id, 0), str(pub_id)))
        return (
            await db.execute(
                select(Publication).where(Publication.id == ids[0]).options(selectinload(Publication.platform))
            )
        ).scalar_one()

    @staticmethod
    async def create_publication(
        db: AsyncSession,
        pub_in: PublicationCreate,
        current_user: User,
    ) -> Publication:
        """
        Registra una publicación institucional de forma estrictamente idempotente.
        Si la publicación ya existe en la misma plataforma (incluidas sus formas
        equivalentes de id de Meta), no la duplica.
        """
        cid = get_correlation_id()

        # 1. Validar plataforma (soporta UUID o nombre de plataforma como FACEBOOK/TIKTOK)
        plat = None
        plat_input = str(pub_in.platform_id).strip()
        try:
            plat_uuid = uuid.UUID(plat_input)
            stmt_plat = select(SocialPlatform).where(SocialPlatform.id == plat_uuid)
            plat = (await db.execute(stmt_plat)).scalar_one_or_none()
        except Exception:
            plat = None

        if not plat:
            stmt_plat_name = select(SocialPlatform).where(
                func.upper(SocialPlatform.name) == plat_input.upper()
            )
            plat = (await db.execute(stmt_plat_name)).scalar_one_or_none()

        if not plat:
            stmt_fallback = select(SocialPlatform).order_by(SocialPlatform.created_at.asc()).limit(1)
            plat = (await db.execute(stmt_fallback)).scalar_one_or_none()

        if not plat:
            plat_name = plat_input.upper() if plat_input else "FACEBOOK"
            plat = SocialPlatform(
                name=plat_name,
                base_url="https://facebook.com" if "FACE" in plat_name else "https://tiktok.com",
                is_active=True,
            )
            db.add(plat)
            await db.flush()

        resolved_platform_id = plat.id

        # 2. Idempotencia: Verificar si el post_id (o su forma canónica) ya existe (Principio XI)
        existing = await PublicationService.find_existing_publication(
            db, resolved_platform_id, pub_in.external_post_id.strip()
        )
        if existing:
            return existing

        content = pub_in.content_text or getattr(pub_in, "title", None) or "Publicación Institucional GAMEA"
        post_url = pub_in.post_url
        if not post_url:
            if "TIKTOK" in plat.name.upper():
                post_url = f"https://tiktok.com/@alcaldia_elalto/video/{pub_in.external_post_id.strip()}"
            else:
                post_url = f"https://facebook.com/{pub_in.external_post_id.strip()}"

        pub = Publication(
            platform_id=resolved_platform_id,
            institutional_account_id=pub_in.institutional_account_id,
            external_post_id=pub_in.external_post_id.strip(),
            post_url=post_url,
            published_at=pub_in.published_at,
            content_text=content,
            media_type=pub_in.media_type or "POST",
            is_monitored=pub_in.is_monitored,
        )
        db.add(pub)

        # Asociar a campañas si se indicaron
        if pub_in.campaign_ids:
            for c_id in pub_in.campaign_ids:
                try:
                    c_uuid = uuid.UUID(str(c_id)) if not isinstance(c_id, uuid.UUID) else c_id
                    stmt_c = select(MonitoringCampaign).where(MonitoringCampaign.id == c_uuid)
                    camp = (await db.execute(stmt_c)).scalar_one_or_none()
                    if camp:
                        pub.campaigns.append(camp)
                except Exception:
                    pass

        await record_audit_event(
            db=db,
            action=AuditAction.CREATE,
            entity_name="Publication",
            entity_id=str(pub.id),
            user_id=str(current_user.id),
            user_email=current_user.email,
            new_state={"external_post_id": pub.external_post_id, "platform": plat.name},
            correlation_id=cid,
        )
        await db.commit()
        invalidate_all_caches()

        # Intentar extracción automática inicial de comentarios y reacciones (RF-COM-001)
        try:
            from modules.monitoring.schemas import RunSyncRequest
            from modules.monitoring.service import MonitoringHubService
            sync_req = RunSyncRequest(
                platform=plat.name.upper(),
                publication_ids=[str(pub.id)],
                fetch_new_posts=False,
                max_posts=1,
            )
            await MonitoringHubService.run_social_sync(db=db, req=sync_req, current_user=current_user)
        except Exception as e:
            import logging
            logging.getLogger(__name__).info(f"Sincronización inicial omitida o diferida para post {pub.external_post_id}: {str(e)}")

        stmt_reload = select(Publication).where(Publication.id == pub.id).options(selectinload(Publication.platform))
        return (await db.execute(stmt_reload)).scalar_one()

    @staticmethod
    async def list_publications(
        db: AsyncSession,
        platform_id: uuid.UUID | None = None,
        campaign_id: uuid.UUID | None = None,
        is_monitored: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Publication], int]:
        """Consulta paginada de publicaciones monitoreadas."""
        query = select(Publication)
        count_query = select(func.count()).select_from(Publication)

        if platform_id:
            query = query.where(Publication.platform_id == platform_id)
            count_query = count_query.where(Publication.platform_id == platform_id)
        if is_monitored is not None:
            query = query.where(Publication.is_monitored == is_monitored)
            count_query = count_query.where(Publication.is_monitored == is_monitored)
        if campaign_id:
            query = query.join(Publication.campaigns).where(MonitoringCampaign.id == campaign_id)
            count_query = count_query.join(Publication.campaigns).where(MonitoringCampaign.id == campaign_id)

        total = (await db.execute(count_query)).scalar_one()

        query = (
            query.order_by(Publication.published_at.desc())
            .offset(offset)
            .limit(limit)
            .options(selectinload(Publication.platform))
        )
        pubs = list((await db.execute(query)).scalars().all())
        return pubs, total

    @staticmethod
    async def get_publication_metrics(
        db: AsyncSession,
        pub_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, int]]:
        """Calcula el total de reacciones, comentarios y compartidos para una lista de publicaciones."""
        metrics: dict[uuid.UUID, dict[str, int]] = {p: {"reactions": 0, "comments": 0, "shares": 0} for p in pub_ids}
        if not pub_ids:
            return metrics

        stmt = (
            select(
                Interaction.publication_id,
                Interaction.interaction_type,
                func.count(Interaction.id),
            )
            .where(Interaction.publication_id.in_(pub_ids))
            .group_by(Interaction.publication_id, Interaction.interaction_type)
        )
        rows = (await db.execute(stmt)).all()
        for p_id, i_type, cnt in rows:
            if p_id not in metrics:
                metrics[p_id] = {"reactions": 0, "comments": 0, "shares": 0}
            t_upper = (i_type or "").upper()
            if t_upper in ["LIKE", "REACTION", "LOVE"]:
                metrics[p_id]["reactions"] += cnt
            elif t_upper in ["COMMENT", "REPLY"]:
                metrics[p_id]["comments"] += cnt
            elif t_upper in ["SHARE", "RETWEET", "REPOST"]:
                metrics[p_id]["shares"] += cnt
        return metrics

    @staticmethod
    async def import_from_url(
        db: AsyncSession,
        req: ImportPostFromUrlRequest,
        current_user: User,
        external_post_id: str | None = None,
    ) -> Publication:
        """
        Extrae automáticamente el ID del post desde una URL de Facebook o TikTok y lo registra en monitoreo.
        """
        raw_url = req.url.strip()
        platform_name = req.platform.upper()
        if "tiktok.com" in raw_url.lower():
            platform_name = "TIKTOK"
        elif "facebook.com" in raw_url.lower() or "fb.watch" in raw_url.lower():
            platform_name = "FACEBOOK"

        platform_row = (
            await db.execute(select(SocialPlatform).where(SocialPlatform.name == platform_name))
        ).scalar_one_or_none()
        if platform_row:
            known = await PublicationService.find_by_post_link(db, platform_row.id, raw_url, external_post_id)
            if known:
                return known

        # Extraer ID mediante regex avanzado
        extracted_id = external_post_id or ""
        # 1. Facebook share shortlinks: /share/p/1TnXUstXs3/ o /share/v/xyz/ o /share/r/xyz/ o /share/xyz/
        m_fb_share = re.search(r"/share/(?:[pvr]/)?([a-zA-Z0-9_-]+)", raw_url)
        if m_fb_share and not extracted_id:
            extracted_id = f"fb_share_{m_fb_share.group(1)}"

        # 2. Facebook: posts/pfbid... o posts/123456789 o videos/123 o reel/123
        if not extracted_id:
            m_fb_posts = re.search(r"/(?:posts|videos|reel|photos)/(pfbid[a-zA-Z0-9]+|[0-9]+)", raw_url)
            if m_fb_posts:
                extracted_id = m_fb_posts.group(1)

        # 3. Facebook: fbid=123456789 o story_fbid=123456789
        if not extracted_id:
            m_fbid = re.search(r"[?&](?:story_fbid|fbid)=([0-9]+)", raw_url)
            if m_fbid:
                extracted_id = m_fbid.group(1)

        # 4. TikTok: video/123456789
        if not extracted_id:
            m_tt = re.search(r"/video/([0-9]+)", raw_url)
            if m_tt:
                extracted_id = m_tt.group(1)

        # Si no se extrajo por patrones estándar, extraer el último segmento no vacío del path
        if not extracted_id:
            from urllib.parse import urlparse
            path_parts = [p for p in urlparse(raw_url).path.split("/") if p]
            if path_parts:
                last_seg = path_parts[-1]
                if len(last_seg) >= 4 and len(last_seg) <= 60:
                    extracted_id = f"post_{last_seg}"
            if not extracted_id:
                extracted_id = f"post_{abs(hash(raw_url))}"

        pub_create = PublicationCreate(
            platform_id=platform_name,
            external_post_id=extracted_id,
            post_url=raw_url,
            content_text=req.title or f"Publicación institucional ({platform_name}): {raw_url[:60]}...",
            media_type="POST",
            is_monitored=True,
            campaign_ids=[req.campaign_id] if req.campaign_id else [],
        )

        return await PublicationService.create_publication(db, pub_create, current_user)

    @staticmethod
    async def get_facebook_recent_posts(db: AsyncSession) -> list[FacebookRecentPostItem]:
        """
        Obtiene los últimos posts oficiales directamente desde la API Graph de Meta para la página GAMEA.
        """
        from core.security.encryption import decrypt_field
        from modules.monitoring.models import SocialConnectorConfig

        # 1. Obtener token de BD o variables de entorno
        stmt_cfg = select(SocialConnectorConfig).where(SocialConnectorConfig.platform_name == "FACEBOOK")
        fb_cfg = (await db.execute(stmt_cfg)).scalar_one_or_none()
        fb_token = ""
        if fb_cfg and fb_cfg.access_token_encrypted:
            with contextlib.suppress(Exception):
                fb_token = decrypt_field(fb_cfg.access_token_encrypted)
        if not fb_token:
            fb_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "")

        page_id = (fb_cfg.target_account_id if fb_cfg and fb_cfg.target_account_id else "") or os.environ.get("FACEBOOK_PAGE_ID", "1612864202296619")

        # Cargar IDs existentes en BD para marcar is_monitored (forma canónica:
        # evita duplicar un mismo post registrado como id numérico o id completo)
        stmt_existing = select(Publication.id, Publication.external_post_id)
        existing_map: dict[str, uuid.UUID] = {row[1]: row[0] for row in (await db.execute(stmt_existing)).all()}
        canonical_map: dict[str, uuid.UUID] = {
            PublicationService.canonical_post_key(ext): p_id for ext, p_id in existing_map.items()
        }

        def _resolve_existing(post_id: str) -> uuid.UUID | None:
            if post_id in existing_map:
                return existing_map[post_id]
            return canonical_map.get(PublicationService.canonical_post_key(post_id))

        items: list[FacebookRecentPostItem] = []

        env_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()

        async def _fetch_from_meta(tok: str) -> list[dict[str, Any]]:
            if not tok or len(tok) < 20 or "mock" in tok.lower():
                return []
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.get(
                        f"https://graph.facebook.com/{settings.FACEBOOK_GRAPH_VERSION}/{page_id}/posts",
                        params={
                            "fields": "id,message,created_time,permalink_url,shares",
                            "limit": 15,
                            "access_token": tok,
                        },
                    )
                    if resp.status_code == 200:
                        return cast("list[dict[str, Any]]", resp.json().get("data", []))
            except Exception:
                pass
            return []

        posts_data = await _fetch_from_meta(fb_token)
        if not posts_data and env_token and env_token != fb_token:
            posts_data = await _fetch_from_meta(env_token)
            if posts_data and fb_cfg:
                try:
                    from core.security.encryption import encrypt_field
                    fb_cfg.access_token_encrypted = encrypt_field(env_token)
                    fb_cfg.is_active = True
                    fb_cfg.updated_at = datetime.now(UTC)
                    db.add(fb_cfg)
                    await db.commit()
                except Exception:
                    pass

        for p in posts_data:
            p_id = p.get("id", "")
            shares_info = p.get("shares", {}) or {}
            resolved_id = _resolve_existing(p_id)
            items.append(
                FacebookRecentPostItem(
                    id=p_id,
                    message=p.get("message") or "Publicación institucional GAMEA",
                    created_time=p.get("created_time"),
                    permalink_url=p.get("permalink_url") or f"https://facebook.com/{p_id}",
                    shares_count=shares_info.get("count", 0),
                    is_monitored=resolved_id is not None,
                    existing_id=resolved_id,
                )
            )

        # Si la API de Meta no está disponible (token pendiente de renovación),
        # listar las publicaciones de Facebook ya registradas en la base de datos local
        if not items:
            stmt_local = (
                select(Publication)
                .join(SocialPlatform, Publication.platform_id == SocialPlatform.id)
                .where(SocialPlatform.name == "FACEBOOK")
                .order_by(Publication.created_at.desc())
                .limit(20)
            )
            local_pubs = list((await db.execute(stmt_local)).scalars().all())
            for lp in local_pubs:
                items.append(
                    FacebookRecentPostItem(
                        id=lp.external_post_id,
                        message=lp.content_text or "Publicación Institucional Alcaldía de El Alto",
                        created_time=lp.published_at.isoformat() if lp.published_at else None,
                        permalink_url=lp.post_url or f"https://facebook.com/{lp.external_post_id}",
                        shares_count=0,
                        is_monitored=lp.is_monitored,
                        existing_id=lp.id,
                    )
                )

        # En ambiente TEST puramente sintético (offline para pytest):
        if not items and os.environ.get("ENVIRONMENT", "").upper() == "TEST":
            sample_fb = [
                ("1612864202296619_1416238814024091", "Inauguración de obras de pavimentado e iluminación LED en el Distrito Municipal 8 de El Alto. #ElAltoAvanza", 42),
                ("1612864202296619_1416229634025009", "Gran Campaña de Vacunación y Atención Médica Gratuita en la Plaza del Tinku - Ciudad Satélite. #SaludElAlto", 18),
            ]
            for fid, fmsg, fshares in sample_fb:
                resolved_id = _resolve_existing(fid)
                items.append(
                    FacebookRecentPostItem(
                        id=fid,
                        message=fmsg,
                        created_time=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        permalink_url=f"https://facebook.com/{fid}",
                        shares_count=fshares,
                        is_monitored=resolved_id is not None,
                        existing_id=resolved_id,
                    )
                )

        return items


    # -------------------------------------------------------------------------
    # Campañas de Monitoreo
    # -------------------------------------------------------------------------

    @staticmethod
    async def create_campaign(
        db: AsyncSession,
        camp_in: MonitoringCampaignCreate,
        current_user: User,
    ) -> MonitoringCampaign:
        """Crea una campaña temática de monitoreo (REQ-PUB-003)."""
        cid = get_correlation_id()

        camp = MonitoringCampaign(
            title=camp_in.title.strip(),
            description=camp_in.description,
            start_date=camp_in.start_date,
            end_date=camp_in.end_date,
            is_active=camp_in.is_active,
        )

        if camp_in.publication_ids:
            stmt_pubs = select(Publication).where(Publication.id.in_(camp_in.publication_ids))
            pubs = list((await db.execute(stmt_pubs)).scalars().all())
            camp.publications = pubs

        db.add(camp)

        await record_audit_event(
            db=db,
            action=AuditAction.CREATE,
            entity_name="MonitoringCampaign",
            entity_id=str(camp.id),
            user_id=str(current_user.id),
            user_email=current_user.email,
            new_state={"title": camp.title, "start_date": camp.start_date.isoformat()},
            correlation_id=cid,
        )
        detailed = await PublicationService.get_campaign_detail(db, camp.id)
        return detailed or camp

    @staticmethod
    async def get_campaign_detail(db: AsyncSession, campaign_id: uuid.UUID) -> MonitoringCampaign | None:
        stmt = (
            select(MonitoringCampaign)
            .where(MonitoringCampaign.id == campaign_id)
            .options(
                selectinload(MonitoringCampaign.publications).selectinload(Publication.platform),
                selectinload(MonitoringCampaign.targets).selectinload(MonitoringTarget.organizational_unit),
            )
            .execution_options(populate_existing=True)
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def add_publications_to_campaign(
        db: AsyncSession,
        campaign_id: uuid.UUID,
        publication_ids: list[uuid.UUID],
        current_user: User,
    ) -> MonitoringCampaign:
        """Asocia publicaciones a una campaña existente."""
        camp = await PublicationService.get_campaign_detail(db, campaign_id)
        if not camp:
            raise EntityNotFoundException("MonitoringCampaign", str(campaign_id))

        stmt_pubs = select(Publication).where(Publication.id.in_(publication_ids))
        new_pubs = list((await db.execute(stmt_pubs)).scalars().all())

        existing_ids = {p.id for p in camp.publications}
        added_count = 0
        for p in new_pubs:
            if p.id not in existing_ids:
                camp.publications.append(p)
                added_count += 1

        cid = get_correlation_id()
        await record_audit_event(
            db=db,
            action=AuditAction.UPDATE,
            entity_name="MonitoringCampaign",
            entity_id=str(camp.id),
            user_id=str(current_user.id),
            user_email=current_user.email,
            details={"operation": "ADD_PUBLICATIONS", "count": added_count},
            correlation_id=cid,
        )
        detailed = await PublicationService.get_campaign_detail(db, campaign_id)
        return detailed or camp

    @staticmethod
    async def set_campaign_target(
        db: AsyncSession,
        campaign_id: uuid.UUID,
        target_in: MonitoringTargetCreate,
        current_user: User,
    ) -> MonitoringTarget:
        """Define o actualiza la meta porcentual para una unidad organizacional (REQ-PUB-004)."""
        # Validar campaña
        stmt_camp = (
            select(MonitoringCampaign)
            .where(MonitoringCampaign.id == campaign_id)
            .options(selectinload(MonitoringCampaign.targets))
        )
        camp = (await db.execute(stmt_camp)).scalar_one_or_none()
        if not camp:
            raise EntityNotFoundException("MonitoringCampaign", str(campaign_id))

        # Validar unidad
        stmt_unit = select(OrganizationalUnit).where(OrganizationalUnit.id == target_in.organizational_unit_id)
        unit = (await db.execute(stmt_unit)).scalar_one_or_none()
        if not unit:
            raise EntityNotFoundException("OrganizationalUnit", str(target_in.organizational_unit_id))

        # Verificar si ya existe meta para esta unidad en esta campaña
        stmt_target = select(MonitoringTarget).where(
            MonitoringTarget.campaign_id == campaign_id,
            MonitoringTarget.organizational_unit_id == target_in.organizational_unit_id,
        )
        target = (await db.execute(stmt_target)).scalar_one_or_none()

        cid = get_correlation_id()
        if not target:
            target = MonitoringTarget(
                campaign_id=campaign_id,
                organizational_unit_id=target_in.organizational_unit_id,
                target_percentage=target_in.target_percentage,
                target_count=target_in.target_count,
                description=target_in.description,
            )
            camp.targets.append(target)
            db.add(target)
            action = AuditAction.CREATE
        else:
            target.target_percentage = target_in.target_percentage
            target.target_count = target_in.target_count
            target.description = target_in.description
            action = AuditAction.UPDATE

        await record_audit_event(
            db=db,
            action=action,
            entity_name="MonitoringTarget",
            entity_id=str(target.id),
            user_id=str(current_user.id),
            user_email=current_user.email,
            new_state={
                "campaign_id": str(campaign_id),
                "unit_id": str(unit.id),
                "target_percentage": target.target_percentage,
            },
            correlation_id=cid,
        )
        await db.refresh(target)
        return target
