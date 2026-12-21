# Hallazgos de Auditoría: Suites de Pruebas Operativas vs Producción

**Fecha:** 2026-12-19  
**Propósito:** Identificar elementos de prueba/seed que puedan mezclarse con datos reales en producción

---

## Elementos Identificados como "Suites de Pruebas Operativas o Datos de Ejemplo"

### 1. Script `scripts/seed_test_data.py` ⚠️ CRÍTICO

**Ubicación:** `scripts/seed_test_data.py`  
**Características:**
- Crea datos de prueba sínteticos con `external_post_id LIKE 'post_fb_gamea_%'` o `'video_tt_gamea_%'`
- Incluye 7 funcionarios de ejemplo con datos realistas
- Genera publicaciones de ejemplo con contenido específico
- Crea interacciones y verificaciones con `source: "SEED_TEST_DATA"` y `capture_method: "MANUAL_IMPORT"`
- Usa `ALLOW_SQLITE_FALLBACK=true` para datos en SQLite local

**Acciones recomendadas:**
- ✅ NO ejecutar en producción
- Los datos creados pueden identificarse por el patrón de `external_post_id`
- El cleanup automático en `main.py` (líneas 204-217) elimina publicaciones con estos patrones
- Mantener script para desarrollo/local pero documentar claramente su uso exclusivo

### 2. Usuarios de Seed Iniciales (ADMIN/VIEWER) ✅ SEGURO

**Ubicación:** `backend/main.py` (líneas 158-202) y `scripts/seed_admin.py`

**Usuarios creados:**
| Email | Rol | Propósito |
|-------|-----|-----------|
| `admin@elalto.gob.bo` | SUPER_ADMIN | Acceso administrativo conocido |
| `visualizador@elalto.gob.bo` | VIEWER | Acceso de solo lectura |

**Características:**
- Contraseñas definidas en código (`AdminGamea2026!`, `ViewerGamea2026!`)
- Se crean automáticamente al inicio si no existen
- NO son "datos operativos" - son usuarios de acceso administrativo
- En producción, los administradores deben cambiar contraseñas inmediatamente

**Acciones recomendadas:**
- Cambiar contraseñas en producción
- Considerar que estos usuarios son necesarios para operación del sistema

### 3. ALLOW_SQLITE_FALLBACK en .env ⚠️ RIESGO

**Ubicación:** `.env` (línea 21)

```env
ALLOW_SQLITE_FALLBACK=true
SQLITE_FALLBACK_PATH=gamea_local.db
```

**Riesgo:** Si PostgreSQL falla, los datos se guardan en SQLite local en lugar de base central

**Acciones recomendadas:**
- ✅ En producción, debe ser `ALLOW_SQLITE_FALLBACK=false` o NO estar definido
- Debe estar en `.env.production` con valor `false`

### 4. Credenciales Expuestas en .env ⚠️ CRÍTICO

**Ubicación:** `.env`

```env
FB_APP_ID=1408420487501330
FB_APP_SECRET=de26d5d3a188ceb79903a3d563410fb9
FB_PAGE_ACCESS_TOKEN=EAAUA83LaFhIBSxL8203l0hoK92x64gmPcpSxExp...
JWT_SECRET_KEY=jwt_secret_elalto_gov_bo_2024_min_32_bytes_for_security
FIELD_ENCRYPTION_KEY=dGhpcy1pcy1hLXNhbXBsZS1mZXRuZXQta2V5LTMyYnl0ZXM=
```

**Riesgo:**
- Credenciales de Facebook Graph API expuestas
- JWT_SECRET_KEY débil y predecible
- FIELD_ENCRYPTION_KEY inválido (no es una clave Fernet válida)

**Acciones recomendadas:**
- ✅ Usar secrets de nube (AWS Secrets Manager, Azure Key Vault, etc.)
- Generar JWT_SECRET_KEY con: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
- Generar FIELD_ENCRYPTION_KEY con: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

---

## Limpieza Automática Implementada

El sistema incluye limpieza automática de datos de prueba en `backend/main.py` (líneas 204-217):

```python
# Líneas 204-217: Cleanup de publicaciones sintéticas
check_stmt = text("SELECT id FROM publications WHERE external_post_id LIKE 'post_fb_gamea_%' OR external_post_id LIKE 'video_tt_gamea_%' LIMIT 1")
# Elimina interacciones y publicaciones con estos patrones
```

---

