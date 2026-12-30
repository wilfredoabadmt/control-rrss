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


async def _capture_context(db: AsyncSession) -> tuple[User, Employee, SocialPlatform]:
    user = User(email="captura@elalto.gob.bo", full_name="Operador", password_hash="x", is_active=True, workspace_type="GLOBAL")
    unit = OrganizationalUnit(name="Unidad Captura", code="UCAP-01", status="ACTIVE")
    db.add_all([user, unit])
    await db.flush()
    emp = Employee(
        employee_id="GAMEA-313131",
        document_number_encrypted="enc",
        document_hash="hash_313131",
        first_name="Rosmery",
        last_name="Choque Villca",
        organizational_unit_id=unit.id,
        status=EmployeeStatus.ACTIVE.value,
    )
    db.add(emp)
    await db.flush()
    plat = (await db.execute(select(SocialPlatform).where(SocialPlatform.name == "FACEBOOK"))).scalar_one()
    return user, emp, plat


@pytest.mark.asyncio
async def test_auto_capture_names_anonymous_comments_instead_of_duplicating(async_db: AsyncSession):
    """El comentario que Meta entregó sin autor se completa con el nombre leído por la extensión."""
    user, emp, plat = await _capture_context(async_db)
    pub = Publication(
        platform_id=plat.id,
        external_post_id="1612864202296619_700700700",
        post_url="https://www.facebook.com/reel/900900900/",
        published_at=datetime.now(UTC),
        content_text="Reel",
    )
    async_db.add(pub)
    await async_db.flush()
    for comment_id in ("111111", "222222"):
        async_db.add(
            Interaction(
                publication_id=pub.id,
                platform_id=plat.id,
                interaction_type="COMMENT",
                external_interaction_id=f"700700700_{comment_id}",
                external_author_id="anonimo",
                external_author_name="Usuario Facebook",
                content_text="Texto",
                capture_method="POLLING",
                data_origin_type="CITIZEN_COMMENT_ON_OFFICIAL",
                captured_at=datetime.now(UTC),
            )
        )
    await async_db.commit()

    req = AutoCapturePostRequest(
        post_url="https://www.facebook.com/reel/900900900",
        external_post_id="900900900",
        comments=[
            AutoCapturedCommentItem(author_name="Rosmery Choque Villca", comment_text="Texto", external_comment_id="111111"),
            AutoCapturedCommentItem(author_name="Vecina Zona Norte", comment_text="Texto", external_comment_id="222222"),
        ],
    )
    for _ in range(2):
        res = await MonitoringHubService.auto_capture_post(async_db, req, user)
        assert res.publication_id == pub.id
        assert res.comments_matched == 1

    rows = (await async_db.execute(select(Interaction).where(Interaction.publication_id == pub.id))).scalars().all()
    assert {r.external_author_name for r in rows} == {"Rosmery Choque Villca", "Vecina Zona Norte"}
    assert len(rows) == 2
    vers = (await async_db.execute(select(Verification))).scalars().all()
    assert [v.employee_id for v in vers] == [emp.employee_id]


@pytest.mark.asyncio
async def test_auto_capture_unknown_reaction_type_keeps_registered_one(async_db: AsyncSession):
    user, _, _ = await _capture_context(async_db)

    def request(reaction_type: str | None) -> AutoCapturePostRequest:
        return AutoCapturePostRequest(
            post_url="https://www.facebook.com/ElAlto/posts/pfbid0AbCdEf",
            external_post_id="800800800",
            reactions=[AutoCapturedReactionItem(author_name="Rosmery Choque Villca", reaction_type=reaction_type)],
        )

    first = await MonitoringHubService.auto_capture_post(async_db, request("LOVE"), user)
    second = await MonitoringHubService.auto_capture_post(async_db, request(None), user)
    assert first.publication_id == second.publication_id
    assert second.matched_employees[0].reaction_type == "LOVE"
    pub = (await async_db.execute(select(Publication))).scalar_one()
    assert pub.external_post_id == "800800800"


