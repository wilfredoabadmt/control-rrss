/**
 * Script de test simplificado para validar funciones de extracción
 * Ejecutar con: node test-simple.js
 */

// Test de funciones auxiliares
function cleanText(t) {
  return String(t || '')
    .replace(/\u00a0/g, ' ')
    .replace(/^[·•\s]+/, '')
    .replace(/\s+/g, ' ')
    .trim();
}

const ACTION_WORDS =
  /^(me gusta|me encanta|me importa|me divierte|me asombra|me entristece|me enoja|responder|reply|compartir|share|comentar|comment|enviar|send|seguir|follow|agregar|añadir|ver m[áa]s|see more|ver traducc[oó]n|see translation|view translation|ocultar|hide|editar|edit|eliminar|delete|todos|cerrar|close|like|love|care|haha|wow|sad|angry|más relevante|most relevant|top fan|fan destacado|autor|author|administrador|admin)$/i;

const TIME_ONLY =
  /^(\d+\s*[smhdw]|\d+\s*(min|minuto|minutos|h|hr|hrs|hora|horas|d|día|días|sem|semana|semanas|mes|meses|año|años)s?|hace \d+.*|\d+\s+(day|days|week|weeks|month|months|year|years|hour|hours|minute|minutes|second|seconds|mo|y|w|d|h|m|s)\s*(ago)?|ayer|yesterday|just now|ahora|now)$/i;

function isUiLabel(txt) {
  const s = cleanText(txt);
  if (!s || s.length > 70) return false;
  return /^(no le[ií]d[ao]s?|marcar como.*|ver (todo|todos|todas|anteriores|siguientes|m[áa]s|menos|perfil|publicaci[oó]n|reacciones?|comentarios?|qui[eé]n reaccion[oó]|resultados?|notificaciones?)|anteriores?|siguientes?|notificaciones?|mensajes?|chats?|contactos?|solicitudes?|buscar.*|configuraci[oó]n|ayuda|cerrar|atr[áa]s|volver|inicio|men[úu].*|iniciar sesión|crear cuenta|idioma|espa[ñn]ol|english|pol[ií]tica.*|t[eé]rminos.*|privacidad|centro de ayuda|todas las reacciones?|reacciones?|reactions?|all reactions|personas que reaccionaron|people who reacted)$/i.test(
    s
  );
}

function isNoiseText(txt) {
  const s = cleanText(txt);
  if (!s) return true;
  if (s.length < 2 || s.length > 90) return true;
  if (ACTION_WORDS.test(s) || TIME_ONLY.test(s) || isUiLabel(s)) return true;
  if (/^[\d\s.,:·•+\-]+$/.test(s)) return true;
  if (/^(ver (m[áa]s|traducci[óo]n|respuestas|comentarios)|see (more|translation|replies|comments))$/i.test(s)) {
    return true;
  }
  if (/^[·•\s]+$/.test(s)) return true;
  return false;
}

function isMetadataText(txt) {
  const s = cleanText(txt);
  if (!s) return true;
  return /\b(amigos? en com[úu]n|mutual friends?|seguidores|followers|reaccion[oó]|reacted|reaction|coment[oó]|commented|comparti[oó]|shared|respondi[oó]|replied|follow|siguiendo|seguir|agregar amigo|añadir amigo|agregar a amigos|solicitud enviada|ver perfil|view profile)\b/i.test(s);
}

function cleanPersonName(raw) {
  let s = cleanText(raw);
  if (!s) return '';
  s = s.replace(
    /\s*[·•|]\s*(seguir|siguiendo|agregar.*|añadir.*|amigo.*|amiga.*|top fan|fan destacado|autor|author|administrador|admin|te sigue|follow back|ver perfil|ver publicaci[oó]n|solicitud enviada|pendiente)\s*$/i,
    ''
  );
  s = s.replace(
    /\s+(seguir|siguiendo|agregar amigo|añadir amigo|agregar a amigos|top fan|fan destacado|autor|author|administrador|admin|te sigue|follow back|ver perfil|ver publicaci[oó]n|solicitud enviada|pendiente)\s*$/i,
    ''
  );
  s = s.replace(/\s*\((?:autor|author|admin|administrador|top fan|fan destacado)\)\s*$/i, '');
  // Limpiar términos de reacción de Facebook: " - Me gusta", " - Me asombra", etc.
  s = s.replace(/\s*[-•]\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristiece|entristece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\s*$/i, '');
  s = s.replace(/\s*\(\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristiece|entristece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\s*\)\s*$/i, '');
  // Limpieza adicional para textos como "Nombre - Me gusta" donde el patrón anterior no funciona
  s = s.replace(/^([A-Z][a-záéíóúñ]+(?:\s+[A-Z][a-záéíóúñ]+)*)\s*[-•]\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristiece|entristece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\b.*$/i, '$1');
  return cleanText(s);
}

