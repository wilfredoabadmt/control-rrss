"""
Pruebas de Integración de Endpoints HTTP de IAM y Auditoría — GAMEA Social Monitor
"""

import uuid

import pytest
import pytest_asyncio
from core.security.tokens import create_access_token
from database import Base, get_async_db
from fastapi.testclient import TestClient
from main import app
from modules.iam.models import Role, User
from modules.iam.schemas import UserCreate
from modules.iam.seed import seed_roles_and_permissions
from modules.iam.service import IAMService
from modules.shared.enums import UserRole
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def test_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def client(test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)

    async def override_get_async_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_async_db] = override_get_async_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_login_invalid_credentials_returns_401(client, test_engine):
    """POST /api/v1/auth/login con credenciales inexistentes retorna 401."""
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        await seed_roles_and_permissions(session)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "noexiste@elalto.gob.bo", "password": "WrongPassword123!"},
    )
    assert response.status_code == 401
    assert "Credenciales" in response.json()["detail"]


def test_create_user_without_token_returns_401(client):
    """POST /api/v1/users sin token retorna 401."""
    response = client.post(
        "/api/v1/users/",
        json={
            "email": "nuevo@elalto.gob.bo",
            "full_name": "Nuevo Funcionario",
            "password": "Password1234!#",
            "role_names": ["ANALYST"],
        },
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_user_with_non_admin_token_returns_403(client, test_engine):
    """
    REQ-IAM-002: Usuario con rol ANALYST no puede crear usuarios (retorna 403).
    """
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    analyst_user_id = uuid.uuid4()

    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        analyst_role = (await session.execute(
            Role.__table__.select().where(Role.name == UserRole.ANALYST.value)
        )).first()

        analyst = User(
            id=analyst_user_id,
            email="analista_api@elalto.gob.bo",
            full_name="Analista API",
            password_hash="somehash",
            is_active=True,
        )
        session.add(analyst)
        await session.flush()
        # Asignar rol
        await session.execute(
            Base.metadata.tables["user_roles"].insert().values(
                user_id=analyst_user_id,
                role_id=analyst_role.id,
            )
        )
        await session.commit()

    token = create_access_token(
        subject=str(analyst_user_id),
        roles=[UserRole.ANALYST.value],
    )
    response = client.post(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "intruso@elalto.gob.bo",
            "full_name": "Intruso",
            "password": "Password1234!#",
            "role_names": ["ANALYST"],
        },
    )
    assert response.status_code == 403
    assert "Permisos insuficientes" in response.json()["detail"]


def test_list_audit_events_without_token_returns_401(client):
    """GET /api/v1/audit/events sin token retorna 401."""
    response = client.get("/api/v1/audit/events")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_user_crud_api_with_four_role_catalog(client, test_engine):
    """CRUD HTTP de usuarios valida catálogo de 4 roles, roles desconocidos y contraseñas débiles."""
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        admin = await IAMService.create_user(
            session,
            UserCreate(
                email="admin.api@elalto.gob.bo",
                full_name="Admin API",
                password="SuperAdmin2026!#ElAlto",
                role_names=[UserRole.SUPER_ADMIN.value],
                workspace_type="GLOBAL",
            ),
        )
        admin_id = admin.id
        await session.commit()

    token = create_access_token(subject=str(admin_id), roles=[UserRole.SUPER_ADMIN.value])
    headers = {"Authorization": f"Bearer {token}"}

    roles_response = client.get("/api/v1/roles/", headers=headers)
    assert roles_response.status_code == 200
    roles_payload = roles_response.json()
    assert {role["name"] for role in roles_payload} == {
        "SUPER_ADMIN",
        "DIRECTOR",
        "COMMUNICATIONS_LEAD",
        "ANALYST",
    }
    director = next(role for role in roles_payload if role["name"] == "DIRECTOR")
    director_codes = {perm["code"] for perm in director["permissions"]}
    assert {"audit:read", "audit:export"} <= director_codes
    assert "users:create" not in director_codes
    assert "system:configure" not in director_codes

    create_response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "email": "nuevo.crud@elalto.gob.bo",
            "full_name": "Nuevo CRUD",
            "password": "Password1234!#",
            "role_names": ["DIRECTOR"],
        },
    )
    assert create_response.status_code == 201
    created = create_response.json()
    assert [role["name"] for role in created["roles"]] == ["DIRECTOR"]
    user_id = created["id"]

    patch_response = client.patch(
        f"/api/v1/users/{user_id}",
        headers=headers,
        json={"role_names": ["ANALYST"]},
    )
    assert patch_response.status_code == 200
    assert [role["name"] for role in patch_response.json()["roles"]] == ["ANALYST"]

    roles_patch_response = client.patch(
        f"/api/v1/users/{user_id}/roles",
        headers=headers,
        json={"role_names": ["COMMUNICATIONS_LEAD"]},
    )
    assert roles_patch_response.status_code == 200
    assert [role["name"] for role in roles_patch_response.json()["roles"]] == [
        "COMMUNICATIONS_LEAD"
    ]

    unknown_role_response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "email": "rol.desconocido@elalto.gob.bo",
            "full_name": "Rol Desconocido",
            "password": "Password1234!#",
            "role_names": ["AUDITOR"],
        },
    )
    assert unknown_role_response.status_code == 400
    assert "SUPER_ADMIN, DIRECTOR, COMMUNICATIONS_LEAD, ANALYST" in (
        unknown_role_response.json()["detail"]
    )

    empty_role_response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "email": "rol.vacio@elalto.gob.bo",
            "full_name": "Rol Vacio",
            "password": "Password1234!#",
            "role_names": [],
        },
    )
    assert empty_role_response.status_code == 400
    assert "al menos un rol" in empty_role_response.json()["detail"].lower()

    weak_password_response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "email": "clave.debil@elalto.gob.bo",
            "full_name": "Clave Debil",
            "password": "debil1234567",
            "role_names": ["ANALYST"],
        },
    )
    assert weak_password_response.status_code == 400

    short_password_response = client.post(
        "/api/v1/users/",
        headers=headers,
        json={
            "email": "clave.corta@elalto.gob.bo",
            "full_name": "Clave Corta",
            "password": "Short1!#",
            "role_names": ["ANALYST"],
        },
    )
    assert short_password_response.status_code == 422

    patch_unknown_role = client.patch(
        f"/api/v1/users/{user_id}",
        headers=headers,
        json={"role_names": ["VIEWER"]},
    )
    assert patch_unknown_role.status_code == 400
    assert "SUPER_ADMIN, DIRECTOR, COMMUNICATIONS_LEAD, ANALYST" in (
        patch_unknown_role.json()["detail"]
    )

    patch_weak_password = client.patch(
        f"/api/v1/users/{user_id}",
        headers=headers,
        json={"password": "debil1234567"},
    )
    assert patch_weak_password.status_code == 400

    list_response = client.get("/api/v1/users/", headers=headers)
    assert list_response.status_code == 200
    listed_emails = {item["email"] for item in list_response.json()["items"]}
    assert "nuevo.crud@elalto.gob.bo" in listed_emails

    delete_response = client.delete(f"/api/v1/users/{user_id}", headers=headers)
    assert delete_response.status_code == 200

    get_response = client.get(f"/api/v1/users/{user_id}", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["is_active"] is False
