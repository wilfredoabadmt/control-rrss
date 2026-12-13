---
author: GAMEA DevSecOps
branch: main
status: done
---
# Captura Automática de Interacciones, Persistencia y Blindaje de Producción

## Intent
Implementar un sistema confiable y automático para capturar publicaciones, reacciones y comentarios en Facebook y TikTok sin interrumpir la operación en producción, corrigiendo además brechas críticas de seguridad, migración de esquema en PostgreSQL, backups de Celery e invalidación distribuida de caché para garantizar persistencia inmediata.

## Scope
- **Dentro del alcance (IN):**
  - **Seguridad y Persistencia (`backend/main.py`, `backend/modules/monitoring/router.py`, `backend/core/cache.py`):**
    - Eliminar endpoints públicos `GET /api/v1/clean-audits` y `GET /monitoring/audits/clean-manual-get`, restringiendo `DELETE /monitoring/audits/clean-manual` exclusivamente a `SUPER_ADMIN`.
    - Completar migración aditiva PostgreSQL (`meta_metrics_synced_at TIMESTAMPTZ`, `last_sync_at TIMESTAMPTZ` e índices en `interactions` y `verifications`).
    - Implementar época de caché distribuida (`core/cache.py`) sincronizada con Redis (y fallback seguro en memoria) conectada a todas las mutaciones de empleados, cuentas sociales, publicaciones, monitoreo y analítica.
    - Corregir `import_reactions_batch` para no sobrescribir comentarios existentes del mismo funcionario y soportar `profile_url` en formato Markdown.
    - Corregir `SocialAccountService` (`flush()` antes de `refresh()`).
  - **Infraestructura Worker/Backups (`docker-compose.yaml`, `docker-compose.prod.yml`, `Dockerfile`, `backend/modules/shared/backup.py`):**
    - Configurar `-Q celery,default,sync_jobs` en el worker Celery, instalar `postgresql-client` para `pg_dump` real y apuntar backups a `/backups`.
  - **Captura Automática Multi-Canal:**
    - **Webhooks Meta (`backend/modules/facebook_adapter/webhook.py`):** Persistencia idempotente y cruce automático de comentarios, reacciones con identidad y publicaciones nuevas.
    - **Celery Beat + TikTok (`backend/modules/facebook_adapter/tasks.py`, `backend/modules/tiktok_adapter/tasks.py`, `backend/workers/celery_app.py`, `backend/modules/monitoring/service.py`):** Sincronización periódica automática cada 15 min (Facebook) y 30 min (TikTok).
    - **Captura 1-Clic (`POST /api/v1/monitoring/hub/auto-capture` + `chrome-extension/`):** Endpoint JSON estructurado con auto-registro de URL y extensión Manifest V3 para Chrome/Edge capaz de extraer listas reales de reacciones y comentarios directo desde el navegador del operador.
- **Fuera del alcance (OUT):**
  - Bots headless con cuentas falsas o scraping desde IPs de datacenter que expongan las cuentas institucionales a bloqueos/CAPTCHAs.
  - Eliminación o modificación de datos históricos cargados en producción.

## Checklist
- [x] 1. Crear núcleo de caché distribuida (`backend/core/cache.py`) e integrarlo en `analytics/service.py`, `monitoring/service.py`, `employees/`, `publications/` y `social_accounts/`.
- [x] 2. Blindar rutas destructivas (`backend/main.py`, `backend/modules/monitoring/router.py`), completar migración aditiva PostgreSQL y corregir `import_reactions_batch` y `SocialAccountService`.
- [x] 3. Corregir colas Celery y `pg_dump` en Docker (`docker-compose.yaml`, `docker-compose.prod.yml`, `Dockerfile`, `backup.py`).
- [x] 4. Implementar persistencia real en Meta Webhook (`webhook.py`), sincronización TikTok en `run_social_sync`, tareas Celery periódicas y Beat schedule.
- [x] 5. Implementar endpoint `POST /api/v1/monitoring/hub/auto-capture`, extensión `chrome-extension/` (Manifest V3) y guía en `MonitoringHubPage.tsx`.
- [x] 6. Añadir pruebas unitarias/integración para caché, webhook, auto-capture y no-regresión de comentarios al importar reacciones; verificar suite completa y tipos TypeScript.

## Evidence
- `uv run pytest -q`: **107 passed, 0 failed** en 15.06s (incluyendo 4 pruebas nuevas en `backend/tests/test_auto_capture_and_persistence.py` y recuperación de `test_matrix_merges_canonical_duplicate_publications`).
- `uv run python -c "... import main, workers.celery_app ..."`: verificación de arranque e importación de tareas Celery Beat programadas.
- `npx tsc --noEmit` en `frontend/`: 0 errores en `src/api/monitoring.ts` y `src/pages/MonitoringHubPage.tsx`.
- `npm run build` en `frontend/`: 1591 módulos transformados correctamente (bloqueo local de archivo temporal `esbuild` por antivirus de Windows; en imagen Docker Alpine compila sin restricciones).

## Next steps
- Confirmar con el usuario si desea hacer `git push` a `origin/main` para desplegar en producción sin interrumpir la carga de datos activa.
