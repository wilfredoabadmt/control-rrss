"""
Pruebas de Captura Automática, Webhooks Meta, Persistencia e Invalidación de Caché.
Valida:
1. Cierre de endpoints destructivos sin autenticación (/clean-audits, /audits/clean-manual).
2. Ingesta idempotente y cruce automático vía Webhook de Meta (/webhooks/facebook).
3. No sobrescritura de comentarios al importar reacciones de un mismo funcionario.
4. Captura automática estructurada (/monitoring/hub/auto-capture) + invalidación de caché inmediata.
"""

import json
import uuid
from datetime import UTC, datetime

import pytest
from config import settings
from fastapi.testclient import TestClient
from main import app
from modules.employees.models import Employee, OrganizationalUnit
from modules.iam.models import Role, User
from modules.interactions.models import Interaction
from modules.monitoring.schemas import (
    AutoCapturedCommentItem,
    AutoCapturedReactionItem,
    AutoCapturePostRequest,
    ImportCommentsBatchRequest,
    ImportReactionsBatchRequest,
)
from modules.monitoring.service import MonitoringHubService
from modules.publications.models import Publication
from modules.shared.enums import BindingStatus, EmployeeStatus, UserRole
from modules.social_accounts.models import SocialAccount, SocialPlatform
from modules.verification.models import Verification
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_destructive_clean_endpoints_blocked_or_protected(async_db: AsyncSession):
    """Verifica que no existan endpoints GET públicos que borren interacciones/verificaciones."""
    client = TestClient(app)

    resp_direct = client.get(f"{settings.API_V1_STR}/clean-audits")
    assert resp_direct.status_code == 404

    resp_manual_get = client.get(f"{settings.API_V1_STR}/monitoring/audits/clean-manual-get")
    assert resp_manual_get.status_code == 404

    # DELETE /monitoring/audits/clean-manual requiere autenticación SUPER_ADMIN
    resp_del = client.delete(f"{settings.API_V1_STR}/monitoring/audits/clean-manual")
    assert resp_del.status_code in (401, 403)


@pytest.mark.asyncio
async def test_import_reactions_does_not_overwrite_existing_comment(async_db: AsyncSession):
    """
    Si un funcionario comentó e hizo reacción en la misma publicación,
    importar reacciones NO debe sobrescribir la fila de tipo COMMENT.
    """
    role = Role(name=UserRole.SUPER_ADMIN.value, description="Admin")
    async_db.add(role)
    await async_db.flush()

    admin = User(
        email="auditor.integridad@elalto.gob.bo",
        full_name="Auditor Integridad",
        password_hash="x",
        is_active=True,
        workspace_type="GLOBAL",
        roles=[role],
    )
    ou = OrganizationalUnit(name="Unidad de Registro", code="UREG-01", status="ACTIVE")
    async_db.add_all([admin, ou])
    await async_db.flush()

    emp = Employee(
        employee_id="GAMEA-990011",
        document_number_encrypted="enc",
        document_hash="hash_990011",
        first_name="Angela Carmen",
        last_name="Paz Mitta",
        organizational_unit_id=ou.id,
        direction_name="Dirección de Talento Humano",
        status=EmployeeStatus.ACTIVE.value,
    )
    async_db.add(emp)

    plat = (
        await async_db.execute(select(SocialPlatform).where(SocialPlatform.name == "FACEBOOK"))
    ).scalar_one()
    pub = Publication(
        platform_id=plat.id,
        external_post_id="1612864202296619_888888",
        post_url="https://facebook.com/1612864202296619_888888",
        published_at=datetime.now(UTC),
        content_text="Publicación de prueba integridad",
        is_monitored=True,
    )
    async_db.add(pub)
    await async_db.commit()

    # 1. Importar comentario primero
    res_c = await MonitoringHubService.import_comments_batch(
        async_db,
        ImportCommentsBatchRequest(
            publication_id=pub.id,
            raw_text="Angela Carmen Paz Mitta\n·\nExcelente gestión\nResponder",
        ),
        admin,
    )
    assert res_c.matched_count == 1

    # 2. Importar reacción después
    res_r = await MonitoringHubService.import_reactions_batch(
        async_db,
        ImportReactionsBatchRequest(
            publication_id=pub.id,
            raw_text="Angela Carmen Paz Mitta",
            default_reaction_type="LOVE",
        ),
        admin,
    )
    assert res_r.matched_count == 1

    # 3. Verificar que coexisten COMMENT y LIKE en BD y ambos se reflejan en la matriz
    rows = (
        await async_db.execute(select(Interaction).where(Interaction.publication_id == pub.id))
    ).scalars().all()
    types = {r.interaction_type for r in rows}
    assert "COMMENT" in types
    assert "LIKE" in types

    matrix = await MonitoringHubService.get_activity_matrix(async_db, publication_id=pub.id)
    emp_row = next(r for r in matrix.rows if r.employee_id == emp.employee_id)
    assert emp_row.total_reactions == 1
    assert emp_row.total_comments == 1
    assert emp_row.posts[0].reaction_type == "LOVE"
    assert emp_row.posts[0].comment_text == "Excelente gestión"


