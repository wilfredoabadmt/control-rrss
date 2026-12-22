"""
Varias cuentas de Facebook y TikTok por funcionario: padrón, importación, asociación de
interacciones, matriz, tablero y exportaciones.
"""

import io
import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from core.security.auth import get_current_user
from core.security.encryption import encrypt_field, hash_blind_index
from database import get_async_db
from httpx import ASGITransport, AsyncClient
from modules.analytics.service import AnalyticsService
from modules.employees.importer import EmployeePayrollImporter
from modules.employees.models import Employee, OrganizationalUnit
from modules.iam.models import Role, User
from modules.interactions.models import Interaction
from modules.monitoring.schemas import (
    AutoCapturePostRequest,
    EmployeeActivityVerifyRequest,
    MonitoredPersonCreate,
)
from modules.monitoring.service import MonitoringHubService
from modules.publications.models import Publication
from modules.shared.enums import EmployeeStatus, UserRole
from modules.shared.exceptions import ValidationException
from modules.social_accounts.accounts import AccountBook
from modules.social_accounts.models import SocialAccount, SocialPlatform
from openpyxl import load_workbook
from sqlalchemy import func, select

from main import app

CI = "GAMEA-100"
OTHER = "GAMEA-200"
FACEBOOK = ["ana.condori", "ana.condori.oficial", "ana.respaldo"]
TIKTOK = ["ana_tk", "ana_tk2", "ana_tk3"]


@pytest.fixture(autouse=True)
def _no_synthetic_sync(monkeypatch):
    """En pruebas, la sincronización inventa una reacción por funcionario; aquí se cuentan las reales."""

    async def no_sync(*args, **kwargs):
        return None

    monkeypatch.setattr(MonitoringHubService, "run_social_sync", no_sync)


@pytest_asyncio.fixture
async def admin(async_db):
    user = User(
        id=uuid.uuid4(),
        email="cuentas@elalto.gob.bo",
        full_name="Administrador",
        password_hash="x",
        is_active=True,
        workspace_type="GLOBAL",
        roles=[Role(name=UserRole.SUPER_ADMIN.value, description="x")],
    )
    unit = OrganizationalUnit(name="Unidad de Prensa", code="UP-1", status="ACTIVE")
    async_db.add_all([user, unit])
    await async_db.flush()
    for ci, first, last in ((CI, "Ana", "Condori Mamani"), (OTHER, "Luis", "Quispe Flores")):
        async_db.add(
            Employee(
                employee_id=ci,
                document_number_encrypted=encrypt_field(ci),
                document_hash=hash_blind_index(ci),
                first_name=first,
                last_name=last,
                organizational_unit_id=unit.id,
                direction_name="Dirección de Comunicación",
                status=EmployeeStatus.ACTIVE.value,
            )
        )
    await async_db.commit()
    return user


@pytest_asyncio.fixture
async def api(async_db, admin):
    async def override_db():
        yield async_db

    app.dependency_overrides[get_async_db] = override_db
    async def override_user():
        await async_db.refresh(admin)  # una petición rechazada revierte la sesión y lo deja caducado
        return admin

    app.dependency_overrides[get_current_user] = override_user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def _link(db, employee_id=CI, facebook=FACEBOOK, tiktok=TIKTOK):
    for platform, names in (("FACEBOOK", facebook), ("TIKTOK", tiktok)):
        book = await AccountBook.load(db, platform)
        for name in names:
            await book.add(employee_id, name, None)
    await db.commit()


async def _capture(db, user, *, post="https://www.facebook.com/gamea/posts/900100", platform="FACEBOOK", reactions=(), comments=()):
    return await MonitoringHubService.auto_capture_post(
        db,
        AutoCapturePostRequest(
            post_url=post,
            post_title="Obra",
            platform=platform,
            reactions=[{"author_name": n, "profile_url": u, "reaction_type": t} for n, u, t in reactions],
            comments=[{"author_name": n, "profile_url": u, "comment_text": t} for n, u, t in comments],
        ),
        user,
    )


async def _row(db, ci=CI):
    matrix = await MonitoringHubService.get_activity_matrix(db)
    rows = [r for r in matrix.rows if r.employee_id == ci]
    assert len(rows) == 1
    return rows[0]


def fb(name: str) -> str:
    return f"https://www.facebook.com/{name}"


# --------------------------------------------------------------------------- padrón


def _inputs(facebook=FACEBOOK, tiktok=TIKTOK):
    return [{"platform": "FACEBOOK", "username": n} for n in facebook] + [
        {"platform": "TIKTOK", "username": n} for n in tiktok
    ]


