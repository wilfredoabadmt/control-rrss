"""
Pruebas del esquema de roles simplificado: tres roles asignables, el rol anterior
COMMUNICATIONS_LEAD conservado y la protección de las cuentas SUPER_ADMIN.
"""

import pytest
import pytest_asyncio
from core.security.tokens import create_access_token
from database import Base, get_async_db
from fastapi.testclient import TestClient
from main import app
from modules.iam.models import Role
from modules.iam.schemas import UserCreate
from modules.iam.seed import seed_roles_and_permissions
from modules.iam.service import IAMService
from modules.shared.enums import UserRole
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PASSWORD = "ClaveDePrueba2026!"


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


@pytest_asyncio.fixture
async def users(session_factory):
    """Un usuario por rol: {rol: (id, encabezados de autenticación)}."""
    result = {}
    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        for role in UserRole:
            user = await IAMService.create_user(
                session,
                UserCreate(
                    email=f"{role.value.lower()}@elalto.gob.bo",
                    password=PASSWORD,
                    full_name=f"Usuario {role.value}",
                    role_names=[role.value],
                ),
            )
            token = create_access_token(subject=str(user.id), roles=[role.value])
            result[role.value] = (str(user.id), {"Authorization": f"Bearer {token}"})
        await session.commit()
    return result


@pytest.fixture
def client(session_factory):
    async def override_get_async_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_async_db] = override_get_async_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _new_user(role: str) -> dict:
    return {
        "email": f"nuevo.{role.lower()}@elalto.gob.bo",
        "password": PASSWORD,
        "full_name": "Usuario Nuevo",
        "role_names": [role],
    }


@pytest.mark.parametrize(
    ("role", "expected"),
    [("SUPER_ADMIN", 201), ("ANALYST", 201), ("COMMUNICATIONS_LEAD", 201), ("DIRECTOR", 403)],
)
def test_campaign_creation_by_role(client, users, role, expected):
    response = client.post("/api/v1/campaigns/", json={"title": "Campaña de prueba"}, headers=users[role][1])
    assert response.status_code == expected, response.text


@pytest.mark.parametrize(("role", "expected"), [("ANALYST", 422), ("DIRECTOR", 403)])
def test_institutional_account_access_by_role(client, users, role, expected):
    """Sin datos, 422 indica que el rol fue admitido y solo falló la validación del formulario."""
    response = client.post("/api/v1/social-accounts/institutional", json={}, headers=users[role][1])
    assert response.status_code == expected, response.text


@pytest.mark.parametrize("role", ["DIRECTOR", "COMMUNICATIONS_LEAD"])
def test_non_admin_cannot_grant_or_modify_super_admin(client, users, role):
    own_id, headers = users[role]
    admin_id, admin_headers = users["SUPER_ADMIN"]

    attempts = [
        client.post("/api/v1/users/", json=_new_user("SUPER_ADMIN"), headers=headers),
        client.patch(f"/api/v1/users/{own_id}", json={"role_names": ["SUPER_ADMIN"]}, headers=headers),
        client.patch(f"/api/v1/users/{own_id}/roles", json={"role_names": ["SUPER_ADMIN"]}, headers=headers),
        client.patch(f"/api/v1/users/{admin_id}", json={"password": "OtraClave2026!!"}, headers=headers),
        client.patch(f"/api/v1/users/{admin_id}/roles", json={"role_names": ["ANALYST"]}, headers=headers),
        client.delete(f"/api/v1/users/{admin_id}", headers=headers),
    ]
    assert [r.status_code for r in attempts] == [403] * len(attempts), [r.text for r in attempts]

    # Nada cambió: el administrador sigue activo y el solicitante conserva su rol.
    listed = client.get("/api/v1/users/", headers=admin_headers).json()["items"]
    by_id = {u["id"]: u for u in listed}
    assert by_id[admin_id]["is_active"] is True
    assert [r["name"] for r in by_id[admin_id]["roles"]] == ["SUPER_ADMIN"]
    assert [r["name"] for r in by_id[own_id]["roles"]] == [role]
    assert len(listed) == len(users)


@pytest.mark.parametrize("role", ["DIRECTOR", "COMMUNICATIONS_LEAD"])
def test_user_managers_still_manage_other_users(client, users, role):
    headers = users[role][1]
    created = client.post("/api/v1/users/", json=_new_user("ANALYST"), headers=headers)
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    updated = client.patch(f"/api/v1/users/{user_id}", json={"role_names": ["DIRECTOR"]}, headers=headers)
    assert updated.status_code == 200, updated.text
    assert client.delete(f"/api/v1/users/{user_id}", headers=headers).status_code == 200


def test_super_admin_can_grant_super_admin(client, users):
    response = client.post("/api/v1/users/", json=_new_user("SUPER_ADMIN"), headers=users["SUPER_ADMIN"][1])
    assert response.status_code == 201, response.text


@pytest.mark.asyncio
async def test_reseeding_keeps_previous_role_and_its_users(session_factory, users):
    """El seed corre en cada arranque: no debe quitar el rol anterior a quien ya lo tiene."""
    import uuid

    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        await session.commit()
    async with session_factory() as session:
        for role, (user_id, _) in users.items():
            user = await IAMService.get_user_by_id(session, uuid.UUID(user_id))
            assert [r.name for r in user.roles] == [role]


@pytest.mark.asyncio
async def test_role_descriptions_fit_database_column(session_factory, users):
    """roles.description es VARCHAR(255): PostgreSQL rechaza textos más largos y SQLite no avisa."""
    async with session_factory() as session:
        roles = (await session.execute(select(Role))).scalars().all()
    assert {r.name: len(r.description) for r in roles if len(r.description) > 255} == {}