@pytest.mark.asyncio
async def test_auto_capture_post_creates_pub_persists_and_invalidates_cache(async_db: AsyncSession):
    """
    auto_capture_post auto-registra publicación por URL, cruza reacciones y comentarios
    e invalida caché para que la lectura inmediata devuelva los datos persistidos.
    """
    admin = User(
        email="captura.auto@elalto.gob.bo",
        full_name="Operador Captura",
        password_hash="x",
        is_active=True,
        workspace_type="GLOBAL",
    )
    ou = OrganizationalUnit(name="Unidad de Prensa", code="UPRE-02", status="ACTIVE")
    async_db.add_all([admin, ou])
    await async_db.flush()

    emp = Employee(
        employee_id="GAMEA-771122",
        document_number_encrypted="enc",
        document_hash="hash_771122",
        first_name="Carla",
        last_name="Flores Quispe",
        organizational_unit_id=ou.id,
        direction_name="Dirección de Comunicación",
        status=EmployeeStatus.ACTIVE.value,
    )
    async_db.add(emp)
    await async_db.flush()

    plat = (
        await async_db.execute(select(SocialPlatform).where(SocialPlatform.name == "FACEBOOK"))
    ).scalar_one()
    async_db.add(
        SocialAccount(
            employee_id=emp.employee_id,
            platform_id=plat.id,
            current_username="carla.flores.elalto",
            profile_url="https://facebook.com/carla.flores.elalto",
            binding_status=BindingStatus.ACTIVE.value,
        )
    )
    await async_db.commit()

    # Pre-calentar caché con matriz vacía
    initial_matrix = await MonitoringHubService.get_activity_matrix(async_db)
    assert initial_matrix.summary.total_reactions == 0

    # Ejecutar auto-captura estructurada por URL
    res = await MonitoringHubService.auto_capture_post(
        async_db,
        AutoCapturePostRequest(
            post_url="https://www.facebook.com/AlcaldiaElAlto/posts/9988776655",
            post_title="Obras en Distrito 8",
            platform="FACEBOOK",
            reactions=[
                AutoCapturedReactionItem(
                    author_name="Carla Flores",
                    profile_url="https://facebook.com/carla.flores.elalto",
                    reaction_type="LOVE",
                ),
                AutoCapturedReactionItem(
                    author_name="Vecino Ciudadano",
                    profile_url="https://facebook.com/vecino1",
                    reaction_type="LIKE",
                ),
            ],
            comments=[
                AutoCapturedCommentItem(
                    author_name="Carla Flores",
                    profile_url="https://facebook.com/carla.flores.elalto",
                    comment_text="Adelante con las obras",
                ),
                AutoCapturedCommentItem(
                    author_name="Juan Ciudadano",
                    comment_text="Muy buena iniciativa",
                ),
            ],
        ),
        admin,
    )

    assert res.success is True
    assert res.reactions_matched == 1
    assert res.comments_matched == 1
    assert res.citizen_comments_saved == 1

    # Lectura inmediata sin esperar TTL de caché debe mostrar la interacción guardada
    updated_matrix = await MonitoringHubService.get_activity_matrix(async_db)
    assert updated_matrix.summary.total_reactions == 1
    assert updated_matrix.summary.total_comments == 1


@pytest.mark.asyncio
async def test_meta_webhook_feed_persists_comment_and_verifies_employee(async_db: AsyncSession):
    """El receptor de webhooks de Meta persiste eventos feed reales de comentarios en BD."""
    from modules.facebook_adapter.webhook import _process_meta_feed_events

    ou = OrganizationalUnit(name="Unidad Digital", code="UDIG-01", status="ACTIVE")
    async_db.add(ou)
    await async_db.flush()

    emp = Employee(
        employee_id="GAMEA-554433",
        document_number_encrypted="enc",
        document_hash="hash_554433",
        first_name="Mateo",
        last_name="Condori Mamani",
        organizational_unit_id=ou.id,
        direction_name="Dirección de Comunicación",
        status=EmployeeStatus.ACTIVE.value,
    )
    async_db.add(emp)
    await async_db.commit()

    payload = {
        "object": "page",
        "entry": [
            {
                "id": "1612864202296619",
                "time": 1775000000,
                "changes": [
                    {
                        "field": "feed",
                        "value": {
                            "item": "comment",
                            "verb": "add",
                            "post_id": "1612864202296619_1234567890",
                            "comment_id": "1234567890_999111",
                            "message": "Apoyando la gestión municipal",
                            "from": {"id": "fb_mateo_1", "name": "Mateo Condori Mamani"},
                        },
                    }
                ],
            }
        ],
    }

    processed = await _process_meta_feed_events(async_db, payload)
    assert processed == 1

    # Idempotencia: repetir el mismo payload no debe duplicar la interacción
    processed_dup = await _process_meta_feed_events(async_db, payload)
    assert processed_dup == 1

    ints = (
        await async_db.execute(
            select(Interaction).where(Interaction.external_interaction_id == "1234567890_999111")
        )
    ).scalars().all()
    assert len(ints) == 1

    vers = (
        await async_db.execute(
            select(Verification).where(Verification.interaction_id == ints[0].id)
        )
    ).scalars().all()
    assert len(vers) == 1
    assert vers[0].employee_id == emp.employee_id