@pytest.mark.asyncio
async def test_roster_adds_edits_and_removes_accounts(api, async_db):
    url = f"/api/v1/employees/{CI}"
    res = await api.patch(url, json={"social_accounts": _inputs()})
    assert res.status_code == 200, res.text
    accounts = res.json()["social_accounts"]
    assert [a["username"] for a in accounts if a["platform"] == "FACEBOOK"] == FACEBOOK
    assert [a["username"] for a in accounts if a["platform"] == "TIKTOK"] == TIKTOK
    assert [a["username"] for a in accounts if a["is_primary"]] == [FACEBOOK[0], TIKTOK[0]]

    # Corregir una, quitar otra y agregar una cuarta en la misma edición
    kept = [{k: a[k] for k in ("id", "platform", "username", "profile_url")} for a in accounts]
    removed = next(a for a in kept if a["username"] == "ana.condori.oficial")
    edited = next(a for a in kept if a["username"] == "ana_tk2")
    edited.update(username="ana_nueva", profile_url=None)
    kept.remove(removed)
    kept.append({"platform": "TIKTOK", "username": "ana_tk4"})
    res = await api.patch(url, json={"social_accounts": kept})
    assert res.status_code == 200, res.text
    names = {a["username"]: a["id"] for a in res.json()["social_accounts"]}
    assert set(names) == {"ana.condori", "ana.respaldo", "ana_tk", "ana_nueva", "ana_tk3", "ana_tk4"}
    assert names["ana_nueva"] == edited["id"]

    # La retirada se conserva en la base y vuelve con el mismo registro
    row = await async_db.get(SocialAccount, uuid.UUID(removed["id"]))
    assert row is not None and row.binding_status != "ACTIVE"
    res = await api.patch(url, json={"social_accounts": kept + [{"platform": "FACEBOOK", "username": "ana.condori.oficial"}]})
    assert removed["id"] in [a["id"] for a in res.json()["social_accounts"]]

    # Un cambio ajeno a las cuentas no las toca, y la lista las devuelve completas
    res = await api.patch(url, json={"first_name": "Ana María"})
    assert len(res.json()["social_accounts"]) == 7
    listing = (await api.get("/api/v1/employees/")).json()["items"]
    assert len(next(e for e in listing if e["employee_id"] == CI)["social_accounts"]) == 7


@pytest.mark.asyncio
async def test_roster_creates_employee_with_several_accounts(api):
    res = await api.post(
        "/api/v1/employees/",
        json={"employee_id": "NUEVO-1", "first_name": "Eva", "last_name": "Rojas", "social_accounts": _inputs()},
    )
    assert res.status_code == 201, res.text
    assert len(res.json()["social_accounts"]) == 6


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["ana.condori", "@Ana.Condori", "https://m.facebook.com/ana.condori?ref=x"])
async def test_same_account_cannot_belong_to_two_employees(api, async_db, value):
    await _link(async_db)
    res = await api.patch(
        f"/api/v1/employees/{OTHER}",
        json={"social_accounts": [{"platform": "FACEBOOK", "username": "luis.ok"}, {"platform": "FACEBOOK", "username": value}]},
    )
    assert res.status_code == 400
    assert CI in res.text or "Ana" in res.text
    detail = (await api.get(f"/api/v1/employees/{OTHER}")).json()
    assert detail["social_accounts"] == []


@pytest.mark.asyncio
async def test_repeated_account_in_the_form_is_stored_once(api):
    res = await api.patch(
        f"/api/v1/employees/{CI}",
        json={"social_accounts": _inputs(["ana.condori", fb("ana.condori")], [])},
    )
    if res.status_code == 200:
        assert len(res.json()["social_accounts"]) == 1
    else:
        assert res.status_code == 400


# --------------------------------------------------------------------------- importación


@pytest.mark.asyncio
async def test_import_adds_accounts_and_reports_conflicts(async_db, admin):
    await _link(async_db, facebook=["ana.condori"], tiktok=[])
    csv = (
        "CI,Nombres,Apellidos,Facebook,Facebook 2,TikTok\n"
        f'{CI},Ana,Condori Mamani,ana.condori,ana.dos,"ana_tk; ana_tk2; ana_tk3"\n'
        f"{OTHER},Luis,Quispe Flores,ana.dos,luis.q,luis_tk\n"
    ).encode()
    for _ in range(2):  # repetir el archivo no duplica nada
        report = await EmployeePayrollImporter.import_payroll_file(async_db, csv, "p.csv", admin)
        assert any("ana.dos" in e for e in report.errors)
    rows = await async_db.execute(select(SocialAccount.employee_id, SocialAccount.current_username))
    found = {}
    for emp, name in rows:
        found.setdefault(emp, []).append(name.lstrip("@"))
    assert sorted(found[CI]) == ["ana.condori", "ana.dos", "ana_tk", "ana_tk2", "ana_tk3"]
    assert sorted(found[OTHER]) == ["luis.q", "luis_tk"]