// Tests
console.log('=== Test cleanPersonName + isNoiseText ===\n');

const nameTestCases = [
  { text: 'Pérez Juan - Me gusta', desc: 'Nombre apellido con "Me gusta"' },
  { text: 'Ana Martínez - Me asombra', desc: 'Nombre con "Me asombra"' },
  { text: 'Luis Rodríguez - Me enoja', desc: 'Nombre con "Me enoja"' },
  { text: 'María González', desc: 'Nombre completo español' },
  { text: 'Carlos López', desc: 'Nombre simple' },
  { text: 'Jorge Mario de la Vega', desc: 'Nombre compuesto' },
  { text: 'Me gusta', desc: 'Solo acción (debería ser ruido)' },
  { text: '123 reacciones', desc: 'Texto de resumen (debería ser ruido)' },
];

for (const tc of nameTestCases) {
  const cleaned = cleanPersonName(tc.text);
  const isNoise = isNoiseText(cleaned);
  console.log(`  "${tc.text}" → "${cleaned}" - Noise: ${isNoise} - ${tc.desc}`);
}

console.log('\n=== Test isFacebookProfileUrl (simulado) ===\n');

function isFacebookHost(u) {
  return /(facebook\.com|fb\.watch)$/i.test(u.hostname.replace(/^www\./, ''));
}

function isFacebookProfileUrl(url) {
  try {
    const u = new URL(url);
    if (!u) return false;
    if (!isFacebookHost(u)) return false;
    const path = u.pathname.replace(/\/+$/, '');
    if (!path) return false;
    const fullPath = u.pathname + '?' + u.search;
    // URLs de perfil relativas comunes en diálogos de reacciones
    if (/^\/(?:profile\.php\?id=|profile\.php\?mid=|profile\?id=|profile\?mid=)/i.test(fullPath)) return true;
    if (/^\/groups\/[^/]+\/user\/[^/]+/i.test(path)) return true;
    if (
      /^\/(?:reactions?|hashtag|search|home\.php|login|login\.php|settings|notifications|messages|friends|bookmarks|watch|reels?|stories|story|share|help|policy|policies|privacy|terms|about|groups?|events?|marketplace|gaming|fundraisers?|ads|business|developers|instagram|connect)(?:\/|$)/i.test(
        path
      )
    ) {
      return false;
    }
    return true;
  } catch (e) {
    return false;
  }
}

const profileTests = [
  { url: 'https://www.facebook.com/juan.perez', desc: 'URL absoluta válida de nombre' },
  { url: 'https://www.facebook.com/profile.php?id=12345', desc: 'URL absoluta con profile.php?id' },
  { url: 'https://www.facebook.com/profile.php?mid=123456789', desc: 'URL absoluta con profile.php?mid' },
  { url: 'https://www.facebook.com/groups/mi-grupo.user/juan', desc: 'URL de grupo con usuario' },
];

for (const tc of profileTests) {
  const result = isFacebookProfileUrl(tc.url);
  console.log(`  ${result ? '✅' : '❌'} "${tc.url}" - ${tc.desc}: ${result}`);
}

console.log('\n=== Test isRelativeProfileLink (simulado) ===\n');

function isRelativeProfileLink(href) {
  if (!href || typeof href !== 'string') return false;
  // Enlaces relativos que podrían ser perfiles de reacciones
  if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(href)) {
    return true;
  }
  return false;
}

const relativeLinkTests = [
  { href: '/profile.php?mid=12345678901234567', desc: 'URL relativa con mid (Test 6)' },
  { href: '/profile.php?id=12345', desc: 'URL relativa con id' },
  { href: '/profile?mid=abc123', desc: 'URL perfil corta con mid' },
  { href: '/profile?id=user123', desc: 'URL perfil corta con id' },
  { href: '/user?id=456', desc: 'URL user con id' },
  { href: '/user/789', desc: 'URL user con número' },
  { href: '/reactions', desc: 'URL que NO es perfil (reacciones)' },
  { href: '/search', desc: 'URL que NO es perfil (search)' },
  { href: '/', desc: 'URL raíz' },
];

for (const tc of relativeLinkTests) {
  const result = isRelativeProfileLink(tc.href);
  console.log(`  ${result ? '✅' : '❌'} "${tc.href}" - ${tc.desc}: ${result}`);
}

console.log('\n=== Todos los tests completados ===');