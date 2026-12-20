"""
Pruebas de Integración del Servicio de IAM — GAMEA Social Monitor
Valida BR-IAM-001 a BR-IAM-010 con base de datos asíncrona en memoria
"""


import pytest
import pytest_asyncio
from database import Base
from modules.iam.models import Role, User
from modules.iam.schemas import UserCreate, UserUpdate
from modules.iam.seed import (
    CONSTITUTIONAL_ROLES,
    LEGACY_ROLE_MIGRATIONS,
    ROLE_DEFAULT_PERMISSIONS,
    seed_roles_and_permissions,
)
from modules.iam.service import IAMService
from modules.shared.enums import UserRole
from modules.shared.exceptions import AuthenticationException, ValidationException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def async_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with async_session() as session:
        # Sembrar roles constitucionales
        await seed_roles_and_permissions(session)
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_create_user_and_authenticate_success(async_db):
    """Crea un usuario y verifica inicio de sesión exitoso."""
    user_in = UserCreate(
        email="analista@elalto.gob.bo",
        full_name="Carlos Mamani",
        password="Password1234!#ElAlto",
        role_names=[UserRole.ANALYST.value],
    )
    user = await IAMService.create_user(async_db, user_in)
    assert user.id is not None
    assert user.email == "analista@elalto.gob.bo"
    assert len(user.roles) == 1
    assert user.roles[0].name == UserRole.ANALYST.value

    # Autenticar
    tokens = await IAMService.authenticate_user(
        db=async_db,
        email="analista@elalto.gob.bo",
        password="Password1234!#ElAlto",
    )
    assert tokens.access_token is not None
    assert tokens.refresh_token is not None
    assert tokens.user.email == "analista@elalto.gob.bo"


@pytest.mark.asyncio
async def test_account_lockout_after_five_failed_attempts(async_db):
    """
    BR-IAM-002: Tras 5 intentos fallidos consecutivos, la cuenta DEBE bloquearse
    por 15 minutos.
    """
    user_in = UserCreate(
        email="operador@elalto.gob.bo",
        full_name="Maria Condori",
        password="PasswordSegura2026!#",
        role_names=[UserRole.ANALYST.value],
    )
    await IAMService.create_user(async_db, user_in)

    # 4 intentos fallidos: lanza AuthenticationException pero no bloquea aún
    for _ in range(4):
        with pytest.raises(AuthenticationException):
            await IAMService.authenticate_user(
                db=async_db,
                email="operador@elalto.gob.bo",
                password="WrongPassword999!",
            )

    user = await IAMService.get_user_by_email(async_db, "operador@elalto.gob.bo")
    assert user.failed_login_attempts == 4
    assert user.is_locked() is False

    # 5to intento fallido: alcanza el umbral constitucional y bloquea la cuenta
    with pytest.raises(AuthenticationException):
        await IAMService.authenticate_user(
            db=async_db,
            email="operador@elalto.gob.bo",
            password="WrongPassword999!",
        )

    user = await IAMService.get_user_by_email(async_db, "operador@elalto.gob.bo")
    assert user.failed_login_attempts == 5
    assert user.locked_until is not None
    assert user.is_locked() is True

    # 6to intento (incluso con contraseña correcta): bloqueado
    with pytest.raises(AuthenticationException) as excinfo:
        await IAMService.authenticate_user(
            db=async_db,
            email="operador@elalto.gob.bo",
            password="PasswordSegura2026!#",
        )
    assert "bloqueada" in str(excinfo.value).lower()


@pytest.mark.asyncio
async def test_deactivate_user_soft_delete(async_db):
    """
    BR-IAM-009: Los usuarios no se eliminan físicamente sino que se desactivan.
    """
    admin_in = UserCreate(
        email="superadmin@elalto.gob.bo",
        full_name="Admin General",
        password="SuperAdmin2026!#ElAlto",
        role_names=[UserRole.SUPER_ADMIN.value],
    )
    admin = await IAMService.create_user(async_db, admin_in)

    target_in = UserCreate(
        email="desactivar@elalto.gob.bo",
        full_name="Usuario Temporal",
        password="TempPassword123!#",
        role_names=[UserRole.DIRECTOR.value],
    )
    target = await IAMService.create_user(async_db, target_in, current_user=admin)

    # Desactivar
    deactivated = await IAMService.deactivate_user(async_db, target.id, current_user=admin)
    assert deactivated.is_active is False

    # Intentar autenticar cuenta inactiva
    with pytest.raises(AuthenticationException) as excinfo:
        await IAMService.authenticate_user(
            async_db,
            "desactivar@elalto.gob.bo",
            "TempPassword123!#",
        )
    assert "inactiva" in str(excinfo.value).lower()