# --------------------------------------------------------------------------- asociación y tablero


@pytest.mark.asyncio
async def test_every_account_counts_in_one_row_and_participation_once(async_db, admin):
    await _link(async_db)
    for _ in range(2):  # la segunda captura del mismo post actualiza, no duplica
        res = await _capture(
            async_db,
            admin,
            reactions=[("Ana C", fb(n), t) for n, t in zip(FACEBOOK, ("LIKE", "LOVE", "LIKE"), strict=True)],
            comments=[("Ana C", fb(FACEBOOK[0]), "Excelente obra"), ("Ana C", fb(FACEBOOK[1]), "Muy bien")],
        )
        assert res.reactions_matched == 1  # un funcionario, aunque tenga tres cuentas
        await _capture(
            async_db,
            admin,
            post="https://www.tiktok.com/@gamea/video/7300000000000000001",
            platform="TIKTOK",
            comments=[("Ana", f"https://www.tiktok.com/@{n}", f"Hola {n}") for n in TIKTOK],
        )

    row = await _row(async_db)
    assert (row.total_reactions, row.total_comments) == (3, 5)
    by_name = {a.username.lstrip("@"): (a.total_reactions, a.total_comments) for a in row.accounts}
    assert by_name == {
        "ana.condori": (1, 1), "ana.condori.oficial": (1, 1), "ana.respaldo": (1, 0),
        "ana_tk": (0, 1), "ana_tk2": (0, 1), "ana_tk3": (0, 1),
    }

    overview = await AnalyticsService.get_overview(async_db)
    assert overview.kpis.total_reactions == 3
    assert overview.kpis.total_comments == 5
    assert overview.kpis.participating_employees == 1
    assert overview.kpis.total_employees == 2

    table = await AnalyticsService.get_employees_table(async_db)
    items = [i for i in table.items if i.employee_id == CI]
    assert len(items) == 1
    assert (items[0].total_reactions, items[0].total_comments) == (3, 5)
    assert items[0].participated_posts_count == 2
    assert items[0].reactions_by_type == {"LIKE": 2, "LOVE": 1, "COMMENT": 5}
    assert sum(a.total_comments for a in items[0].accounts) == 5
    assert len({c.interaction_id for c in items[0].comments}) == 5

    # Exportaciones
    matrix_book = load_workbook(await MonitoringHubService.export_matrix_excel(async_db))
    breakdown = [r for r in matrix_book["Detalle por Cuenta"].iter_rows(min_row=2, values_only=True) if r[0] == CI]
    assert len(breakdown) == 6 and sum(r[4] for r in breakdown) == 3 and sum(r[5] for r in breakdown) == 5
    report = load_workbook(io.BytesIO(await AnalyticsService.export_excel(async_db)))
    breakdown = [r for r in report["Detalle por Cuenta"].iter_rows(min_row=4, values_only=True) if r[0] == CI]
    assert len(breakdown) == 6 and sum(r[4] for r in breakdown) == 3


@pytest.mark.asyncio
async def test_search_finds_employee_by_any_account(async_db, admin):
    await _link(async_db)
    await _capture(async_db, admin, reactions=[("Ana C", fb(FACEBOOK[2]), "LIKE")])
    matrix = await MonitoringHubService.get_activity_matrix(async_db, search="ana_tk3")
    assert [r.employee_id for r in matrix.rows] == [CI]


@pytest.mark.asyncio
async def test_activity_without_known_account_is_not_counted_twice(async_db, admin):
    """La misma reacción leída primero solo por nombre y luego con el enlace del perfil es una."""
    await _link(async_db)
    await _capture(async_db, admin, reactions=[("Ana Condori Mamani", None, "LIKE")])
    row = await _row(async_db)
    assert row.total_reactions == 1
    assert [(a.account_id, a.total_reactions) for a in row.accounts if a.total_reactions] == [(None, 1)]

    await _capture(async_db, admin, reactions=[("Ana Condori Mamani", fb(FACEBOOK[1]), "LOVE")])
    row = await _row(async_db)
    assert row.total_reactions == 1
    assert [a.username for a in row.accounts if a.total_reactions] == [FACEBOOK[1]]

    await _capture(async_db, admin, reactions=[("Ana Condori Mamani", None, "LIKE")])
    assert (await _row(async_db)).total_reactions == 1


