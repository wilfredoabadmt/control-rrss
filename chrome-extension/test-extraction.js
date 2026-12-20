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

const REACTION_COUNT_WORD =
  /(?:\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(?:reacciones|reactions)\b)|(?:\b(?:reacciones|reactions)\s*[:·]?\s*\d[\d.,\s]*(?:mil|millones?|k|m|b)?)/i;

const STRONG_REACTION_SUMMARY =
  /qui[eé]n reaccion|who reacted|personas que reaccionaron|people who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|todas las reacciones|all reactions|les gusta esto|likes this|y \d+ personas m[áa]s|and \d+ others/i;

const REACTION_SUMMARY_LABEL_ROOT =
  /^(todas las reacciones|reacciones|reactions|all reactions|personas que reaccionaron|people who reacted|qui[eé]n reaccion[oó]|who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|ver qui[eé]n reaccion[oó]|reacciones de esta publicaci[oó]n)/i;

const reactionSummaryPattern = /(reacciones?|people who reacted|personas que reaccionaron|les gusta esto|like this|qui[eé]n reaccion[oó])|(\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(reacciones?|likes|personas?))|(?:a\s+)?\d[\d.,\s]*(?:mil|millones?|k|m)?\s*(?:personas?\s+)?(?:les gusta|me gusta|me encanta|me asombra|me divierte|me enoja))/i;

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
  return cleanText(s);
}

function isNoiseText(txt) {
  const s = cleanText(txt);
  if (!s) return true;
  if (s.length < 2 || s.length > 90) return true;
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