@pytest.mark.asyncio
async def test_seeded_catalog_has_exactly_four_roles_with_explanations(async_db):
    """El catálogo sembrado contiene solo los 4 roles constitucionales con descripciones explicativas."""
    roles = (await async_db.execute(select(Role))).scalars().all()
    expected_names = {role.value for role in UserRole}

    assert {role.name for role in roles} == expected_names
    assert len(CONSTITUTIONAL_ROLES) == 4
    assert {role["name"] for role in CONSTITUTIONAL_ROLES} == expected_names
    assert LEGACY_ROLE_MIGRATIONS == {
        "MAE": UserRole.DIRECTOR.value,
        "OPERATOR": UserRole.ANALYST.value,
        "AUDITOR": UserRole.DIRECTOR.value,
        "VIEWER": UserRole.DIRECTOR.value,
    }
    for role in roles:
        assert len(role.description) >= 80


@pytest.mark.asyncio
async def test_director_seeded_permissions_are_read_only_with_audit(async_db):
    """DIRECTOR conserva lectura/auditoría pero no capacidades de escritura o administración."""
    stmt = select(Role).where(Role.name == UserRole.DIRECTOR.value)
    director = (await async_db.execute(stmt)).scalar_one()
    codes = {perm.code for perm in director.permissions}

    assert codes == set(ROLE_DEFAULT_PERMISSIONS[UserRole.DIRECTOR.value])
    assert {
        "dashboard:view_executive",
        "dashboard:view_operational",
        "reports:generate",
        "publications:read",
        "employees:read",
        "audit:read",
        "audit:export",
    } <= codes

    forbidden = {
        "users:read",
        "users:create",
        "users:update",
        "users:deactivate",
        "users:assign_roles",
        "employees:manage",
        "employees:import",
        "campaigns:manage",
        "publications:manage",
        "verifications:execute",
        "system:configure",
    }
    assert codes.isdisjoint(forbidden)


@pytest.mark.asyncio
async def test_legacy_roles_are_remapped_to_director_and_analyst(async_db):
    """Al re-sembrar, AUDITOR/VIEWER/MAE pasan a DIRECTOR, OPERATOR a ANALYST y los roles legados se eliminan."""
    director_role = (
        await async_db.execute(select(Role).where(Role.name == UserRole.DIRECTOR.value))
    ).scalar_one_or_none()
    if not director_role:
        director_role = Role(
            name=UserRole.DIRECTOR.value,
            description="DIRECTOR previo",
            is_system=True,
        )
        async_db.add(director_role)
    legacy_roles = {"DIRECTOR": director_role}
    for legacy_name in ("AUDITOR", "VIEWER", "MAE", "OPERATOR"):
        legacy_role = Role(
            name=legacy_name,
            description=f"Rol legado {legacy_name}",
            is_system=False,
        )
        async_db.add(legacy_role)
        legacy_roles[legacy_name] = legacy_role
    await async_db.flush()

    users: dict[str, User] = {}
    for idx, legacy_name in enumerate(("AUDITOR", "VIEWER", "MAE", "OPERATOR")):
        user = User(
            email=f"legado{idx}@elalto.gob.bo",
            full_name=f"Usuario Legado {idx}",
            password_hash="hash",
            is_active=True,
            roles=[legacy_roles[legacy_name]],
        )
        async_db.add(user)
        users[legacy_name] = user

    # Usuario con rol legado y DIRECTOR ya presente: no debe duplicar la relación
    duplicate_user = User(
        email="legado-duplicado@elalto.gob.bo",
        full_name="Usuario Legado Duplicado",
        password_hash="hash",
        is_active=True,
        roles=[legacy_roles["AUDITOR"], director_role],
    )
    async_db.add(duplicate_user)
    await async_db.commit()
    user_ids = {legacy_name: user.id for legacy_name, user in users.items()}
    duplicate_user_id = duplicate_user.id

    await seed_roles_and_permissions(async_db)

    async_db.expire_all()
    role_names = sorted((await async_db.execute(select(Role.name))).scalars().all())
    assert role_names == sorted(role.value for role in UserRole)

    expected = {
        "AUDITOR": UserRole.DIRECTOR.value,
        "VIEWER": UserRole.DIRECTOR.value,
        "MAE": UserRole.DIRECTOR.value,
        "OPERATOR": UserRole.ANALYST.value,
    }
    for legacy_name, user_id in user_ids.items():
        refreshed = await IAMService.get_user_by_id(async_db, user_id)
        assert [r.name for r in refreshed.roles] == [expected[legacy_name]]

    refreshed_duplicate = await IAMService.get_user_by_id(async_db, duplicate_user_id)
    assert [r.name for r in refreshed_duplicate.roles] == [UserRole.DIRECTOR.value]


