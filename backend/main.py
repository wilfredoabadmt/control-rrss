"""
GAMEA Social Monitor — API Principal FastAPI
Plataforma Institucional de Monitoreo y Analítica de Redes Sociales
Gobierno Autónomo Municipal de El Alto
"""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any, cast

import redis.asyncio as aioredis
import structlog
from config import settings
from core.logging_config import (
    correlation_id_ctx,
    get_correlation_id,
    setup_logging,
)
from database import AsyncSessionLocal
from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

# Directorio de frontend estático (dist / static)
STATIC_DIR = Path(__file__).resolve().parent / "static"
if not (STATIC_DIR / "index.html").exists():
    STATIC_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida de la aplicación: inicialización y finalización."""
    setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
    logger.info(
        "app_startup",
        project=settings.PROJECT_NAME,
        environment=settings.ENVIRONMENT,
        debug=settings.DEBUG,
    )

    # Auto-sembrado seguro de roles, plataformas y superadmin inicial
    try:
        from core.audit.service import record_audit_event
        from core.security.password import hash_password
        from database import AsyncSessionLocal, Base, activate_sqlite_fallback, async_engine
        import core.audit.models  # noqa: F401
        import modules.iam.models  # noqa: F401
        import modules.employees.models  # noqa: F401
        import modules.social_accounts.models  # noqa: F401
        import modules.publications.models  # noqa: F401
        import modules.interactions.models  # noqa: F401
        import modules.verification.models  # noqa: F401
        import modules.reporting.models  # noqa: F401
        import modules.monitoring.models  # noqa: F401
        from modules.iam.models import Role, User
        from modules.iam.seed import seed_roles_and_permissions
        from modules.iam.service import IAMService
        from modules.shared.enums import AuditAction, UserRole
        from modules.social_accounts.seed import seed_social_platforms
        from sqlalchemy import select, text
        from sqlalchemy.orm import selectinload

        # Comprobar si PostgreSQL responde. Sin PostgreSQL NO hay persistencia:
        # solo se permite el fallback si está habilitado explícitamente (ALLOW_SQLITE_FALLBACK).
        try:
            async with async_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            logger.info("database_connected_successfully", dialect=async_engine.dialect.name)
        except Exception as conn_err:
            if settings.ALLOW_SQLITE_FALLBACK:
                logger.warning(
                    "postgres_connection_failed_using_sqlite_fallback_explicit",
                    error=str(conn_err),
                )
                async_engine = activate_sqlite_fallback()
            else:
                logger.critical(
                    "postgres_unavailable_data_will_not_be_persisted",
                    error=str(conn_err),
                    hint="Levante PostgreSQL o defina ALLOW_SQLITE_FALLBACK=true solo para emergencias.",
                )

        # Inicialización y validaciones de esquema en segundo plano
        # para que Uvicorn arranque de inmediato (<0.1s) y responda al healthcheck sin bloqueos
        async def _background_init():
            try:
                async with async_engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
            except Exception as e_schema:
                logger.error("schema_create_failed", error=str(e_schema))

            # Migraciones idempotentes de esquema para tablas existentes en PostgreSQL / SQLite
            try:
                async with async_engine.begin() as conn:
                    is_pg = "postgresql" in async_engine.dialect.name
                    if is_pg:
                        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS assigned_direction VARCHAR(200);"))
                        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS assigned_unit VARCHAR(200);"))
                        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS workspace_type VARCHAR(30) DEFAULT 'UNIT';"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'GLOBAL' WHERE lower(email) = 'admin@elalto.gob.bo';"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'DIRECTION' WHERE workspace_type IS NULL AND assigned_direction IS NOT NULL AND assigned_unit IS NULL;"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'UNIT' WHERE assigned_unit IS NOT NULL;"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'AUTONOMOUS' WHERE lower(email) NOT IN ('admin@elalto.gob.bo') AND (workspace_type IS NULL OR (assigned_direction IS NULL AND assigned_unit IS NULL));"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'GLOBAL' WHERE assigned_unit IS NULL AND assigned_direction IS NULL AND id IN (SELECT ur.user_id FROM user_roles ur JOIN roles r ON ur.role_id = r.id WHERE r.name IN ('SUPER_ADMIN', 'DIRECTOR'));"))
                        await conn.execute(text("UPDATE users SET workspace_type = 'UNIT' WHERE assigned_unit IS NOT NULL;"))
                        await conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS created_by_user_id UUID;"))
                        await conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS direction_name VARCHAR(200);"))
                        await conn.execute(text("UPDATE employees SET direction_name = 'Dirección de Comunicación' WHERE lower(direction_name) IN ('dicom', 'dircom', 'comunicacion', 'comunicación');"))
                        await conn.execute(text("UPDATE organizational_units SET name = 'Dirección de Comunicación' WHERE lower(name) IN ('dicom', 'dircom');"))
                        await conn.execute(text("UPDATE organizational_units SET name = 'Despacho Alcalde' WHERE lower(name) = 'despacho alcaldesa';"))
                        await conn.execute(text("UPDATE organizational_units SET name = replace(name, 'Alcaldesa', 'Alcalde') WHERE name LIKE '%Alcaldesa%';"))
                        await conn.execute(text("UPDATE organizational_units SET name = replace(name, 'alcaldesa', 'alcalde') WHERE name LIKE '%alcaldesa%';"))
                        await conn.execute(text("UPDATE organizational_units SET parent_id = (SELECT id FROM organizational_units WHERE lower(name) = 'despacho alcalde' LIMIT 1) WHERE lower(name) = 'unidad de relaciones públicas y protocolo' AND (SELECT count(*) FROM organizational_units WHERE lower(name) = 'despacho alcalde') > 0;"))
                        # Métricas agregadas de Meta en publications (create_all no agrega columnas a tablas existentes)
                        await conn.execute(text("ALTER TABLE publications ADD COLUMN IF NOT EXISTS meta_reactions_total INTEGER NOT NULL DEFAULT 0;"))
                        await conn.execute(text("ALTER TABLE publications ADD COLUMN IF NOT EXISTS meta_reactions_by_type JSON NOT NULL DEFAULT '{}';"))
                        await conn.execute(text("ALTER TABLE publications ADD COLUMN IF NOT EXISTS meta_comments_total INTEGER NOT NULL DEFAULT 0;"))
                        await conn.execute(text("ALTER TABLE publications ADD COLUMN IF NOT EXISTS meta_metrics_synced_at TIMESTAMPTZ;"))
                        await conn.execute(text("ALTER TABLE publications ADD COLUMN IF NOT EXISTS last_sync_at TIMESTAMPTZ;"))
                        await conn.execute(text("ALTER TABLE interactions ALTER COLUMN external_author_name TYPE TEXT;"))
                        await conn.execute(text("ALTER TABLE interactions ALTER COLUMN raw_payload_ref TYPE TEXT;"))
                        await conn.execute(text("ALTER TABLE interactions ALTER COLUMN content_text TYPE TEXT;"))
                        # Índices de aceleración para filtrado jerárquico por Secretaría / Dirección y consultas de matriz
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_org_units_parent_id ON organizational_units(parent_id);"))
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_org_units_name ON organizational_units(name);"))
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_employees_org_unit_status ON employees(organizational_unit_id, status);"))
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_interactions_pub_type ON interactions(publication_id, interaction_type);"))
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_verifications_emp_status ON verifications(employee_id, verification_status);"))
                        # Varias cuentas de una misma red por funcionario (ver migración 0011)
                        await conn.execute(text("ALTER TABLE social_accounts DROP CONSTRAINT IF EXISTS uq_employee_platform_account;"))
                        await conn.execute(text("ALTER TABLE interactions ADD COLUMN IF NOT EXISTS social_account_id UUID REFERENCES social_accounts(id) ON DELETE SET NULL;"))
                        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_interactions_social_account_id ON interactions(social_account_id);"))
                    else:
                        for _sql_col in (
                            "ALTER TABLE users ADD COLUMN assigned_direction VARCHAR(200)",
                            "ALTER TABLE users ADD COLUMN assigned_unit VARCHAR(200)",
                            "ALTER TABLE users ADD COLUMN workspace_type VARCHAR(30) DEFAULT 'UNIT'",
                            "ALTER TABLE employees ADD COLUMN created_by_user_id UUID",
                            "ALTER TABLE employees ADD COLUMN direction_name VARCHAR(200)",
                            "ALTER TABLE publications ADD COLUMN meta_reactions_total INTEGER NOT NULL DEFAULT 0",
                            "ALTER TABLE publications ADD COLUMN meta_reactions_by_type JSON NOT NULL DEFAULT '{}'",
                            "ALTER TABLE publications ADD COLUMN meta_comments_total INTEGER NOT NULL DEFAULT 0",
                            "ALTER TABLE publications ADD COLUMN meta_metrics_synced_at TIMESTAMP",
                            "CREATE INDEX IF NOT EXISTS ix_org_units_parent_id ON organizational_units(parent_id)",
                            "CREATE INDEX IF NOT EXISTS ix_org_units_name ON organizational_units(name)",
                            "CREATE INDEX IF NOT EXISTS ix_employees_org_unit_status ON employees(organizational_unit_id, status)",
                            "ALTER TABLE interactions ADD COLUMN social_account_id UUID",
                            "CREATE INDEX IF NOT EXISTS ix_interactions_social_account_id ON interactions(social_account_id)",
                        ):
                            with suppress(Exception):
                                await conn.execute(text(_sql_col))
            except Exception as e_mig:
                logger.warning("schema_migration_step_warning", error=str(e_mig))

            async with AsyncSessionLocal() as session:
                await seed_roles_and_permissions(session)
                await seed_social_platforms(session)

                admin_email = "admin@elalto.gob.bo"
                stmt = select(User).where(User.email == admin_email).options(selectinload(User.roles))
                res = await session.execute(stmt)
                existing_admin = res.scalar_one_or_none()
                if not existing_admin:
                    stmt_role = select(Role).where(Role.name == UserRole.SUPER_ADMIN.value)
                    role_res = await session.execute(stmt_role)
                    superadmin_role = role_res.scalar_one_or_none()
                    admin_user = User(
                        email=admin_email,
                        full_name="Administrador del Sistema GAMEA",
                        password_hash=hash_password("AdminGamea2026!"),
                        is_active=True,
                        workspace_type="GLOBAL",
                        roles=[superadmin_role] if superadmin_role else [],
                    )
                    session.add(admin_user)
                    await session.commit()
                    logger.info("superadmin_seeded_successfully", email=admin_email)
                elif existing_admin.workspace_type != "GLOBAL":
                    existing_admin.workspace_type = "GLOBAL"
                    await session.commit()

                # Cuentas con su dirección escrita en el lugar de la unidad: no veían a nadie del padrón
                stmt_units = select(User).where(User.assigned_unit.is_not(None)).options(selectinload(User.roles))
                fixed_users = [u for u in (await session.execute(stmt_units)).scalars().all() if IAMService.normalize_workspace(u)]
                if fixed_users:
                    for u in fixed_users:
                        await record_audit_event(
                            db=session,
                            action=AuditAction.UPDATE,
                            entity_name="User",
                            entity_id=str(u.id),
                            user_id="SYSTEM",
                            new_state={
                                "assigned_direction": u.assigned_direction,
                                "assigned_unit": None,
                                "workspace_type": u.workspace_type,
                            },
                        )
                    await session.commit()
                    logger.info("user_workspaces_normalized", count=len(fixed_users))

                # Limpieza de publicaciones sintéticas heredadas para garantizar datos reales (Principio V)
                try:
                    check_stmt = text("SELECT id FROM publications WHERE external_post_id LIKE 'post_fb_gamea_%' OR external_post_id LIKE 'video_tt_gamea_%' LIMIT 1")
                    has_legacy = (await session.execute(check_stmt)).scalar_one_or_none()
                    if has_legacy:
                        await session.execute(
                            text("DELETE FROM interactions WHERE publication_id IN (SELECT id FROM publications WHERE external_post_id LIKE 'post_fb_gamea_%' OR external_post_id LIKE 'video_tt_gamea_%' OR external_post_id LIKE 'post_fb_elalto_%' OR external_post_id LIKE 'video_tt_elalto_%')")
                        )
                        await session.execute(
                            text("DELETE FROM publications WHERE external_post_id LIKE 'post_fb_gamea_%' OR external_post_id LIKE 'video_tt_gamea_%' OR external_post_id LIKE 'post_fb_elalto_%' OR external_post_id LIKE 'video_tt_elalto_%'")
                        )
                        await session.commit()
                except Exception as e_clean:
                    logger.warning("legacy_publications_cleanup_skipped", error=str(e_clean))

                # Sincronización de conectores oficiales con variables de entorno reales
                try:
                    from core.security.encryption import encrypt_field
                    from modules.monitoring.models import SocialConnectorConfig
                    stmt_cfg = select(SocialConnectorConfig)
                    existing_cfgs = list((await session.execute(stmt_cfg)).scalars().all())
                    for cfg in existing_cfgs:
                        if cfg.platform_name == "FACEBOOK":
                            if settings.FACEBOOK_PAGE_ID and cfg.target_account_id in ("100064567891234", ""):
                                cfg.target_account_id = settings.FACEBOOK_PAGE_ID
                            if settings.FACEBOOK_PAGE_ACCESS_TOKEN and ("mock" in (cfg.access_token_encrypted or "").lower() or not cfg.access_token_encrypted):
                                cfg.access_token_encrypted = encrypt_field(settings.FACEBOOK_PAGE_ACCESS_TOKEN)
                                cfg.last_status = "CONFIGURED"
                                cfg.status_message = "Conector oficial Meta Graph API conectado con credenciales institucionales."
                        elif cfg.platform_name == "TIKTOK":
                            if settings.TIKTOK_CLIENT_KEY and cfg.target_account_id in ("@alcaldia_elalto", ""):
                                cfg.target_account_id = settings.TIKTOK_CLIENT_KEY
                            if settings.TIKTOK_ACCESS_TOKEN and ("mock" in (cfg.access_token_encrypted or "").lower() or not cfg.access_token_encrypted):
                                cfg.access_token_encrypted = encrypt_field(settings.TIKTOK_ACCESS_TOKEN)
                                cfg.last_status = "CONFIGURED"
                                cfg.status_message = "Conector oficial TikTok conectado."
                    await session.commit()
                except Exception as e_cfg:
                    logger.warning("connector_configs_sync_skipped", error=str(e_cfg))

        # Lanzar la inicialización en background para no bloquear el inicio inmediato del servidor HTTP
        asyncio.create_task(_background_init())
    except Exception as e:
        logger.error("startup_seeding_failed", error=str(e), exc_info=True)

    yield
    logger.info("app_shutdown", project=settings.PROJECT_NAME)


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "API Institucional de Monitoreo y Analítica de Interacciones en Redes Sociales "
        "del Gobierno Autónomo Municipal de El Alto (GAMEA)."
    ),
    version="1.0.0",
    docs_url="/docs" if (settings.ENVIRONMENT != "production" or settings.ENABLE_DOCS) else None,
    redoc_url="/redoc" if (settings.ENVIRONMENT != "production" or settings.ENABLE_DOCS) else None,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

# Middleware de Cabeceras de Seguridad HTTP (Constitución §Security.2)
from core.middleware.security import SecurityHeadersMiddleware

app.add_middleware(SecurityHeadersMiddleware)

# Rate Limiting (Principio XVI)
from core.security.limiter import limiter
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    cast(Any, _rate_limit_exceeded_handler),
)

# Middleware de CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_and_logging_middleware(request: Request, call_next):
    """
    Middleware para Trazabilidad Extremo a Extremo (Principio XXII).
    Captura o genera el correlation_id y registra el ciclo de vida de la petición.
    """
    correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    token = correlation_id_ctx.set(correlation_id)

    start_time = time.perf_counter()
    logger.info(
        "http_request_start",
        method=request.method,
        path=request.url.path,
        query=str(request.query_params),
        client_host=request.client.host if request.client else None,
    )

    try:
        response: Response = await call_next(request)
        process_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
        response.headers["X-Correlation-ID"] = correlation_id

        logger.info(
            "http_request_end",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=process_time_ms,
        )
        return response
    except Exception as exc:
        process_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
        logger.error(
            "http_request_exception",
            method=request.method,
            path=request.url.path,
            duration_ms=process_time_ms,
            error=str(exc),
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "Error interno del servidor",
                "code": "INTERNAL_SERVER_ERROR",
                "correlation_id": correlation_id,
            },
            headers={"X-Correlation-ID": correlation_id},
        )
    finally:
        correlation_id_ctx.reset(token)


# -----------------------------------------------------------------------------
# Endpoints de Salud (Health Checks)
# -----------------------------------------------------------------------------

@app.get("/health", tags=["Health"])
@app.get("/health/liveness", tags=["Health"])
async def health_liveness() -> dict[str, Any]:
    """Endpoint de liveness probe para orquestación de contenedores."""
    return {
        "status": "UP",
        "service": "gamea-social-monitor",
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/health/readiness", tags=["Health"])
async def health_readiness() -> JSONResponse:
    """
    Endpoint de readiness probe: valida conectividad con Base de Datos y Redis.
    """
    checks: dict[str, Any] = {
        "database": {"status": "UNKNOWN"},
        "redis": {"status": "UNKNOWN"},
    }
    overall_healthy = True

    # 1. Comprobar Base de Datos activa
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            dialect_name = session.bind.dialect.name if session.bind else "unknown"
        checks["database"] = {"status": "HEALTHY", "dialect": dialect_name}
    except Exception as e:
        checks["database"] = {"status": "UNHEALTHY", "error": str(e)}
        overall_healthy = False

    # 2. Comprobar Redis (con degradación airosa en memoria)
    try:
        redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await redis_client.ping()
        await redis_client.aclose()
        checks["redis"] = {"status": "HEALTHY"}
    except Exception:
        checks["redis"] = {"status": "DEGRADED", "info": "Running in-memory cache/limiter"}

    http_status = status.HTTP_200_OK if overall_healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content={
            "status": "HEALTHY" if overall_healthy else "UNHEALTHY",
            "correlation_id": get_correlation_id(),
            "checks": checks,
        },
    )


@app.api_route("/", methods=["GET", "HEAD"], tags=["Root"])
async def root(request: Request) -> Any:
    """Raíz del servicio: entrega la SPA de React por defecto o JSON a clientes API explícitos."""
    accept = request.headers.get("accept", "")
    wants_json = "application/json" in accept and "text/html" not in accept
    if not wants_json and (STATIC_DIR / "index.html").exists():
        return FileResponse(
            str(STATIC_DIR / "index.html"),
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return {
        "project": settings.PROJECT_NAME,
        "version": "1.0.0",
        "docs": f"{settings.API_V1_STR}/openapi.json",
        "status": "running",
    }


@app.get("/tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt", tags=["Root"], include_in_schema=False)
async def tiktok_verification():
    """Ruta explícita para verificación de TikTok sin CSP restrictiva."""
    return FileResponse(
        str(STATIC_DIR / "tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt"),
        media_type="text/plain",
        headers={
            "Content-Security-Policy": "",
            "X-Frame-Options": "",
            "X-XSS-Protection": "0",
            "X-Content-Type-Options": "nosniff"
        }
    )


# -----------------------------------------------------------------------------
# Registro de Routers de Módulos
# -----------------------------------------------------------------------------
from core.audit.router import audit_router
from modules.employees.router import employees_router, org_units_router, positions_router
from modules.iam.router import auth_router, roles_router, users_router

# Fase 1: IAM + Auditoría
app.include_router(auth_router, prefix=f"{settings.API_V1_STR}/auth", tags=["Auth"])
app.include_router(users_router, prefix=f"{settings.API_V1_STR}/users", tags=["Users"])
app.include_router(roles_router, prefix=f"{settings.API_V1_STR}/roles", tags=["Roles"])
app.include_router(audit_router, prefix=f"{settings.API_V1_STR}/audit", tags=["Audit"])

# Fase 2: Directorio de Funcionarios y Organización
app.include_router(employees_router, prefix=f"{settings.API_V1_STR}/employees", tags=["Employees"])
app.include_router(org_units_router, prefix=f"{settings.API_V1_STR}/org-units", tags=["Organizational Units"])
app.include_router(positions_router, prefix=f"{settings.API_V1_STR}/positions", tags=["Positions"])

# Fase 3: Vinculación Social y Publicaciones
from modules.publications.router import campaigns_router, publications_router
from modules.social_accounts.router import social_accounts_router

app.include_router(social_accounts_router, prefix=f"{settings.API_V1_STR}/social-accounts", tags=["Social Accounts"])
app.include_router(publications_router, prefix=f"{settings.API_V1_STR}/publications", tags=["Publications"])
app.include_router(campaigns_router, prefix=f"{settings.API_V1_STR}/campaigns", tags=["Campaigns"])

# Fase 4: Interacciones y Verificación Epistémica
from modules.interactions.router import router as interactions_router
from modules.verification.router import router as verifications_router

app.include_router(interactions_router, prefix=settings.API_V1_STR)
app.include_router(verifications_router, prefix=settings.API_V1_STR)

# Fase 5: Adaptadores de Redes Sociales (Webhooks)
from modules.facebook_adapter.webhook import router as facebook_webhook_router

app.include_router(facebook_webhook_router, prefix=settings.API_V1_STR)

# Fase 6: Reportes y Dashboards
from modules.dashboard.router import router as dashboard_router
from modules.reporting.router import router as reporting_router

app.include_router(reporting_router, prefix=settings.API_V1_STR)
app.include_router(dashboard_router, prefix=settings.API_V1_STR)

# Fase 7: Centro de Ingesta, Monitoreo y Fiscalización de Audiencia (Facebook & TikTok)
from modules.monitoring.router import monitoring_router

app.include_router(monitoring_router, prefix=settings.API_V1_STR)

# Módulo 16: Analítica Interactiva y Métricas de Reacciones (SDD)
from modules.analytics.router import analytics_router

app.include_router(analytics_router, prefix=settings.API_V1_STR)

# Fase 8: Notificaciones y Alertas
from modules.notifications.router import router as notifications_router

app.include_router(notifications_router, prefix=settings.API_V1_STR)



# -----------------------------------------------------------------------------
# Integración y Montaje de Frontend SPA (React + Vite)
# -----------------------------------------------------------------------------
if (STATIC_DIR / "index.html").exists():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        fav = STATIC_DIR / "vite.svg"
        if fav.exists():
            return FileResponse(str(fav), media_type="image/svg+xml")
        return Response(status_code=204)

    @app.api_route(
        "/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False
    )
    async def spa_fallback(full_path: str):
        # Evitar interceptar rutas reservadas de backend
        if (
            full_path.startswith("api")
            or full_path.startswith("docs")
            or full_path.startswith("redoc")
            or full_path.startswith("health")
        ):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        potential_file = STATIC_DIR / full_path
        if potential_file.is_file():
            return FileResponse(str(potential_file))
        return FileResponse(
            str(STATIC_DIR / "index.html"),
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )







