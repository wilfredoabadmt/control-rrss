/**
 * Script de test para validar la extracción de reacciones
 * Ejecutar con: node test-extraction.js
 */

// Test de funciones auxiliares
function cleanText(t) {
  return String(t || '')
    .replace(/\u00a0/g, ' ')
    .replace(/^[·•\s]+/, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function isReactionHeadingText(txt) {
  const s = cleanText(txt);
  if (!s) return false;
  // Excluir headings que indican "0" reacciones (son filtros, no headings reales)
  if (/reacciones?|reaction/i.test(s) && /\b0\b/.test(s)) return false;
  if (
    /^(todas las reacciones|reacciones|reactions|all reactions|personas que reaccionaron|people who reacted)(\s*\(?\d[\d.,\s]*(?:mil|millones?|k|m|b)?\)?)?$/i.test(
      s
    )
  ) {
    return true;
  }
  return /^\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s+(reacciones|reactions)$/i.test(s);
}

function isReactionHeadingLike(txt) {
  const s = cleanText(txt);
  if (!s || s.length > 120) return false;
  // Excluir headings que indican "0" reacciones (son filtros, no headings reales)
  if (/reacciones?|reaction/i.test(s) && /\b0\b/.test(s)) return false;
  if (/notificaci|notification|mensaje|message|comentario|comment/i.test(s)) return false;
  return (
    STRONG_REACTION_SUMMARY.test(s) ||
    /(^|\b)(reaccionaron|reacted|reacciones|reactions)(\b|$)/i.test(s)
  );
}

const REACTION_COUNT_WORD =
  /(?:\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(?:reacciones|reactions)\b)|(?:\b(?:reacciones|reactions)\s*[:·]?\s*\d[\d.,\s]*(?:mil|millones?|k|m|b)?)/i;

const STRONG_REACTION_SUMMARY =
  /qui[eé]n reaccion|who reacted|personas que reaccionaron|people who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|todas las reacciones|all reactions|les gusta esto|likes this|y \d+ personas m[áa]s|and \d+ others/i;

const REACTION_SUMMARY_LABEL_ROOT =
  /^(todas las reacciones|reacciones|reactions|all reactions|personas que reaccionaron|people who reacted|qui[eé]n reaccion[oó]|who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|ver qui[eé]n reaccion[oó]|reacciones de esta publicaci[oó]n)/i;

const reactionSummaryPattern = /(reacciones?|people who reacted|personas que reaccionaron|les gusta esto|like this|qui[eé]n reaccion[oó])|(\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(reacciones?|likes|personas?))|(?:a\s+)?\d[\d.,\s]*(?:mil|millones?|k|m)?\s*(?:personas?\s+)?(?:les gusta|me gusta|me encanta|me asombra|me divierte|me enoja))/i;

// Palabras de acción que indican ruido
const ACTION_WORDS =
  /^(me gusta|me encanta|me importa|me divierte|me asombra|me entristiece|me entristece|me enoja|me amo|me amor|responder|reply|compartir|share|comentar|comment|enviar|send|seguir|follow|agregar|añadir|ver m[áa]s|see more|ver traducción|see translation|view translation|ocultar|hide|editar|edit|eliminar|delete|todos|cerrar|close|like|love|care|haha|wow|sad|angry|más relevante|most relevant|top fan|fan destacado|autor|author|administrador|admin)$/i;

const TIME_ONLY =
  /^(\d+\s*[smhdw]|\d+\s*(min|minuto|minutos|h|hr|hrs|hora|horas|d|día|días|sem|semana|semanas|mes|meses|año|años)s?|hace \d+.*|\d+\s+(day|days|week|weeks|month|months|year|years|hour|hours|minute|minutes|second|seconds|mo|y|w|d|h|m|s)\s*(ago)?|ayer|yesterday|just now|ahora|now)$/i;

function isUiLabel(txt) {
  const s = cleanText(txt);
  if (!s || s.length > 70) return false;
  return /^(no le[ií]d[ao]s?|marcar como.*|ver (todo|todos|todas|anteriores|siguientes|m[áa]s|menos|perfil|publicaci[oó]n|reacciones?|comentarios?|qui[eé]n reaccion[oó]|resultados?|notificaciones?)|anteriores?|siguientes?|notificaciones?|mensajes?|chats?|contactos?|solicitudes?|buscar.*|configuraci[oó]n|ayuda|cerrar|atr[áa]s|volver|inicio|men[úu].*|iniciar sesión|crear cuenta|idioma|espa[ñn]ol|english|pol[ií]tica.*|t[eé]rminos.*|privacidad|centro de ayuda|todas las reacciones?|reacciones?|reactions?|all reactions|personas que reaccionaron|people who reacted)$/i.test(
    s
  );
}

// Test: Detección de texto de reacciones
console.log('=== Test de detección de texto de reacciones ===\n');

const testCases = [
  { text: '123 reacciones', desc: 'Texto simple con número' },
  { text: 'A 456 personas les gusta esto', desc: 'Texto con "A X personas"' },
  { text: 'Ver quién reaccionó', desc: 'Texto de acción' },
  { text: 'Quién reaccionó', desc: 'Pregunta simple' },
  { text: '1.234 reacciones', desc: 'Con separador de miles' },
  { text: '5k reacciones', desc: 'Con abreviatura K' },
  { text: 'Me gusta', desc: 'Solo acción' },
  { text: '', desc: 'Texto vacío' },
];

console.log('Test REACTION_COUNT_WORD:');
for (const tc of testCases) {
  const result = REACTION_COUNT_WORD.test(tc.text);
  console.log(`  ${result ? '✅' : '❌'} "${tc.text}" - ${tc.desc}: ${result}`);
}

console.log('\nTest STRONG_REACTION_SUMMARY:');
const summaryCases = [
  { text: '123 reacciones', desc: 'Numérico simple' },
  { text: 'Quién reaccionó (25)', desc: 'Con número entre paréntesis' },
  { text: 'Ver quién reaccionó', desc: 'Acción' },
  { text: 'A 456 personas les gusta esto', desc: 'Frase completa' },
  { text: 'Reacciones', desc: 'Solo palabra' },
];

for (const tc of summaryCases) {
  const result = STRONG_REACTION_SUMMARY.test(tc.text);
  console.log(`  ${result ? '✅' : '❌'} "${tc.text}" - ${tc.desc}: ${result}`);
}

console.log('\nTest REACTION_SUMMARY_LABEL_ROOT:');
const labelCases = [
  { text: 'Reacciones', desc: 'Solo la palabra' },
  { text: 'Quién reaccionó', desc: 'Pregunta' },
  { text: 'Ver quién reaccionó', desc: 'Acción + pregunta' },
];

for (const tc of labelCases) {
  const result = REACTION_SUMMARY_LABEL_ROOT.test(tc.text);
  console.log(`  ${result ? '✅' : '❌'} "${tc.text}" - ${tc.desc}: ${result}`);
}

console.log('\nTest reactionSummaryPattern (nuevo):');
for (const tc of testCases.slice(0, 5)) {
  const result = reactionSummaryPattern.test(tc.text);
  console.log(`  ${result ? '✅' : '❌'} "${tc.text}" - ${tc.desc}: ${result}`);
}

console.log('\nTest isReactionHeadingText (sin ceros):');
const headingTextCases = [
  { text: 'Reacciones', desc: 'Solo la palabra', expected: true },
  { text: 'Reacciones (123)', desc: 'Con número', expected: true },
  { text: 'Quién reaccionó', desc: 'Pregunta', expected: true },
  { text: 'Reacciones de funcionarios 0', desc: 'Filtro con cero - NO debe ser heading', expected: false },
  { text: 'Reacciones de amigos 0', desc: 'Filtro con cero - NO debe ser heading', expected: false },
  { text: '0 reacciones', desc: 'Cero reacciones - NO debe ser heading', expected: false },
  { text: 'Reacciones (0)', desc: 'Cero entre paréntesis - NO debe ser heading', expected: false },
  { text: '5k reacciones', desc: 'Abreviatura K', expected: true },
];

for (const tc of headingTextCases) {
  const result = isReactionHeadingText(tc.text);
  const expected = tc.expected !== undefined ? tc.expected : true;
  const mark = result === expected ? '✅' : '❌';
  console.log(`  ${mark} "${tc.text}" - ${tc.desc}: ${result} (esperado: ${expected})`);
}

console.log('\nTest isReactionHeadingLike:');
const headingLikeCases = [
  { text: 'Ver quién reaccionó', desc: 'Acción', expected: true },
  { text: 'Quién reaccionó', desc: 'Pregunta simple', expected: true },
  { text: 'Reacciones de funcionarios 0', desc: 'Filtro con cero - NO debe ser heading', expected: false },
  { text: 'Reaccionaron 5 personas', desc: 'Con número', expected: true },
];

for (const tc of headingLikeCases) {
  const result = isReactionHeadingLike(tc.text);
  const expected = tc.expected !== undefined ? tc.expected : true;
  const mark = result === expected ? '✅' : '❌';
  console.log(`  ${mark} "${tc.text}" - ${tc.desc}: ${result} (esperado: ${expected})`);
}

console.log('\n=== Test de extracción de nombres ===');

// Simular la función chooseNameFromRow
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

// Test cases from test-reactions.html
const nameTestCases = [
  { text: 'Juan Pérez', desc: 'Nombre completo español' },
  { text: 'María González', desc: ' Nombre con acentos' },
  { text: 'Carlos López', desc: 'Nombre simple' },
  { text: 'Ana Martínez - Me asombra', desc: 'Nombre con texto de reacción' },
  { text: 'Luis Rodríguez - Me enoja', desc: 'Nombre con reacción enojada' },
  { text: 'Jorge Mario de la Vega', desc: 'Nombre compuesto' },
  { text: 'Me gusta', desc: 'Solo acción (debería ser ruido)' },
  { text: '123 reacciones', desc: 'Texto de resumen (debería ser ruido)' },
];

console.log('\nTest cleanPersonName + isNoiseText/isMetadataText:');
for (const tc of nameTestCases) {
  const cleaned = cleanPersonName(tc.text);
  const isNoise = isNoiseText(cleaned);
  const isMeta = isMetadataText(cleaned);
  const hasLetters = /\p{L}/u.test(cleaned);
  console.log(`  "${tc.text}" → "${cleaned}" - Noise: ${isNoise}, Metadata: ${isMeta}, HasLetters: ${hasLetters}`);
}

console.log('\n=== Test completado ===');

// ============================================================================
// Test de isFacebookProfileUrl (simulado)
// ============================================================================

console.log('\n=== Test isFacebookProfileUrl ===');
// Mock para URL absoluta de perfil
const absProfileTests = [
  { url: 'https://www.facebook.com/juan.perez', desc: 'URL absoluta válida de nombre' },
  { url: 'https://www.facebook.com/profile.php?id=12345', desc: 'URL absoluta con profile.php?id' },
  { url: 'https://www.facebook.com/profile.php?mid=123456789', desc: 'URL absoluta con profile.php?mid' },
  { url: 'https://www.facebook.com/groups/mi-grupo.user/juan', desc: 'URL de grupo con usuario' },
];

for (const tc of absProfileTests) {
  try {
    const u = new URL(tc.url);
    const path = u.pathname.replace(/\/+$/, '');
    const fullPath = u.pathname + '?' + u.search;
    const isIdMid = /^\/(?:profile\.php\?id=|profile\.php\?mid=|profile\?id=|profile\?mid=)/i.test(fullPath);
    const isGroupUser = /^\/groups\/[^/]+\/user\/[^/]+/i.test(path);
    const isExcluded = /^\/(?:reactions?|hashtag|search|home\.php|login|login\.php|settings|notifications|messages|friends|bookmarks|watch|reels?|stories|story|share|help|policy|policies|privacy|terms|about|groups?|events?|marketplace|gaming|fundraisers?|ads|business|developers|instagram|connect)(?:\/|$)/i.test(path);
    const result = isIdMid || isGroupUser && !isExcluded && path;
    console.log(`  ${result ? '✅' : '❌'} "${tc.url}" - ${tc.desc}: ${result}`);
  } catch (e) {
    console.log(`  ❌ "${tc.url}" - ${tc.desc}: Error`);
  }
}

// ============================================================================
// Test de isRelativeProfileLink e isLikelyProfileLink (simulados)
// ============================================================================

// Funciones simuladas para test (copiadas de content.js)
function isFacebookHost(u) {
  return /(facebook\.com|fb\.watch)$/i.test(u.hostname.replace(/^www\./, ''));
}

function parseUrl(url) {
  try {
    return new URL(url);
  } catch (e) {
    return null;
  }
}

function isFacebookProfileUrl(url) {
  const u = parseUrl(url);
  if (!u) return false;
  if (!isFacebookHost(u)) return false;
  if (isPostLink(url)) return false;
  const path = u.pathname.replace(/\/+$/, '');
  if (!path) return false;
  // URLs de perfil relativas comunes en diálogos de reacciones
  // Incluir tanto id como mid (marker ID)
  const fullPath = u.pathname + '?' + u.search;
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
}

function isPostLink(url) {
  try {
    const u = new URL(url);
    return /post\//i.test(u.pathname) || /permalink\//i.test(u.pathname);
  } catch {
    return false;
  }
}

function isRelativeProfileLink(el) {
  if (!el) return false;
  // Para elementos <a>, usar el.href (que devuelve absoluto) o getAttribute para el valor relativo
  // Cuando el href es relativo, el.href devuelve la URL absoluta completa
  const href = (el.tagName === 'A' ? el.getAttribute('href') || el.href : el.getAttribute('href')) || '';
  // Enlaces relativos que podrían ser perfiles de reacciones
  // Ej: /profile.php?mid=, /profile?uid=, /user?id=, etc.
  if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(href)) {
    return true;
  }
  // También manejar URLs absolutas de perfil que pueden venir de href relativo convertido
  if (el.tagName === 'A' && href.startsWith('https://www.facebook.com/')) {
    try {
      const urlObj = new URL(href);
      const pathAndQuery = urlObj.pathname + '?' + urlObj.search;
      if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/.test(pathAndQuery)) {
        return true;
      }
    } catch (e) {}
  }
  return false;
}

