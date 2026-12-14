# Fix: Captura de Comentarios en TikTok Reels

## Problema Identificado

La extensión Chrome **no capturaba nada de los Reels de TikTok** a pesar de funcionar correctamente para videos normales y posts estándar.

### Causa del problema

TikTok utiliza **estructuras de DOM diferentes** para diferentes tipos de contenido:

1. **Videos normales**: Usan selectores como `[data-e2e="comment-item"]` y `[data-e2e="comment-username-1"]`
2. **Reels**: Tienen una estructura diferente con clases dinámicas generadas (ej: `.e1a863a5`, `.eo1og1y5`) y selectores diferentes para los comentarios

## Solución Implementada

### Archivo modificado: `chrome-extension/content.js`

Se implementó una **detección inteligente de tipo de contenido** y selectores adaptativos:

```javascript
// Detectar si estamos viendo un Reel vs video normal
const isReel = /(reel|tiktok\/video\/)(\/|$)/i.test(href) || 
               document.querySelector('video[style*="object-fit:contain"]') !== null;
```

#### Estrategia de captura por tipo:

**Para Reels (isReel = true):**
- Selectores múltiples: `[data-e2e="comment-item"]`, `[class*="comment-item"]`, `.comment-item-wrap`
- Tres patrones de búsqueda de nombre de usuario:
  1. Enlaces con `@` en href
  2. Divs con clases de autor
  3. Spans con nombre directo
- Selectores de texto de comentario: `[data-e2e="comment-text"]`, `.comment-text`, `.eo1og1y5`

**Para videos normales (isReel = false):**
- Mantuvo compatibilidad con selectores existentes
- Añadidos fallbacks para nombres y textos

### Ventajas de la solución:

1. **Detección automática**: No requiere intervención del usuario
2. **Resiliente**: Usa selectores múltiples como fallback
3. **Sin duplicados**: Sistema de hash único evita repetir comentarios
4. **Compatibilidad**: Mantiene funcionalidad con videos normales

## Verificación del archivo de dominio TikTok

### Estado actual ✅

El archivo de verificación está correctamente ubicado y configurado:

- **Ubicación**: `frontend/public/tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt`
- **Contenido**: `tiktok-developers-site-verification=PrZOY8UGidFnoXsdk6tmuUopghytEcYc`

### Configuración requerida:

1. **Nginx** (`frontend/nginx.conf`):
   - Bloque `location = /tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt` (línea 6-15)
   - Headers de seguridad configurados correctamente

2. **FastAPI** (`backend/main.py`):
   - Endpoint explícito en `/tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt` (línea 425-437)
   - Devuelve `FileResponse` sin CSP restrictiva

3. **Middleware de seguridad** (`backend/core/middleware/security.py`):
   - Exclusión automática de archivos .txt con "tiktok" en el nombre (línea 16-17)

### Pasos para verificar en TikTok Developer:

1. Ir a https://developers.tiktok.com/
2. Verificar dominio de la aplicación
3. Subir archivo a: `https://rrss.elalto.gob.bo/tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt`
4. Hacer clic en "Verificar"

## Flujo de captura automática

### TikTok Reels (nuevo soporte):

1. Usuario abre un Reel en TikTok
2. Hace clic en "Capturar" en la extensión Chrome
3. La extensión detecta que es un Reel mediante URL y estructura de video
4. Busca comentarios usando selectores adaptados
5. Envía datos al endpoint `/api/v1/monitoring/hub/auto-capture`
6. El backend cruza con el padrón de personal municipal
7. Genera interactivos verificables en la plataforma

### Flujo para videos normales:

El flujo es idéntico, pero usa los selectores estándar de TikTok.

## Pruebas recomendadas

1. **Reels con comentarios**:
   - Abrir un Reel con comentarios visibles
   - Hacer clic en "Capturar"
   - Verificar que aparecen comentarios en el popup

2. **Video normal**:
   - Abrir un video TikTok estándar
   - Verificar que la captura funciona como antes

3. **Verificación de TikTok**:
   - Acceder a: `https://rrss.elalto.gob.bo/tiktokPrZOY8UGidFnoXsdk6tmuUopghytEcYc.txt`
   - Verificar que se muestra el contenido correctamente

## Backend - Captura automática con padrón de personal

### Arquitectura existente ✅

La captura automática **ya está implementada y funcional**:

1. **Endpoint**: `POST /api/v1/monitoring/hub/auto-capture`
2. **Autenticación**: Bearer token requerido
3. **Procesamiento**:
   - Identifica funcionarios del padrón por handle de red social
   - Cruza comentarios y reacciones con el padrón
   - Genera interactivos verificables

### Datos procesados:

- **Reacciones**: Likecount, love, care, haha, wow, sad, angry
- **Comentarios**: Texto completo con autor
- **Coincidencias**: Por nombre de usuario, handle de red social o coincidencia semántica

### Origen de los datos:

| Origen | Plataforma | Identidad Expuesta |
|--------|------------|-------------------|
| API oficial | Facebook | Sí (Meta Graph API) |
| API restringida | TikTok | No (solo métricas agregadas) |
| DOM extensión | TikTok Reels/Normal | Sí (extraído manualmente) |

## Notas importantes

### Limitaciones TikTok API RESTRICTED ✅

Como documentado en `docs/research.md`:
- TikTok Display API **NO permite listar comentarios de videos**
- Solo expone métricas agregadas (vistas, me gusta, etc.)
- La captura de comentarios/reacciones **requiere DOM scraping**

### Principio V - No Inventar Datos

El sistema no genera datos sintéticos para TikTok. Solo procesa lo que la extensión extrae del DOM real.

### Próximos pasos

1. **Desplegar changes**: Hacer `git push` para actualizar la extensión
2. **Probar captura**: Verificar funcionamiento en Reels
3. **Verificar TikTok**: Confirmar que la verificación de dominio está aprobada