"""
Seed de Roles y Permisos — GAMEA Social Monitor
Principio XVII: Catálogo simplificado de 4 roles del sistema
"""


from modules.iam.models import Permission, Role, role_permissions, user_roles
from modules.shared.enums import UserRole
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

CONSTITUTIONAL_ROLES = [
    {
        "name": UserRole.SUPER_ADMIN.value,
        "description": (
            "Administrador del Sistema: control total de la plataforma. Administra usuarios, roles, "
            "conectores, seguridad, configuración institucional y auditoría; supervisa todos los módulos "
            "operativos y ejecutivos sin restricción de espacio organizacional."
        ),
        "is_system": True,
    },
    {
        "name": UserRole.DIRECTOR.value,
        "description": (
            "Director / Autoridad: supervisión ejecutiva y estratégica. Consulta el tablero MAE y el "
            "operativo, genera reportes, revisa funcionarios en solo lectura y fiscaliza la auditoría "
            "inmutable (lectura y exportación); no administra usuarios ni modifica configuraciones."
        ),
        "is_system": True,
    },
    {
        "name": UserRole.COMMUNICATIONS_LEAD.value,
        "description": (
            "Responsable de Comunicación: planifica y gestiona campañas de monitoreo, cuentas oficiales "
            "y publicaciones. Consulta tableros ejecutivos y operativos, genera reportes y coordina la "
            "comunicación institucional; no administra configuración del sistema ni ejecuta verificaciones."
        ),
        "is_system": True,
    },
    {
        "name": UserRole.ANALYST.value,
        "description": (
            "Analista de Monitoreo: ejecuta la operación diaria de la plataforma. Gestiona publicaciones "
            "y objetivos, realiza verificaciones manuales, consulta funcionarios y produce reportes e "
            "información de los tableros ejecutivo y operativo; sin acceso administrativo total."
        ),
        "is_system": True,
    },
]

# Roles eliminados en la simplificación: nombre legado -> rol de destino
LEGACY_ROLE_MIGRATIONS: dict[str, str] = {
    "MAE": UserRole.DIRECTOR.value,
    "OPERATOR": UserRole.ANALYST.value,
    "AUDITOR": UserRole.DIRECTOR.value,
    "VIEWER": UserRole.DIRECTOR.value,
}

INITIAL_PERMISSIONS = [
    # Usuarios & IAM
    {"code": "users:read", "description": "Consultar usuarios del sistema"},
    {"code": "users:create", "description": "Crear nuevos usuarios"},
    {"code": "users:update", "description": "Modificar información de usuarios"},
    {"code": "users:deactivate", "description": "Desactivar usuarios (baja lógica)"},
    {"code": "users:assign_roles", "description": "Asignar roles a usuarios"},
    # Auditoría
    {"code": "audit:read", "description": "Consultar trazas y eventos de auditoría"},
    {"code": "audit:export", "description": "Exportar registros de auditoría"},
    # Funcionarios
    {"code": "employees:read", "description": "Consultar directorio de funcionarios"},
    {"code": "employees:manage", "description": "Gestionar funcionarios y vinculaciones"},
    {"code": "employees:import", "description": "Importar nómina de funcionarios"},
    # Campañas y Publicaciones
    {"code": "campaigns:manage", "description": "Crear y gestionar campañas de monitoreo"},
    {"code": "publications:read", "description": "Consultar publicaciones monitoreadas"},
    {"code": "publications:manage", "description": "Gestionar publicaciones y objetivos"},
    # Verificaciones & Analítica
    {"code": "verifications:execute", "description": "Realizar verificaciones manuales"},
    {"code": "reports:generate", "description": "Generar y descargar reportes institucionales"},
    {"code": "dashboard:view_executive", "description": "Visualizar dashboard ejecutivo consolidado"},
    {"code": "dashboard:view_operational", "description": "Visualizar dashboard operativo detallado"},
    # Configuración del Sistema
    {"code": "system:configure", "description": "Modificar parámetros del sistema y conectores"},
]