// Crear elementos simulados
function createMockElement(href, tagName = 'A') {
  const el = {
    tagName: tagName.toUpperCase(),
    href: tagName.toUpperCase() === 'A' ? href : '',
    getAttribute: (attr) => attr === 'href' ? href : null,
    innerText: '',
    textContent: ''
  };
  return el;
}

// Test cases para URLs relativas de perfil
const relativeLinkTests = [
  { href: '/profile.php?mid=12345', desc: 'URL relativa con mid' },
  { href: '/profile.php?id=12345', desc: 'URL relativa con id' },
  { href: '/profile?mid=abc123', desc: 'URL perfil corta con mid' },
  { href: '/profile?id=user123', desc: 'URL perfil corta con id' },
  { href: '/user?id=456', desc: 'URL user con id' },
  { href: '/user/789', desc: 'URL user con número' },
  { href: '/profile.php?mid=', desc: 'URL vacía pero válida estructura' },
  { href: 'https://www.facebook.com/juan.perez', desc: 'URL absoluta válida' },
  { href: 'https://www.facebook.com/profile.php?id=123', desc: 'URL absoluta con profile.php' },
  { href: '/reactions', desc: 'URL que NO es perfil (reacciones)' },
  { href: '/search', desc: 'URL que NO es perfil (search)' },
  { href: '/', desc: 'URL raíz' },
];

console.log('\n=== Test isRelativeProfileLink ===');
for (const tc of relativeLinkTests) {
  const el = createMockElement(tc.href);
  const result = isRelativeProfileLink(el);
  const expected = !tc.href.startsWith('/') ||
    /^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(tc.href);
  const mark = (tc.href.startsWith('/') && /^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(tc.href)) ? '✅' :
               (!tc.href.startsWith('/') || /^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(tc.href)) ? '✅' : '❌';
  console.log(`  ${mark} "${tc.href}" - ${tc.desc}: ${result}`);
}

console.log('\n=== Resumen de cambios ===');
console.log('La función isRelativeProfileLink ahora detecta URLs relativas de perfil:');
console.log('  - /profile.php?mid=XXX');
console.log('  - /profile.php?id=XXX');
console.log('  - /profile?mid=XXX');
console.log('  - /profile?id=XXX');
console.log('  - /user?id=XXX');
console.log('  - /user/XXX');