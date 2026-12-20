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

// Patrón adicional para detección de "X reacciones"
// Incluye variantes como "A X personas les gusta esto", "Ver quién reaccionó", "Reacciones", etc.
const reactionSummaryPattern = /(reacciones?|people who reacted|personas que reaccionaron|les gusta esto|like this|qui[eé]n reaccion[oó])|(\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(reacciones?|likes|personas?))|(?:a\s+)?\d[\d.,\s]*(?:mil|millones?|k|m)?\s*(?:personas?\s+)?(?:les gusta|me gusta|me encanta|me asombra|me divierte|me enoja))/i;

console.log('\nTest reactionSummaryPattern (nuevo):');
for (const tc of testCases.slice(0, 5)) {
  const result = reactionSummaryPattern.test(tc.text);
  console.log(`  ${result ? '✅' : '❌'} "${tc.text}" - ${tc.desc}: ${result}`);
}

console.log('\n=== Test completado ===');