@pytest.mark.asyncio
async def test_resolve_roles_rejects_empty_and_unknown_and_dedupes(async_db):
    """_resolve_roles normaliza espacios/duplicados y rechaza listas vacías o roles inexistentes."""
    with pytest.raises(ValidationException) as exc_empty:
        await IAMService._resolve_roles(async_db, [])
    assert "al menos un rol" in str(exc_empty.value).lower()

    with pytest.raises(ValidationException) as exc_unknown:
        await IAMService._resolve_roles(async_db, ["AUDITOR"])
    message = str(exc_unknown.value)
    assert "AUDITOR" in message
    for valid_role in (
        "SUPER_ADMIN",
        "DIRECTOR",
        "COMMUNICATIONS_LEAD",
        "ANALYST",
    ):
        assert valid_role in message

    resolved = await IAMService._resolve_roles(
        async_db, [" ANALYST ", "ANALYST", "DIRECTOR", "  "]
    )
    assert [role.name for role in resolved] == [UserRole.ANALYST.value, UserRole.DIRECTOR.value]


def test_user_schemas_default_role_and_reject_short_password():
    """UserCreate asigna ANALYST por defecto y ambos esquemas exigen mínimo 12 caracteres."""
    user_in = UserCreate(
        email="default@elalto.gob.bo",
        full_name="Usuario Por Defecto",
        password="Password1234!#",
    )
    assert user_in.role_names == [UserRole.ANALYST.value]

    with pytest.raises(ValidationError):
        UserCreate(
            email="corta@elalto.gob.bo",
            full_name="Clave Corta",
            password="Short1!#",
        )
    with pytest.raises(ValidationError):
        UserUpdate(password="Short1!#")


@pytest.mark.asyncio
async def test_create_and_update_user_reject_unknown_roles_and_weak_password(async_db):
    """CRUD de usuarios rechaza roles desconocidos/vacíos y contraseñas débiles, y deduplica roles válidos."""
    admin = await IAMService.create_user(
        async_db,
        UserCreate(
            email="admin.crud@elalto.gob.bo",
            full_name="Admin CRUD",
            password="SuperAdmin2026!#ElAlto",
            role_names=[UserRole.SUPER_ADMIN.value],
        ),
    )

    with pytest.raises(ValidationException) as exc_unknown_create:
        await IAMService.create_user(
            async_db,
            UserCreate(
                email="rol.malo@elalto.gob.bo",
                full_name="Rol Malo",
                password="Password1234!#",
                role_names=["AUDITOR"],
            ),
        )
    assert "SUPER_ADMIN, DIRECTOR, COMMUNICATIONS_LEAD, ANALYST" in str(exc_unknown_create.value)

    with pytest.raises(ValidationException) as exc_empty_create:
        await IAMService.create_user(
            async_db,
            UserCreate(
                email="rol.vacio@elalto.gob.bo",
                full_name="Rol Vacio",
                password="Password1234!#",
                role_names=[],
            ),
        )
    assert "al menos un rol" in str(exc_empty_create.value).lower()

    with pytest.raises(ValidationException):
        await IAMService.create_user(
            async_db,
            UserCreate(
                email="clave.debil@elalto.gob.bo",
                full_name="Clave Debil",
                password="debil1234567",
                role_names=[UserRole.ANALYST.value],
            ),
        )

    target = await IAMService.create_user(
        async_db,
        UserCreate(
            email="objetivo.crud@elalto.gob.bo",
            full_name="Usuario Objetivo",
            password="Password1234!#",
            role_names=[UserRole.ANALYST.value],
        ),
        current_user=admin,
    )

    with pytest.raises(ValidationException):
        await IAMService.update_user(
            async_db,
            target.id,
            UserUpdate(role_names=["VIEWER"]),
            current_user=admin,
        )

    with pytest.raises(ValidationException):
        await IAMService.update_user(
            async_db,
            target.id,
            UserUpdate(password="debil1234567"),
            current_user=admin,
        )

    updated = await IAMService.update_user(
        async_db,
        target.id,
        UserUpdate(role_names=["DIRECTOR", "DIRECTOR"]),
        current_user=admin,
    )
    assert [r.name for r in updated.roles] == [UserRole.DIRECTOR.value]

    refreshed = await IAMService.get_user_by_id(async_db, target.id)
    assert [r.name for r in refreshed.roles] == [UserRole.DIRECTOR.value]