@pytest.mark.asyncio
async def test_single_account_employee_keeps_one_record_per_post(async_db, admin):
    await _link(async_db, OTHER, ["luis.q"], [])
    await _capture(async_db, admin, reactions=[("Luis Quispe Flores", None, "LIKE")])
    await _capture(async_db, admin, reactions=[("Luis", fb("luis.q"), "LOVE")])
    count = await async_db.scalar(select(func.count(Interaction.id)))
    assert count == 1
    row = await _row(async_db, OTHER)
    assert row.total_reactions == 1
    assert row.posts[0].reaction_type == "LOVE"


@pytest.mark.asyncio
async def test_activity_of_a_removed_account_is_kept(api, async_db, admin):
    await _link(async_db)
    await _capture(async_db, admin, reactions=[("Ana C", fb(n), "LIKE") for n in FACEBOOK])
    listing = (await api.get(f"/api/v1/employees/{CI}")).json()["social_accounts"]
    keep = [a for a in listing if a["username"] in (FACEBOOK[0], *TIKTOK)]
    body = [{k: a[k] for k in ("id", "platform", "username", "profile_url")} for a in keep]
    assert (await api.patch(f"/api/v1/employees/{CI}", json={"social_accounts": body})).status_code == 200

    row = await _row(async_db)
    assert row.total_reactions == 3
    assert sum(a.total_reactions for a in row.accounts) == 3

    # Una nueva captura de la cuenta que queda no pisa lo que hicieron las retiradas
    await _capture(async_db, admin, reactions=[("Ana C", fb(FACEBOOK[0]), "LOVE")])
    assert (await _row(async_db)).total_reactions == 3


@pytest.mark.asyncio
async def test_older_interactions_are_resolved_by_their_evidence(async_db, admin):
    """Interacciones anteriores a la migración, sin cuenta anotada."""
    await _link(async_db)
    platform = await async_db.scalar(select(SocialPlatform).where(SocialPlatform.name == "FACEBOOK"))
    pub = Publication(
        platform_id=platform.id, external_post_id="old-1", content_text="Antigua", post_url="https://facebook.com/x/posts/1",
        published_at=datetime.now(UTC),
    )
    async_db.add(pub)
    await async_db.flush()
    for name in FACEBOOK[:2]:
        async_db.add(
            Interaction(
                publication_id=pub.id, platform_id=platform.id, external_interaction_id=f"old_{name}", interaction_type="LIKE",
                external_author_id=name, external_author_name=name, reaction_type="LIKE",
                captured_at=datetime.now(UTC), capture_method="POLLING",
            )
        )
    await async_db.commit()
    row = await _row(async_db)
    assert row.total_reactions == 2
    assert {a.username for a in row.accounts if a.total_reactions} == set(FACEBOOK[:2])


@pytest.mark.asyncio
async def test_manual_audit_keeps_accounts_and_does_not_duplicate(async_db, admin):
    await _link(async_db)
    res = await _capture(
        async_db, admin,
        reactions=[("Ana C", fb(FACEBOOK[0]), "LIKE"), ("Ana C", fb(FACEBOOK[1]), "LOVE")],
        comments=[("Ana C", fb(FACEBOOK[1]), "Muy bien")],
    )
    before = await _row(async_db)
    post = before.posts[0]
    # Guardar el formulario tal como se abre: lo que muestra es la suma de las cuentas
    await MonitoringHubService.verify_employee_activity(
        async_db,
        EmployeeActivityVerifyRequest(
            employee_id=CI, publication_id=res.publication_id, reaction_type=post.reaction_type,
            comment_text=post.comment_text, facebook_account=before.facebook_handle,
        ),
        admin,
    )
    after = await _row(async_db)
    assert (after.total_reactions, after.total_comments) == (before.total_reactions, before.total_comments) == (2, 1)
    assert len([a for a in after.accounts if a.account_id]) == 6


@pytest.mark.asyncio
async def test_audience_form_corrects_the_primary_and_keeps_the_rest(async_db, admin):
    await _link(async_db)

    def person(ci, value):
        return MonitoredPersonCreate(ci=ci, first_name="Ana", last_name="Condori Mamani", facebook_account=value)

    res = await MonitoringHubService.add_monitored_person(async_db, person(CI, "ana.corregida"), admin)
    assert res.facebook_account == "ana.corregida"
    assert [a.username for a in res.social_accounts if a.platform == "FACEBOOK"] == ["ana.corregida", *FACEBOOK[1:]]
    with pytest.raises(ValidationException):
        await MonitoringHubService.add_monitored_person(async_db, person(OTHER, FACEBOOK[1]), admin)
