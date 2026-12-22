#!/usr/bin/env python
"""
Alinea las dependencias de la base de datos con el organigrama oficial (backend/data/organigrama.json).

- Une las dependencias duplicadas ("Prensa" y "Unidad De Prensa") en una sola, con su nombre oficial.
- Cuelga cada unidad de su dirección y cada dirección de su secretaría; registra las que faltan.
- No borra filas ni personas: los duplicados quedan INACTIVE y cada traslado se anota en el historial.
- Lo que no figura en el organigrama y tiene personal no se toca, salvo que se indique su destino con --mover.
- Idempotente y en una sola transacción. Sin --aplicar solo muestra lo que haría.

Uso:
  python scripts/sync_organigrama.py
  python scripts/sync_organigrama.py --mover "Post Producción=Unidad de Prensa" --aplicar
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_excel_interactions import configure_backend_environment  # noqa: E402

# Direcciones que cambiaron de nombre respecto del catálogo anterior
RENAMED_DIRECTIONS = {"direccion de cultura escuela municipal de artes": "Dirección de Cultura"}


async def sync(db: Any, moves: dict[str, str], *, apply: bool) -> int:
    from core.audit.service import record_audit_event
    from modules.employees.models import Employee, EmployeeHistory, OrganizationalUnit
    from modules.iam.models import User
    from modules.shared.enums import AuditAction
    from modules.shared.organigrama import (
        ORGANIGRAMA_HIERARCHY,
        name_key,
        official_direction,
        official_placement,
        secretaria_of,
    )
    from sqlalchemy import select

    units = {u.id: u for u in (await db.execute(select(OrganizationalUnit))).scalars()}
    employees = list((await db.execute(select(Employee))).scalars())
    staff: dict[uuid.UUID, list[Any]] = defaultdict(list)
    for emp in employees:
        if emp.organizational_unit_id:
            staff[emp.organizational_unit_id].append(emp)
    children = Counter(u.parent_id for u in units.values() if u.parent_id)
    active = [u for u in units.values() if u.status == "ACTIVE"]
    active_before = len(active)

    # Un puesto del organigrama es (dirección, unidad); la unidad vacía es la propia dirección o secretaría
    slots: list[tuple[str, str]] = []
    for sec in ORGANIGRAMA_HIERARCHY:
        slots.append((sec["secretaria"], ""))
        for direction, names in sec["direcciones"].items():
            if direction != sec["secretaria"]:
                slots.append((direction, ""))
            slots += [(direction, name) for name in names]
    valid = set(slots)

    def slot_of(unit: Any) -> tuple[str, str] | None:
        parent = units.get(unit.parent_id)
        parent_name = RENAMED_DIRECTIONS.get(name_key(parent.name), parent.name) if parent else ""
        name = RENAMED_DIRECTIONS.get(name_key(unit.name), unit.name)
        moved_to = moves.get(name_key(unit.name))
        if moved_to:
            direction = official_direction(moved_to)
            slot = (direction, "") if direction else official_placement(parent_name, moved_to)
        elif not parent and official_direction(name):
            slot = (official_direction(name) or "", "")
        else:
            slot = official_placement(parent_name, name)
        return slot if slot in valid else None

    grouped: dict[tuple[str, str], list[Any]] = defaultdict(list)
    outside: list[Any] = []
    for unit in active:
        slot = slot_of(unit)
        if slot:
            grouped[slot].append(unit)
        else:
            outside.append(unit)

    correlation = f"organigrama-{uuid.uuid4().hex[:12]}"
    kept: dict[tuple[str, str], Any] = {}
    created = renamed = relocated = moved = 0
    merged: list[Any] = []

    for direction, name in slots:
        rows = sorted(
            grouped.get((direction, name), []),
            key=lambda u: (name_key(u.name) != name_key(name or direction), -len(staff[u.id]), -children[u.id], u.created_at),
        )
        official_name = name or direction
        secretaria = secretaria_of(direction)
        if name:
            parent = kept[(direction, "")]
        else:
            parent = kept[(secretaria, "")] if secretaria and secretaria != direction else None
        if rows:
            unit = rows[0]
            if unit.name != official_name:
                renamed += 1
                unit.name = official_name
            if unit.parent_id != (parent.id if parent else None):
                old = units.get(unit.parent_id)
                relocated += 1
                if old and name and name_key(old.name) != name_key(direction):
                    print(f"  cambia de lugar: {official_name}  |  {old.name} -> {direction}")
                unit.parent_id = parent.id if parent else None
        else:
            created += 1
            code = "".join(c for c in name_key(official_name).upper() if c.isalnum())[:8]
            unit = OrganizationalUnit(
                id=uuid.uuid4(), name=official_name, status="ACTIVE",
                code=f"{code}-{uuid.uuid4().hex[:6].upper()}", parent_id=parent.id if parent else None,
            )
            db.add(unit)
        kept[(direction, name)] = unit
        await db.flush()
        for duplicate in rows[1:]:
            merged.append(duplicate)
            print(f"  se une: {duplicate.name} ({len(staff[duplicate.id])} personas) -> {official_name}")
            for emp in staff[duplicate.id]:
                moved += 1
                emp.organizational_unit_id = unit.id
                db.add(EmployeeHistory(
                    employee_id=emp.employee_id,
                    previous_organizational_unit_id=duplicate.id, new_organizational_unit_id=unit.id,
                    previous_position_id=emp.position_id, new_position_id=emp.position_id,
                    previous_status=emp.status, new_status=emp.status,
                    change_reason=f"Unificación según organigrama oficial (D.M. N° 200): {duplicate.name} -> {official_name}",
                    recorded_by_user_id="SYNC_ORGANIGRAMA", correlation_id=correlation,
                ))
            duplicate.status = "INACTIVE"

    pending = []
    for unit in outside:
        if staff[unit.id]:
            pending.append(unit)
            parent = units.get(unit.parent_id)
            home = kept.get((official_direction(parent.name) or "", "")) if parent else None
            if home:
                unit.parent_id = home.id
        else:
            merged.append(unit)
            print(f"  se desactiva (sin personal y fuera del organigrama): {unit.name}")
            unit.status = "INACTIVE"
    await db.flush()

    place = {u.id: slot[0] for slot, u in kept.items()}
    directions_fixed = 0
    for emp in employees:
        official = place.get(emp.organizational_unit_id) or official_placement(emp.direction_name, None)[0]
        if official and emp.direction_name != official:
            directions_fixed += 1
            emp.direction_name = official

    summary = {
        "vigentes_antes": active_before, "vigentes_despues": len(kept) + len(pending),
        "creadas": created, "renombradas": renamed, "reubicadas": relocated,
        "desactivadas": len(merged), "personas_trasladadas": moved, "direcciones_corregidas": directions_fixed,
    }
    if any((created, renamed, relocated, merged, moved, directions_fixed)):
        await record_audit_event(
            db=db, action=AuditAction.UPDATE, entity_name="OrganizationalUnit",
            entity_id=correlation, user_id="SYNC_ORGANIGRAMA", new_state=summary, correlation_id=correlation,
        )
    await db.flush()

    # Comprobaciones antes de confirmar
    rows = (await db.execute(select(
        OrganizationalUnit.id, OrganizationalUnit.name, OrganizationalUnit.parent_id, OrganizationalUnit.status
    ))).all()
    status = {r.id: r.status for r in rows}
    located = (await db.execute(select(Employee.employee_id, Employee.organizational_unit_id))).all()
    names = Counter((name_key(r.name), r.parent_id) for r in rows if r.status == "ACTIVE")
    assert len(located) == len(employees), "Cambió la cantidad de personas"
    assert all(status.get(r[1], "ACTIVE") == "ACTIVE" for r in located), "Personas en dependencias inactivas"
    assert max(names.values()) == 1, "Quedan dependencias duplicadas"
    assert all(status.get(r.parent_id, "ACTIVE") == "ACTIVE" for r in rows if r.status == "ACTIVE"), "Jerarquía rota"

    print("\nResumen:", ", ".join(f"{k}={v}" for k, v in summary.items()))
    for unit in pending:
        print(f"  PENDIENTE: '{unit.name}' no figura en el organigrama y tiene {len(staff[unit.id])} personas (usar --mover)")
    known = {name_key(name) for _, name in slots if name}
    for user in (await db.execute(select(User))).scalars():
        if user.assigned_unit and name_key(user.assigned_unit) not in known:
            print(f"  REVISAR: una cuenta tiene como unidad asignada '{user.assigned_unit}', que no es una unidad")

    if apply:
        await db.commit()
        print("Cambios guardados.")
    else:
        await db.rollback()
        print("Simulación: no se guardó nada. Use --aplicar para guardar.")
    return 0


async def run(args: argparse.Namespace) -> int:
    import main as _main  # noqa: F401  registra todos los modelos
    from database import AsyncSessionLocal, async_engine
    from modules.shared.organigrama import name_key

    moves = {}
    for item in args.mover:
        source, _, target = item.partition("=")
        if not target.strip():
            raise SystemExit(f"--mover requiere el formato 'Origen=Destino': {item}")
        moves[name_key(source)] = target.strip()
    try:
        async with AsyncSessionLocal() as db:
            return await sync(db, moves, apply=args.aplicar)
    finally:
        await async_engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alinea las dependencias con el organigrama oficial")
    parser.add_argument("--mover", action="append", default=[], metavar="ORIGEN=DESTINO")
    parser.add_argument("--aplicar", action="store_true", help="Guardar los cambios (por defecto solo simula)")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args(argv)
    configure_backend_environment(args.database_url)
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