@pytest.mark.asyncio
async def test_meta_webhook_reaction_can_change_and_be_removed(async_db: AsyncSession):
    from modules.facebook_adapter.webhook import _process_meta_feed_events

    await _capture_context(async_db)
    await async_db.commit()

    async def send(verb: str, reaction_type: str) -> list[Interaction]:
        value = {
            "item": "reaction",
            "verb": verb,
            "reaction_type": reaction_type,
            "post_id": "1612864202296619_600600600",
            "from": {"id": "555", "name": "Rosmery Choque Villca"},
        }
        payload = {"object": "page", "entry": [{"id": "1", "time": 1775000000, "changes": [{"field": "feed", "value": value}]}]}
        assert await _process_meta_feed_events(async_db, payload) == 1
        return list((await async_db.execute(select(Interaction))).scalars().all())

    assert [r.reaction_type for r in await send("add", "like")] == ["LIKE"]
    assert [r.reaction_type for r in await send("edit", "love")] == ["LOVE"]
    assert len((await async_db.execute(select(Verification))).scalars().all()) == 1
    assert await send("remove", "love") == []
    assert (await async_db.execute(select(Verification))).scalars().all() == []


@pytest.mark.asyncio
async def test_meta_webhook_names_comment_stored_without_author(async_db: AsyncSession):
    from modules.facebook_adapter.webhook import _process_meta_feed_events

    _, emp, plat = await _capture_context(async_db)
    pub = Publication(
        platform_id=plat.id,
        external_post_id="1612864202296619_500500500",
        post_url="https://www.facebook.com/500500500",
        published_at=datetime.now(UTC),
        content_text="Post",
    )
    async_db.add(pub)
    await async_db.flush()
    async_db.add(
        Interaction(
            publication_id=pub.id,
            platform_id=plat.id,
            interaction_type="COMMENT",
            external_interaction_id="500500500_333333",
            external_author_id="anonimo",
            external_author_name="Usuario Facebook",
            content_text="Bien",
            capture_method="POLLING",
            data_origin_type="CITIZEN_COMMENT_ON_OFFICIAL",
            captured_at=datetime.now(UTC),
        )
    )
    await async_db.commit()
    value = {
        "item": "comment",
        "verb": "add",
        "post_id": "1612864202296619_500500500",
        "comment_id": "500500500_333333",
        "message": "Bien",
        "from": {"id": "555", "name": "Rosmery Choque Villca"},
    }
    await _process_meta_feed_events(
        async_db, {"object": "page", "entry": [{"id": "1", "changes": [{"field": "feed", "value": value}]}]}
    )
    row = (await async_db.execute(select(Interaction))).scalar_one()
    assert row.external_author_name == "Rosmery Choque Villca"
    assert (await async_db.execute(select(Verification))).scalar_one().employee_id == emp.employee_id


@pytest.mark.asyncio
async def test_auto_capture_account_shared_by_two_people_uses_the_name(async_db: AsyncSession):
    """Si dos fichas tienen la misma cuenta de Facebook, la reacción no se asigna a la persona equivocada."""
    user, emp, plat = await _capture_context(async_db)
    other = Employee(
        employee_id="GAMEA-414141",
        document_number_encrypted="enc",
        document_hash="hash_414141",
        first_name="Sergio",
        last_name="Poma Tarqui",
        organizational_unit_id=emp.organizational_unit_id,
        status=EmployeeStatus.ACTIVE.value,
    )
    async_db.add(other)
    await async_db.flush()
    for owner in (emp, other):
        async_db.add(
            SocialAccount(
                employee_id=owner.employee_id,
                platform_id=plat.id,
                current_username="rosmery.choquevillca",
                profile_url="https://www.facebook.com/rosmery.choquevillca",
                binding_status=BindingStatus.ACTIVE.value,
            )
        )
    await async_db.commit()
    res = await MonitoringHubService.auto_capture_post(
        async_db,
        AutoCapturePostRequest(
            post_url="https://www.facebook.com/ElAlto/posts/400400400",
            reactions=[
                AutoCapturedReactionItem(
                    author_name="Rosmery Choque Villca",
                    profile_url="https://www.facebook.com/rosmery.choquevillca",
                    reaction_type="LIKE",
                )
            ],
        ),
        user,
    )
    assert [m.employee_id for m in res.matched_employees] == [emp.employee_id]

    # Con un nombre visible que no se parece a ninguno se avisa de la cuenta repetida, y no se recorta la lista
    strangers = [AutoCapturedReactionItem(author_name=f"Vecino Zutano{i} Xq{i}") for i in range(70)]
    res = await MonitoringHubService.auto_capture_post(
        async_db,
        AutoCapturePostRequest(
            post_url="https://www.facebook.com/ElAlto/posts/400400401",
            reactions=[
                AutoCapturedReactionItem(
                    author_name="Kz Qx", profile_url="https://www.facebook.com/rosmery.choquevillca"
                ),
                *strangers,
            ],
        ),
        user,
    )
    assert res.matched_employees == []
    assert len(res.ambiguous_names) == 1
    assert "Rosmery" in res.ambiguous_names[0] and "Sergio Poma Tarqui" in res.ambiguous_names[0]
    assert len(res.unmatched_names) == 70