## Análisis de Scripts de Seed - NO son Suites de Pruebas Operativas

### `scripts/seed_admin.py` ✅ SEGURO - Solo crea usuarios administrativos

**Ubicación:** `scripts/seed_admin.py`

**Propósito:** Crear usuarios de acceso administrativo necesarios para operación del sistema

**Usuarios creados:**
| Email | Rol | Propósito |
|-------|-----|-----------|
| `admin@elalto.gob.bo` | SUPER_ADMIN | Acceso administrativo conocido |
| `visualizador@elalto.gob.bo` | VIEWER | Acceso de solo lectura |

**Características:**
- Se crean automáticamente al inicio si no existen (también en `main.py` lifespan)
- NO son "datos operativos" - son usuarios de acceso administrativo necesarios
- En producción, los administradores deben cambiar contraseñas inmediatamente

### `scripts/seed_test_data.py` ⚠️ NO debe ejecutarse en producción

**Ubicación:** `scripts/seed_test_data.py`

**Propósito:** Generar datos de prueba sínteticos para desarrollo/local

**Características:**
- Contiene self-check: aborta si `ENVIRONMENT=production`
- Crea 7 funcionarios de ejemplo con CI específicos
- Genera publicaciones de ejemplo con contenido específico
- Usa `ALLOW_SQLITE_FALLBACK=true` para datos en SQLite local
- No está integrado al arranque del sistema

**Conclusión:** Este script NO es una "suite de pruebas operativa" - es un script de desarrollo que NO debe ejecutarse en producción por sus propios controles de seguridad.

---

## Resumen de Acciones para Producción

### 🔴 Bloqueadores
1. **NO ejecutar `scripts/seed_test_data.py`** en producción
2. **Configurar `ALLOW_SQLITE_FALLBACK=false`** en producción
3. **Usar secrets seguros** para JWT y Fernet (no valores hardcodeados)
4. **Cambiar contraseñas de admin** tras primer acceso

### 🟡 Recomendaciones
1. Los usuarios `admin@elalto.gob.bo` y `visualizador@elalto.gob.bo` son necesarios
2. El cleanup automático protege contra datos de prueba
3. Usar `.env.production` con valores seguros

### 🟢 Seguros (no requieren cambio)
1. `scripts/seed_admin.py` - Sólo crea usuarios de acceso administrativo necesarios
2. `backend/modules/iam/seed.py` y `modules/social_accounts/seed.py` - Sembran roles y plataformas del sistema

---

## Patrones para Identificar Datos de Prueba

| Tipo | Patrón de Identificación |
|------|-------------------------|
| Publicaciones de test | `external_post_id LIKE 'post_fb_gamea_%' OR LIKE 'video_tt_gamea_%'` |
| Interacciones de test | `source = 'SEED_TEST_DATA'` |
| Funcionarios de test | CI específicos como '8736490', '5432109', etc. |

---

## Conclusión

El sistema **NO tiene suites de pruebas operativas que se ejecuten automáticamente** en producción. Los únicos elementos que podrían considerarse "datos de ejemplo" son:

1. **El script `seed_test_data.py`** - que NO debe ejecutarse en producción
2. **Los usuarios admin/viewer** - que son necesarios para operación (no son datos operativos)
3. **La configuración SQLite fallback** - que debe deshabilitarse en producción

Los datos reales de usuarios funcionarios se almacenan en PostgreSQL con IDs reales y se sincronizan desde las APIs oficiales de Facebook/TikTok.

---

## Archivos Creados/Modificados durante la Auditoría

### `backend/workers/sync_tasks.py` ✅ Creado

**Propósito:** Exponer funciones async de los adaptadores Facebook y TikTok como tareas Celery para el Beat Schedule.

**Tareas definidas:**
- `workers.sync_tasks.sync_facebook_posts` - Sincroniza publicaciones de Facebook
- `workers.sync_tasks.sync_facebook_comments` - Sincroniza comentarios
- `workers.sync_tasks.sync_tiktok_videos` - Sincroniza videos de TikTok
- `workers.sync_tasks.sync_all_social_posts` - Sincroniza todas las plataformas

**Integración:** Este archivo fue necesario para que el beat_schedule en `backend/workers/beat_schedule.py` funcione correctamente.

### `backend/tests/test_health.py` ✅ Corregido

**Cambio:** Agregado header `headers={"Accept": "application/json"}` al test `test_root_endpoint` para obtener JSON en lugar de HTML (SPA fallback).