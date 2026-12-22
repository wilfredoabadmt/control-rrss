"""Organigrama oficial (D.M. N° 200): coherencia de la fuente y reconocimiento de nombres."""

import re
from pathlib import Path

import pytest
from modules.employees.models import OrganizationalUnit
from modules.employees.service import EmployeeService
from modules.shared.organigrama import (
    ORGANIGRAMA_HIERARCHY,
    name_key,
    official_direction,
    resolve_org_hierarchy,
)
from sqlalchemy import select

DICOM = "Dirección de Comunicación"
DTH = "Dirección de Talento Humano"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src" / "data" / "organigrama.ts"


def test_estructura_sin_duplicados():
    directions = [d for sec in ORGANIGRAMA_HIERARCHY for d in sec["direcciones"]]
    assert len(ORGANIGRAMA_HIERARCHY) == 12
    assert len({name_key(d) for d in directions}) == len(directions)
    units = [
        name_key(u)
        for sec in ORGANIGRAMA_HIERARCHY if sec["secretaria"] != "Subalcaldías"
        for us in sec["direcciones"].values() for u in us
    ]
    assert len(set(units)) == len(units) == 120


@pytest.mark.skipif(not FRONTEND.exists(), reason="El frontend no está en la imagen del backend")
def test_frontend_coincide_con_el_json():
    text = FRONTEND.read_text(encoding="utf-8")
    block = text.split("export const ESTRUCTURA_ORGANICA_GAMEA", 1)[1].split("export const LISTA_SECRETARIAS", 1)[0]
    parsed = [
        {
            "secretaria": sec.group(1),
            "direcciones": {
                d.group(1): re.findall(r"'([^']+)'", d.group(2))
                for d in re.finditer(r"nombre: '([^']+)',\s*unidades: \[(.*?)\]", sec.group(2), re.S)
            },
        }
        for sec in re.finditer(r"\n    nombre: '([^']+)',\s*direcciones: \[(.*?)\n    \],", block, re.S)
    ]
    assert parsed == ORGANIGRAMA_HIERARCHY


@pytest.mark.parametrize(
    ("direction", "unit", "expected"),
    [
        (DICOM, "Prensa", ("Despacho Alcalde", DICOM, "Unidad de Prensa")),
        ("Dicom", "Comunicacion Digital", ("Despacho Alcalde", DICOM, "Unidad de Comunicación Digital")),
        ("DIRECCIÓN DE COMUNICACIÓN", "Imagen Corporativo", ("Despacho Alcalde", DICOM, "Unidad de Imagen Corporativa")),
        (DICOM, "Post Producción", ("Despacho Alcalde", DICOM, "Post Producción")),
        (DTH, "Unidad De Asesoría Legal Dth", ("Secretaría Municipal de Administración y Finanzas", DTH, "Unidad de Asesoría Legal DTH")),
        ("Unidad de Asesoría Legal DTH", "Unidad de Asesoría Legal DTH", ("Secretaría Municipal de Administración y Finanzas", DTH, "Unidad de Asesoría Legal DTH")),
        ("Unidad de Comunicación Digital", None, ("Despacho Alcalde", DICOM, "Unidad de Comunicación Digital")),
        ("Dirección de Ferias y Mercados", "", ("Secretaría Municipal de Seguridad Ciudadana", "Dirección de Ferias y Mercados", "Sin Unidad Asignada")),
        ("Subalcaldía Distrito Municipal 12", "Asesoría Jurídica", ("Subalcaldías", "Subalcaldía Distrito Municipal 12", "Asesoría Jurídica")),
        ("Sub Alcaldía Distrito Municipal - 3", None, ("Subalcaldías", "Subalcaldía Distrito Municipal 3", "Sin Unidad Asignada")),
        ("Secretaría Municipal de Movilidad Urbana", "Unidad de Planificación de la Movilidad Urbana Sostenible", ("Secretaría Municipal de Movilidad Urbana", "Secretaría Municipal de Movilidad Urbana", "Unidad de Planificación de la Movilidad Urbana Sostenible")),
        ("Oficina X", "Área Y", ("Otras Dependencias", "Oficina X", "Área Y")),
        (None, None, ("Otras Dependencias", "Otras Direcciones", "Sin Unidad Asignada")),
    ],
)
def test_resolucion_de_nombres(direction, unit, expected):
    assert resolve_org_hierarchy(direction, unit) == expected


def test_toda_la_estructura_se_resuelve_a_si_misma():
    for sec in ORGANIGRAMA_HIERARCHY:
        for direction, units in sec["direcciones"].items():
            assert official_direction(direction) == direction
            for unit in units:
                assert resolve_org_hierarchy(direction, unit) == (sec["secretaria"], direction, unit)


@pytest.mark.asyncio
async def test_no_se_crean_unidades_duplicadas(async_db):
    first = await EmployeeService._resolve_or_create_unit(async_db, "Unidad de Prensa", DICOM)
    for variant in ("Prensa", "UNIDAD DE PRENSA", "Unidad De Prensa"):
        assert (await EmployeeService._resolve_or_create_unit(async_db, variant, "Dicom")).id == first.id
    direction = await EmployeeService._resolve_or_create_unit(async_db, DICOM, DICOM)
    assert direction.id == first.parent_id
    assert direction.parent_id != direction.id

    # Las unidades homónimas de dos subalcaldías son dependencias distintas
    one = await EmployeeService._resolve_or_create_unit(async_db, "Asesoría Jurídica", "Subalcaldía Distrito Municipal 1")
    two = await EmployeeService._resolve_or_create_unit(async_db, "Asesoría Jurídica", "Subalcaldía Distrito Municipal 2")
    assert one.id != two.id
    assert one.parent_id != two.parent_id

    names = [name_key(n) for n in (await async_db.execute(select(OrganizationalUnit.name))).scalars()]
    assert names.count("unidad de prensa") == 1
    assert names.count("direccion de comunicacion") == 1