async def _capture_alias(db: AsyncSession, user: User, post: str, url: str | None, comment: bool = False):
    name = "Aprende Marketing Conmigo"
    items = (
        {"comments": [AutoCapturedCommentItem(author_name=name, comment_text="Bien", profile_url=url)]}
        if comment
        else {"reactions": [AutoCapturedReactionItem(author_name=name, profile_url=url, reaction_type="LOVE")]}
    )
    return await MonitoringHubService.auto_capture_post(
        db, AutoCapturePostRequest(post_url=f"https://www.facebook.com/ElAlto/posts/{post}", **items), user
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("learned_from_comment", [True, False])
async def test_auto_capture_matches_by_account_alias_not_by_person_name(
    async_db: AsyncSession, learned_from_comment: bool
):
    """Una cuenta con alias se cruza por su enlace y, ya conocida, también cuando no hay enlace."""
    user, emp, plat = await _capture_context(async_db)
    async_db.add(
        SocialAccount(
            employee_id=emp.employee_id,
            platform_id=plat.id,
            current_username="aprendemkt",
            profile_url="https://www.facebook.com/aprendemkt",
            binding_status=BindingStatus.ACTIVE.value,
        )
    )
    await async_db.commit()

    unknown = await _capture_alias(async_db, user, "710000001", None)
    assert unknown.matched_employees == [] and unknown.unmatched_names == ["Aprende Marketing Conmigo"]

    first = await _capture_alias(
        async_db, user, "710000002", "https://www.facebook.com/aprendemkt", learned_from_comment
    )
    found = first.matched_comment_employees if learned_from_comment else first.matched_employees
    assert [(m.employee_id, m.match_reason) for m in found] == [(emp.employee_id, "URL_HANDLE")]

    later = await _capture_alias(async_db, user, "710000003", None)
    assert [(m.employee_id, m.match_reason) for m in later.matched_employees] == [(emp.employee_id, "KNOWN_ALIAS")]

    # Otra persona con el mismo nombre visible, pero con otra cuenta
    homonym = await _capture_alias(async_db, user, "710000004", "https://www.facebook.com/otra.persona")
    assert homonym.matched_employees == []


@pytest.mark.asyncio
async def test_visible_account_name_keeps_link_and_matches(async_db: AsyncSession):
    """Escribir el nombre visible de la cuenta conserva el enlace registrado y ambos sirven para cruzar."""
    from modules.employees.service import EmployeeService

    user, emp, _ = await _capture_context(async_db)
    for value in ("https://www.facebook.com/aprendemkt", "Aprende Marketing Conmigo"):
        await EmployeeService._link_or_update_social_account(async_db, emp.employee_id, "FACEBOOK", value)
        await async_db.commit()
    account = (await async_db.execute(select(SocialAccount))).scalar_one()
    assert account.profile_url == "https://www.facebook.com/aprendemkt"

    by_name = await _capture_alias(async_db, user, "720000001", None)
    by_link = await _capture_alias(async_db, user, "720000002", "https://www.facebook.com/aprendemkt")
    assert by_name.matched_employees[0].match_reason == "HANDLE"
    assert by_link.matched_employees[0].match_reason == "URL_HANDLE"
