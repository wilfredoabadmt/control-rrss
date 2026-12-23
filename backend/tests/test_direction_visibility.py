"""
Visibilidad del padrón: quien dirige un área ve al personal de todas sus unidades, y una unidad
no pierde gente porque su nombre esté escrito de otra forma.
"""

import uuid

import pytest
import pytest_asyncio
from database import Base
from modules.employees.models import Employee, OrganizationalUnit
from modules.employees.service import EmployeeService
from modules.iam.models import User
from modules.iam.service import IAMService
from modules.monitoring.service import MonitoringHubService
from modules.shared.organigrama import is_whole_direction
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DTH = "Dirección de Talento Humano"


def _user(direction, unit, ws="UNIT"):
    return User(
        id=uuid.uuid4(), email=f"{uuid.uuid4().hex[:8]}@elalto.gob.bo", full_name="Usuario", password_hash="x",
        assigned_direction=direction, assigned_unit=unit, workspace_type=ws, roles=[],
    )


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)() as session:
        dth = OrganizationalUnit(id=uuid.uuid4(), name=DTH, code="DTH", status="ACTIVE")
        dcom = OrganizationalUnit(id=uuid.uuid4(), name="Dirección de Comunicación", code="DCOM", status="ACTIVE")
        session.add_all([dth, dcom])
        for i, (name, parent) in enumerate([
            ("Unidad De Registro", dth), ("Unidad De Planillas Y Control", dth),
            ("Unidad de Prensa", dcom), ("Prensa", dcom), ("Unidad de Imagen Corporativa", dcom),
        ]):
            unit = OrganizationalUnit(id=uuid.uuid4(), name=name, code=f"U{i}", parent_id=parent.id, status="ACTIVE")
            session.add(unit)
            session.add(Employee(
                employee_id=f"E{i}", first_name=f"N{i}", last_name="A", document_number_encrypted="x",
                document_hash=f"h{i}", organizational_unit_id=unit.id, direction_name=parent.name, status="ACTIVE",
            ))
        await session.commit()
        yield session
    await engine.dispose()


async def _seen(db, user):
    employees, total = await EmployeeService.list_employees(db, limit=100, current_user=user)
    ids = {e.employee_id for e in employees}
    assert total == len(ids)
    # Las tres comprobaciones de acceso tienen que coincidir
    everyone, _ = await EmployeeService.list_employees(db, limit=100)
    assert {e.employee_id for e in everyone if EmployeeService.is_accessible_by_user(e, user)} == ids
    assert len(await MonitoringHubService.get_audience(db, user)) == len(ids)
    return ids


@pytest.mark.asyncio
async def test_direction_written_as_unit_sees_its_whole_area(db):
    user = _user(DTH, DTH)
    assert await _seen(db, user) == set()  # el fallo original
    assert IAMService.normalize_workspace(user) is True
    assert (user.workspace_type, user.assigned_direction, user.assigned_unit) == ("DIRECTION", DTH, None)
    assert await _seen(db, user) == {"E0", "E1"}
    assert IAMService.normalize_workspace(user) is False


@pytest.mark.asyncio
async def test_unit_users_stay_in_their_unit_and_keep_name_variants(db):
    registro = _user(DTH, "Unidad de Registro")
    prensa = _user("Dirección de Comunicación", "Unidad de Prensa")
    assert not IAMService.normalize_workspace(registro)
    assert not IAMService.normalize_workspace(prensa)
    assert await _seen(db, registro) == {"E0"}
    assert await _seen(db, prensa) == {"E2", "E3"}


@pytest.mark.parametrize(("direction", "unit", "expected"), [
    (DTH, DTH, True),
    (None, DTH, True),
    (DTH, "Unidad de Registro", False),
    (DTH, None, False),
    (DTH, "Unidad inventada", False),
    (None, "Unidad inventada", False),
])
def test_is_whole_direction(direction, unit, expected):
    assert is_whole_direction(direction, unit) is expected