ROLE_DEFAULT_PERMISSIONS: dict[str, list[str]] = {
    UserRole.SUPER_ADMIN.value: [p["code"] for p in INITIAL_PERMISSIONS],
    UserRole.DIRECTOR.value: [
        "dashboard:view_executive",
        "dashboard:view_operational",
        "reports:generate",
        "publications:read",
        "employees:read",
        "audit:read",
        "audit:export",
    ],
    UserRole.COMMUNICATIONS_LEAD.value: [
        "campaigns:manage",
        "publications:read",
        "publications:manage",
        "dashboard:view_executive",
        "dashboard:view_operational",
        "reports:generate",
        "employees:read",
    ],
    UserRole.ANALYST.value: [
        "verifications:execute",
        "publications:read",
        "publications:manage",
        "dashboard:view_executive",
        "dashboard:view_operational",
        "reports:generate",
        "employees:read",
    ],
}


async def seed_roles_and_permissions(session: AsyncSession) -> list[Role]:
    """Crea/actualiza los roles y permisos del sistema, migra roles legados y sincroniza permisos por rol."""
    # 1. Sembrar Permisos
    db_permissions = {}
    for perm_data in INITIAL_PERMISSIONS:
        stmt = select(Permission).where(Permission.code == perm_data["code"])
        result = await session.execute(stmt)
        perm = result.scalar_one_or_none()
        if not perm:
            perm = Permission(**perm_data)
            session.add(perm)
            await session.flush()
        elif perm.description != perm_data["description"]:
            perm.description = perm_data["description"]
        db_permissions[perm.code] = perm

    # 2. Sembrar Roles Constitucionales (actualizando nombre/descripción existentes)
    seeded_roles = []
    for role_data in CONSTITUTIONAL_ROLES:
        stmt = select(Role).where(Role.name == role_data["name"])
        result = await session.execute(stmt)
        role = result.scalar_one_or_none()
        if not role:
            role = Role(**role_data)
            session.add(role)
            await session.flush()
        else:
            if role.description != role_data["description"]:
                role.description = role_data["description"]
            if role.is_system != role_data["is_system"]:
                role.is_system = role_data["is_system"]
        seeded_roles.append(role)

    roles_by_name = {role.name: role for role in seeded_roles}

    # 2.1. Migrar usuarios y eliminar roles legados (MAE -> DIRECTOR, OPERATOR -> ANALYST)
    for legacy_name, target_name in LEGACY_ROLE_MIGRATIONS.items():
        stmt = select(Role).where(Role.name == legacy_name)
        legacy_role = (await session.execute(stmt)).scalar_one_or_none()
        if not legacy_role:
            continue
        target_role = roles_by_name.get(target_name)
        if target_role:
            legacy_user_ids = list(
                (
                    await session.execute(
                        select(user_roles.c.user_id).where(user_roles.c.role_id == legacy_role.id)
                    )
                )
                .scalars()
                .all()
            )
            for user_id in legacy_user_ids:
                chk = select(user_roles.c.user_id).where(
                    user_roles.c.user_id == user_id,
                    user_roles.c.role_id == target_role.id,
                )
                if not (await session.execute(chk)).scalar_one_or_none():
                    await session.execute(
                        user_roles.insert().values(user_id=user_id, role_id=target_role.id)
                    )
        await session.execute(delete(user_roles).where(user_roles.c.role_id == legacy_role.id))
        await session.execute(
            delete(role_permissions).where(role_permissions.c.role_id == legacy_role.id)
        )
        await session.delete(legacy_role)
    await session.flush()

    # 3. Sincronizar Permisos Canónicos de cada Rol
    for role in seeded_roles:
        expected_codes = ROLE_DEFAULT_PERMISSIONS.get(role.name, [])
        expected_ids = [db_permissions[code].id for code in expected_codes if code in db_permissions]
        if expected_ids:
            await session.execute(
                delete(role_permissions).where(
                    role_permissions.c.role_id == role.id,
                    role_permissions.c.permission_id.notin_(expected_ids),
                )
            )
        for perm_id in expected_ids:
            chk = select(role_permissions.c.role_id).where(
                role_permissions.c.role_id == role.id,
                role_permissions.c.permission_id == perm_id,
            )
            if not (await session.execute(chk)).scalar_one_or_none():
                await session.execute(
                    role_permissions.insert().values(role_id=role.id, permission_id=perm_id)
                )

    await session.commit()
    return seeded_roles
