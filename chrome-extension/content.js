/**
 * Script de extracción sobre el DOM activo de Facebook o TikTok.
 * Se ejecuta únicamente cuando el operador presiona "Capturar" en el popup.
 *
 * Devuelve:
 * {
 *   post_url, post_title, platform, reactions: [...], comments: [...], diagnostic: {...}
 * }
 */
window.__gameaCapturePostData = async function () {
  const href = window.location.href;
  const host = (window.location.hostname || '').toLowerCase();
  const isTikTok = /(^|\.)tiktok\.com$/i.test(host);
  const isFacebook = /(^|\.)facebook\.com$/i.test(host) || /(^|\.)fb\.watch$/i.test(host);
  const platform = isTikTok ? 'TIKTOK' : isFacebook ? 'FACEBOOK' : 'UNKNOWN';

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const reactions = [];
  const comments = [];
  const seenReact = new Set();
  const seenReactNames = new Set();
  const seenComm = new Set();

  const diagnostic = {
    platform,
    supported: isTikTok || isFacebook,
    reactionDialogOpen: false,
    reactionAttemptedOpen: false,
    reactionSummaryCandidates: 0,
    reactionSummarySamples: [],
    reactionScope: '',
    reactionRoots: 0,
    reactionScrollSteps: 0,
    reactionLoadMoreClicks: 0,
    dialogs: 0,
    reactionLinks: 0,
    reactionCandidates: 0,
    commentBlocks: 0,
    commentBlocksWithAuthor: 0,
    sampleLinks: [],
  };

  const ACTION_WORDS =
    /^(me gusta|me encanta|me importa|me divierte|me asombra|me entristece|me enoja|responder|reply|compartir|share|comentar|comment|enviar|send|seguir|follow|agregar|añadir|ver m[áa]s|see more|ver traducci[oó]n|see translation|view translation|ocultar|hide|editar|edit|eliminar|delete|todos|cerrar|close|like|love|care|haha|wow|sad|angry|más relevante|most relevant|top fan|fan destacado|autor|author|administrador|admin)$/i;

  const TIME_ONLY =
    /^(\d+\s*[smhdw]|\d+\s*(min|minuto|minutos|h|hr|hrs|hora|horas|d|día|días|sem|semana|semanas|mes|meses|año|años)s?|hace \d+.*|\d+\s+(day|days|week|weeks|month|months|year|years|hour|hours|minute|minutes|second|seconds|mo|y|w|d|h|m|s)\s*(ago)?|ayer|yesterday|just now|ahora|now)$/i;

  const REACTION_COUNT_WORD =
    /(?:\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(?:reacciones|reactions)\b)|(?:\b(?:reacciones|reactions)\s*[:·]?\s*\d[\d.,\s]*(?:mil|millones?|k|m|b)?)/i;

  const STRONG_REACTION_SUMMARY =
    /qui[eé]n reaccion|who reacted|personas que reaccionaron|people who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|todas las reacciones|all reactions|les gusta esto|likes this|y \d+ personas m[áa]s|and \d+ others/i;

  const REACTION_SUMMARY_LABEL_ROOT =
    /^(todas las reacciones|reacciones|reactions|all reactions|personas que reaccionaron|people who reacted|qui[eé]n reaccion[oó]|who reacted|ver (?:las |todas las |m[áa]s )?reacciones|see (?:all |more )?reactions|ver qui[eé]n reaccion[oó]|reacciones de esta publicaci[oó]n)/i;

  function cleanText(t) {
    return String(t || '')
      .replace(/\u00a0/g, ' ')
      .replace(/^[·•\s]+/, '')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function isUiLabel(txt) {
    const s = cleanText(txt);
    if (!s || s.length > 70) return false;
    return /^(no le[ií]d[ao]s?|marcar como.*|ver (todo|todos|todas|anteriores|siguientes|m[áa]s|menos|perfil|publicaci[oó]n|reacciones?|comentarios?|qui[eé]n reaccion[oó]|resultados?|notificaciones?)|anteriores?|siguientes?|notificaciones?|mensajes?|chats?|contactos?|solicitudes?|buscar.*|configuraci[oó]n|ayuda|cerrar|atr[áa]s|volver|inicio|men[úu].*|iniciar sesi[oó]n|crear cuenta|idioma|espa[ñn]ol|english|pol[ií]tica.*|t[eé]rminos.*|privacidad|centro de ayuda|todas las reacciones?|reacciones?|reactions?|all reactions|personas que reaccionaron|people who reacted)$/i.test(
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

  function isNoiseCommentText(txt) {
    const s = cleanText(txt);
    if (!s) return true;
    if (ACTION_WORDS.test(s) || TIME_ONLY.test(s) || isUiLabel(s)) return true;
    if (/^[\d\s.,:·•+\-]+$/.test(s)) return true;
    if (/^(ver (m[áa]s|traducci[óo]n|respuestas|comentarios)|see (more|translation|replies|comments))$/i.test(s)) {
      return true;
    }
    if (/^[·•\s]+$/.test(s)) return true;
    return false;
  }

  function parseUrl(url) {
    try {
      return new URL(url, window.location.origin);
    } catch (_) {
      return null;
    }
  }

  function isFacebookHost(u) {
    return !!u && /(^|\.)facebook\.com$/i.test(u.hostname);
  }

  function isPostLink(url) {
    const u = parseUrl(url);
    if (!u) return false;
    const path = u.pathname.replace(/\/+$/, '');
    if (!path) return false;
    if (/^\/(?:permalink\.php|photo\.php|story\.php|video\.php)(?:\/|$)/i.test(path)) return true;
    if (/\/(?:posts?|videos?|reels?|photos?)\/[^/]+/i.test(path)) return true;
    if (/^\/(?:posts?|videos?|reels?|photos?|watch|share|story|stories|reactions?)(?:\/|$)/i.test(path)) {
      return true;
    }
    return false;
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
    if (/^\/(?:profile\.php\?id=|profile\.php\?mid=|profile\?id=|profile\?mid=)/i.test(u.pathname + '?' + u.search)) return true;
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

  // Detectar URLs relativas de perfil en diálogos de reacciones
  // Función auxiliar para verificar si un href (relativo o absoluto) es de perfil
  function _isProfilePath(href) {
    if (!href || typeof href !== 'string') return false;
    // Patrones de URLs de perfil relativas y absolutas
    // Nota: para URLs absolutas, el pathname ya incluye el path, y el search incluye el query
    if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(href)) return true;
    // Para URLs absolutas, extraer pathname + search
    try {
      const urlObj = new URL(href);
      const pathAndQuery = urlObj.pathname + '?' + urlObj.search;
      if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(pathAndQuery)) return true;
    } catch (_) {}
    return false;
  }

  function isRelativeProfileLink(el) {
    if (!el) return false;
    const tagName = el.tagName ? el.tagName.toUpperCase() : '';

    if (tagName === 'A') {
      // Para elementos <a>, primero intentar getAttribute para obtener el valor original (relativo)
      const attrHref = el.getAttribute('href');
      if (attrHref && typeof attrHref === 'string') {
        if (_isProfilePath(attrHref)) return true;
      }
      // Si getAttribute no devuelve nada o no coincide, usar el.href absoluto
      // (el href del navegador convierte relativo -> absoluto)
      const absoluteHref = el.href || '';
      if (absoluteHref && _isProfilePath(absoluteHref)) return true;
      // Verificar si el pathname+search del href absoluto coincide con patrones de perfil
      if (absoluteHref.startsWith('https://www.facebook.com/')) {
        try {
          const urlObj = new URL(absoluteHref);
          const pathAndQuery = urlObj.pathname + '?' + urlObj.search;
          if (/^\/(?:profile\.php\?mid=|profile\.php\?id=|profile\?mid=|profile\?id=|user\?id=|user\/\d+)/i.test(pathAndQuery)) return true;
        } catch (_) {}
      }
    } else {
      const href = el.getAttribute('href') || '';
      if (_isProfilePath(href)) return true;
    }
    return false;
  }

  // Validar si un enlace podría ser un perfil válido en el contexto de reacciones
  function isLikelyProfileLink(el) {
    if (!el) return false;
    const href = el.href || el.getAttribute('href') || '';
    if (!href) return false;

    // URLs absolutas válidas
    if (isFacebookProfileUrl(href)) return true;

    // URLs relativas de perfil
    if (isRelativeProfileLink(el)) return true;

    // Enlaces sin href pero con texto que parece nombre (role="link" sin href)
    if (!href && el.getAttribute('role') === 'link') {
      const txt = cleanText(el.innerText || el.textContent || '');
      if (txt.length >= 2 && txt.length <= 80 && /\p{L}/u.test(txt)) {
        // Verificar que no sea texto de UI
        if (!isUiLabel(txt)) return true;
      }
    }

    return false;
  }

  function profileKey(url, name) {
    const u = parseUrl(url);
    if (u && /(facebook\.com|tiktok\.com)$/i.test(u.hostname.replace(/^www\./i, ''))) {
      let path = u.pathname.replace(/\/+$/, '').toLowerCase();
      if (path === '/profile.php') {
        const id = u.searchParams.get('id');
        if (id) path += `?id=${id}`;
      }
      return `${u.hostname.replace(/^www\./i, '').toLowerCase()}${path}`;
    }
    return `name:${String(name || '').toLowerCase()}`;
  }

  function addSampleLink(txt, url) {
    if (diagnostic.sampleLinks.length >= 6) return;
    const sample = `${String(txt || '').slice(0, 24)} → ${String(url || '').slice(0, 70)}`;
    if (!diagnostic.sampleLinks.includes(sample)) diagnostic.sampleLinks.push(sample);
  }

  function isVisible(el) {
    return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  }

  function isButtonLike(el) {
    if (!el) return false;
    return (
      el.matches('button, [role="button"], input[type="button"], input[type="submit"]') ||
      el.getAttribute('role') === 'button' ||
      el.getAttribute('tabindex') === '0'
    );
  }

  function isReplyButton(el) {
    if (!el) return false;
    const txt = cleanText(el.innerText || el.textContent || '');
    const al = cleanText(el.getAttribute('aria-label') || '');
    return /^(responder|reply)$/i.test(txt) || /^(responder|reply)\b/i.test(al);
  }

  function matchReactionType(labelText) {
    const t = String(labelText || '').toLowerCase();
    if (!t) return null;
    if (/\b(me encanta|love)\b/.test(t)) return 'LOVE';
    if (/\b(me importa|care)\b/.test(t)) return 'CARE';
    if (/\b(me divierte|haha|jaja)\b/.test(t)) return 'HAHA';
    if (/\b(me asombra|wow)\b/.test(t)) return 'WOW';
    if (/\b(me entristece|sad)\b/.test(t)) return 'SAD';
    if (/\b(me enoja|angry)\b/.test(t)) return 'ANGRY';
    if (/\b(me gusta|like)\b/.test(t)) return 'LIKE';
    return null;
  }

  function isMetadataText(txt) {
    const s = cleanText(txt);
    if (!s) return true;
    return /\b(amigos? en com[úu]n|mutual friends?|seguidores|followers|reaccion[oó]|reacted|reaction|coment[oó]|commented|comparti[oó]|shared|respondi[oó]|replied|follow|siguiendo|seguir|agregar amigo|añadir amigo|agregar a amigos|solicitud enviada|ver perfil|view profile)\b/i.test(
      s
    );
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
    s = s.replace(/\s*[-•]\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristece|entristiece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\s*$/i, '');
    s = s.replace(/\s*\(\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristiece|entristece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\s*\)\s*$/i, '');
    // Limpieza adicional para textos como "Nombre - Me gusta" donde el patrón anterior no funciona
    s = s.replace(/^([A-Z][a-záéíóúñ]+(?:\s+[A-Z][a-záéíóúñ]+)*)\s*[-•]\s*(?:me\s+)?(?:gusta|encanta|importa|divierte|asombra|entristiece|entristece|enoja|amo|amor|like|love|care|haha|wow|sad|angry)\b.*$/i, '$1');
    return cleanText(s);
  }

  function chooseNameText(link) {
    if (!link) return '';
    const candidates = [];
    const pushCandidate = (raw) => {
      const cleaned = cleanPersonName(raw);
      if (!cleaned || isNoiseText(cleaned) || isMetadataText(cleaned)) return;
      if (!/\p{L}/u.test(cleaned)) return;
      const tokens = cleaned.split(/\s+/).filter(Boolean);
      let score = 0;
      if (cleaned.length >= 3 && cleaned.length <= 70) score += 2;
      if (tokens.length >= 2 && tokens.length <= 5) score += 2;
      if (tokens.length === 1 && cleaned.length >= 3) score += 1;
      if (!/\d/.test(cleaned)) score += 1;
      candidates.push({ text: cleaned, score, order: candidates.length });
    };

    const leafEls = Array.from(link.querySelectorAll('span, strong, div, p')).filter((el) => {
      if (el.closest('svg, script, style')) return false;
      return !Array.from(el.children).some((child) => cleanText(child.innerText || child.textContent || ''));
    });
    for (const el of leafEls) pushCandidate(el.innerText || el.textContent || '');
    pushCandidate(link.innerText || link.textContent || '');

    if (!candidates.length) return '';
    candidates.sort((a, b) => b.score - a.score || a.order - b.order);
    return candidates[0].text.slice(0, 90);
  }

  function chooseNameFromRow(row) {
    if (!row) return '';
    const candidates = [];
    for (const el of row.querySelectorAll('span, div, strong, a, p')) {
      if (el.closest('svg, script, style')) continue;
      const actionBtn = el.closest('button, [role="button"]');
      if (actionBtn && actionBtn !== row && row.contains(actionBtn)) continue;
      const hasChildText = Array.from(el.children).some((child) =>
        cleanText(child.innerText || child.textContent || '')
      );
      if (hasChildText) continue;
      const rawText = el.innerText || el.textContent || '';
      const txt = cleanPersonName(rawText);
      if (!txt || isNoiseText(txt) || isMetadataText(txt)) continue;
      if (!/\p{L}/u.test(txt)) continue;
      const tokens = txt.split(/\s+/).filter(Boolean);
      candidates.push({
        text: txt,
        score: (tokens.length >= 2 ? 2 : 1) + (txt.length <= 70 ? 1 : 0),
      });
    }
    candidates.sort((a, b) => b.score - a.score);
    if (candidates.length) return candidates[0].text.slice(0, 90);

    // Intentar extraer nombres de elementos que contienen texto adicional (ej: "Nombre - Me gusta")
    // Buscar textos que empiecen con nombre (2+ palabras, mayúscula inicial)
    for (const el of row.querySelectorAll('span, div, strong, a, p')) {
      if (el.closest('svg, script, style')) continue;
      const actionBtn = el.closest('button, [role="button"]');
      if (actionBtn && actionBtn !== row && row.contains(actionBtn)) continue;
      const rawText = el.innerText || el.textContent || '';
      const cleaned = cleanText(rawText);

      // Patrón para detectar "Nombre Apellido - Me gusta" o similares
      const nameMatch = cleaned.match(/^([A-Z][a-záéíóúñ]+(?:\s+[A-Z][a-záéíóúñ]+)+)/i);
      if (nameMatch) {
        const name = nameMatch[1].trim();
        const finalName = cleanPersonName(name);
        if (!isNoiseText(finalName) && !isMetadataText(finalName) && /\p{L}/u.test(finalName)) {
          return finalName.slice(0, 90);
        }
      }
    }

    return '';
  }

  function inferReactionFromRow(anchor) {
    let node = anchor;
    let foundLike = null;
    for (let depth = 0; depth < 4 && node && node !== document.body; depth++, node = node.parentElement) {
      const anchorsInNode = node.querySelectorAll ? node.querySelectorAll('a[href]').length : 0;
      if (depth > 0 && anchorsInNode > 4) break;
      const labelEls = node.querySelectorAll ? node.querySelectorAll('[aria-label], img[alt], [title]') : [];
      for (const el of labelEls) {
        const label = `${el.getAttribute('aria-label') || ''} ${el.getAttribute('alt') || ''} ${
          el.getAttribute('title') || ''
        }`;
        const type = matchReactionType(label);
        if (!type) continue;
        if (type !== 'LIKE') return type;
        if (!foundLike) foundLike = 'LIKE';
      }
      if (node.getAttribute && node.getAttribute('role') === 'listitem') break;
    }
    return foundLike || 'LIKE';
  }

  // ---------------------------------------------------------------------------
  // Lectura de reacciones de Facebook
  // ---------------------------------------------------------------------------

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
      isReactionHeadingText(s) ||
      STRONG_REACTION_SUMMARY.test(s) ||
      /(^|\b)(reaccionaron|reacted|reacciones|reactions)(\b|$)/i.test(s)
    );
  }

  function hasStrongReactionMarker(root) {
    if (!root) return false;
    const label = cleanText((root.getAttribute && root.getAttribute('aria-label')) || '');
    if (label) {
      if (REACTION_SUMMARY_LABEL_ROOT.test(label) || REACTION_COUNT_WORD.test(label)) return true;
      // Excluir headings que indican "0" reacciones (son filtros, no headings reales)
      if (/reacciones?|reaction/i.test(label) && /\b0\b/.test(label)) return false;
      if (
        /reacci[oó]n|reaction|reaccionaron|reacted/i.test(label) &&
        !/notificaci|notification|comentario|comment/i.test(label)
      ) {
        return true;
      }
    }
    let checked = 0;
    const headings = root.querySelectorAll('[role="heading"], h1, h2, h3, h4, strong');
    for (const h of headings) {
      if (h.closest && h.closest('[role="listitem"]')) continue;
      const txt = cleanText(h.innerText || h.textContent || '');
      if (txt && txt.length <= 120 && isReactionHeadingLike(txt)) return true;
      if (++checked > 60) break;
    }
    let checkedSpans = 0;
    for (const s of root.querySelectorAll('span, div[dir="auto"]')) {
      if (s.closest && s.closest('[role="listitem"]')) continue;
      if (s.children.length > 0) continue;
      const txt = cleanText(s.textContent || '');
      if (txt && txt.length <= 60 && isReactionHeadingText(txt)) return true;
      if (++checkedSpans > 150) break;
    }
    return false;
  }

  function isExcludedSurface(el) {
    if (!el) return true;
    const label = cleanText(el.getAttribute && el.getAttribute('aria-label') || '');
    if (
      /notificaci|notification|mensaje|message|chat|messenger|buscar|search|men[úu]|configuraci|ajustes|settings|calendario|calendar|evento|event/i.test(
        label
      )
    ) {
      return true;
    }
    const role = (el.getAttribute && el.getAttribute('role')) || '';
    if (/^(menu|menubar|navigation|toolbar|tablist)$/i.test(role)) return true;
    const txt = cleanText(el.innerText || el.textContent || '').slice(0, 1500);
    if (
      /\b(notificaciones|notificaci[oó]n|marcar como (no )?le[ií]d|no le[ií]d[ao]s?|ver todo|ver todos|ver todas|anteriores|mensajes|chats|solicitudes de amistad|buscar en facebook)\b/i.test(
        txt
      )
    ) {
      if (role === 'dialog' && hasStrongReactionMarker(el)) return false;
      return true;
    }
    return false;
  }

  function dialogHasReactionHeading(dlg) {
    const label = cleanText(dlg.getAttribute('aria-label') || '');
    if (REACTION_SUMMARY_LABEL_ROOT.test(label) || REACTION_COUNT_WORD.test(label)) return true;
    if (/^(ver qui[eé]n reaccion[oó]|qui[eé]n reaccion[oó]|who reacted)/i.test(label)) return true;
    // Excluir headings que indican "0" reacciones (son filtros, no headings reales)
    if (/reacciones?|reaction/i.test(label) && /\b0\b/.test(label)) return false;
    if (
      /reacci[oó]n|reaction|reaccionaron|reacted/i.test(label) &&
      !/notificaci|notification|comentario|comment/i.test(label)
    ) {
      return true;
    }

    let checked = 0;
    for (const h of dlg.querySelectorAll('[role="heading"], h1, h2, h3, h4')) {
      const txt = cleanText(h.innerText || h.textContent || '');
      if (!txt || txt.length > 120) continue;
      if (isReactionHeadingLike(txt)) return true;
      if (++checked > 120) break;
    }

    let spanChecked = 0;
    for (const h of dlg.querySelectorAll('span, strong, div[dir="auto"]')) {
      if (h.closest && h.closest('[role="listitem"]')) continue;
      const txt = cleanText(h.innerText || h.textContent || '');
      if (!txt || txt.length > 80) continue;
      if (isReactionHeadingText(txt)) return true;
      if (++spanChecked > 300) break;
    }
    return false;
  }

  function hasCommentInput(root) {
    if (!root || !root.querySelector) return false;
    return !!root.querySelector(
      '[contenteditable="true"], textarea, [aria-label*="Escribe un comentario" i], [aria-label*="Write a comment" i], [aria-label*="Añadir un comentario" i], [aria-label*="Add a comment" i]'
    );
  }

  function hasReplyButton(root) {
    if (!root || !root.querySelectorAll) return false;
    return Array.from(root.querySelectorAll('[role="button"], button')).some(isReplyButton);
  }

  function hasReactionRowIndicators(root) {
    if (!root || !root.querySelectorAll) return false;
    let count = 0;
    for (const row of root.querySelectorAll('[role="listitem"]')) {
      const labels = Array.from(row.querySelectorAll('[aria-label], img[alt], [title]'))
        .map((el) => `${el.getAttribute('aria-label') || ''} ${el.getAttribute('alt') || ''} ${el.getAttribute('title') || ''}`)
        .join(' ');
      if (matchReactionType(labels) || /reacci[oó]n|reaction/i.test(labels)) count += 1;
    }
    return count > 0;
  }

  function countProfileLinks(root) {
    if (!root || !root.querySelectorAll) return 0;
    let count = 0;
    for (const a of root.querySelectorAll('a[href], [role="link"][href]')) {
      const url = a.href || a.getAttribute('href') || '';
      const isAbsProfile = isFacebookProfileUrl(url);
      const isRelProfile = isRelativeProfileLink(a);
      if (url && (isAbsProfile || isRelProfile)) count += 1;
    }
    return count;
  }

  function hasReactionHeadingTextOnly(root) {
    if (!root || !root.querySelectorAll) return false;
    let checked = 0;
    for (const h of root.querySelectorAll('[role="heading"], h1, h2, h3, h4, span, strong')) {
      const txt = cleanText(h.innerText || h.textContent || '');
      if (!txt || txt.length > 100) continue;
      if (isReactionHeadingLike(txt)) return true;
      if (++checked > 300) break;
    }
    return false;
  }

  function isReactionDialog(dlg) {
    if (!dlg) return false;
    if (!isVisible(dlg)) return false;
    if (isExcludedSurface(dlg)) return false;
    const label = cleanText(dlg.getAttribute('aria-label') || '');
    const articles = dlg.querySelectorAll('[role="article"]').length;
    const listitems = dlg.querySelectorAll('[role="listitem"]').length;
    const profileLinks = countProfileLinks(dlg);

    // Check for explicit reaction heading/title
    if (dialogHasReactionHeading(dlg)) {
      if (hasCommentInput(dlg) && articles > 0) return false;
      if (articles > 2 && listitems === 0) return false;
      if (hasReplyButton(dlg)) return false;
      return true;
    }

    // Check aria-label for reaction dialog
    if (/^(ver qui[eé]n reaccion[oó]|qui[eé]n reaccion[oó]|who reacted)/i.test(label)) return true;
    if (/reacci[oó]n|reaction/i.test(label) && !/notificaci|notification|comentario|comment/i.test(label)) return true;

    // Check content
    if (/comentario|comment/i.test(label) && !/reacci[oó]n|reaccion|reaction/i.test(label)) return false;
    if (hasCommentInput(dlg)) return false;
    if (hasReplyButton(dlg)) return false;

    // Check for reaction row indicators
    if (hasReactionRowIndicators(dlg)) return true;

    // Check for profile links with listitems - strong indicator of reaction dialog
    if (profileLinks > 0 && articles === 0 && listitems > 0) return true;

    // Check for heading-only dialogs
    if (profileLinks > 0 && articles === 0 && (listitems > 0 || hasReactionHeadingTextOnly(dlg))) {
      return true;
    }

    // Fallback: detect dialogs with profile links and no comments
    if (profileLinks >= 2 && articles === 0 && listitems === 0) {
      // Check for reaction-related text
      const dialogText = cleanText(dlg.innerText || dlg.textContent || '');
      if (/(reacci[oó]n|reaction|les gusta|like|personas que)/i.test(dialogText)) return true;
    }

    return false;
  }

  function getReactionRoots() {
    const roots = new Set();

    document.querySelectorAll('[role="dialog"]').forEach((dlg) => {
      if (isReactionDialog(dlg)) roots.add(dlg);
    });

    document.querySelectorAll('[aria-label]').forEach((el) => {
      const al = cleanText(el.getAttribute('aria-label') || '');
      if (!REACTION_SUMMARY_LABEL_ROOT.test(al) && !REACTION_COUNT_WORD.test(al)) return;
      if (!isVisible(el)) return;
      if (isExcludedSurface(el)) return;
      if (el.closest('[role="article"]')) return;
      if (el.matches('body, main, [role="feed"], [role="main"], [role="banner"], header')) return;
      if (countProfileLinks(el) < 1) return;
      if (el.querySelectorAll('[role="article"]').length > 0) return;
      if (el.querySelector('[contenteditable="true"]')) return;
      if (hasCommentInput(el) || hasReplyButton(el)) return;
      if (el.querySelectorAll('[role="listitem"]').length > 0) {
        roots.add(el);
        return;
      }
      const txt = cleanText(el.innerText || el.textContent || '');
      if (txt.length > 600) return;
      if (el.querySelectorAll('[role="button"], button').length > 12) return;
      roots.add(el);
    });

    document.querySelectorAll('[data-testid="fbReactionsView"]').forEach((el) => {
      if (isVisible(el) && !isExcludedSurface(el)) roots.add(el);
    });

    const arr = Array.from(roots);
    return arr.filter((el) => !arr.some((other) => other !== el && other.contains(el)));
  }

  function hasReactionIconDescendant(el) {
    if (!el || !el.querySelectorAll) return false;
    let checked = 0;
    for (const node of el.querySelectorAll('[aria-label], img[alt], [title], svg title')) {
      const raw = `${node.getAttribute('aria-label') || ''} ${node.getAttribute('alt') || ''} ${
        node.getAttribute('title') || ''
      } ${node.textContent || ''}`;
      if (matchReactionType(raw)) return true;
      if (/reacci[oó]n|reaction/i.test(raw)) return true;
      if (++checked > 30) break;
    }
    return false;
  }

  function getClickableTarget(el) {
    if (!el) return null;
    if (isButtonLike(el)) return el;
    const closest =
      el.closest && el.closest('[role="button"], button, [tabindex="0"], [role="link"]');
    return closest || el;
  }

  function isInsideExcludedLabel(el) {
    let node = el;
    for (let depth = 0; depth < 8 && node && node !== document.body; depth++, node = node.parentElement) {
      const label = cleanText((node.getAttribute && node.getAttribute('aria-label')) || '');
      if (
        label &&
        /notificaci|notification|mensaje|message|chat|messenger|buscar|search|men[úu]|configuraci|ajustes|settings|calendario|calendar/i.test(
          label
        )
      ) {
        return true;
      }
      const role = (node.getAttribute && node.getAttribute('role')) || '';
      if (/^(menu|menubar|navigation|toolbar|tablist)$/i.test(role)) return true;
    }
    return false;
  }

  function isCommentArticle(article) {
    if (!article) return false;
    const label = cleanText((article.getAttribute && article.getAttribute('aria-label')) || '');
    if (/^(comentario|comment|respuesta|reply)\b/i.test(label)) return true;
    if (article.querySelector('[role="article"]')) return false;
    if (!hasReplyButton(article) || hasCommentInput(article)) return false;
    const txt = cleanText(article.innerText || article.textContent || '').slice(0, 400);
    if (/\b(comentar|comment|compartir|share)\b/i.test(txt)) return false;
    return true;
  }

  function isInsideCommentBlock(el) {
    if (!el) return false;
    let node = el;
    for (let depth = 0; depth < 14 && node && node !== document.body; depth++, node = node.parentElement) {
      const label = cleanText((node.getAttribute && node.getAttribute('aria-label')) || '');
      if (/^(comentario|comment|respuesta|reply)\b/i.test(label)) return true;
      if (node.getAttribute && node.getAttribute('role') === 'article') {
        return isCommentArticle(node);
      }
    }
    let p = el.parentElement;
    for (let d = 0; d < 4 && p && p !== document.body; d++, p = p.parentElement) {
      const t = cleanText(p.innerText || p.textContent || '');
      if (t.length > 450) break;
      if (
        /(^|\s)(responder|reply)(\s|$)/i.test(t) &&
        !/(^|\s)(comentar|comment|compartir|share)(\s|$)/i.test(t)
      ) {
        return true;
      }
    }
    return false;
  }

  function getCurrentPostIds() {
    const ids = new Set();
    const u = parseUrl(window.location.href);
    if (!u) return ids;
    for (const key of ['story_fbid', 'fbid', 'v', 'id']) {
      const val = u.searchParams.get(key);
      if (val && /^\d{4,}$/.test(val)) ids.add(val);
    }
    const m = u.pathname.match(/\/(?:posts|videos|reels?|photos?)\/([^/?#]+)/i);
    if (m && m[1] && m[1].length >= 4) ids.add(m[1]);
    return ids;
  }

  function getTargetPostScope() {
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"]')).filter(isVisible);
    for (let i = dialogs.length - 1; i >= 0; i--) {
      const dlg = dialogs[i];
      if (isExcludedSurface(dlg)) continue;
      if (dialogHasReactionHeading(dlg)) continue;
      if (dlg.querySelector('[role="article"]') || dlg.querySelector('[contenteditable="true"]')) {
        return { root: dlg, via: 'modal' };
      }
    }

    const articles = Array.from(document.querySelectorAll('[role="article"]')).filter(
      (a) => isVisible(a) && !isCommentArticle(a) && !isExcludedSurface(a)
    );
    const ids = getCurrentPostIds();
    if (ids.size > 0) {
      const idList = Array.from(ids);
      const match = articles.find((a) => {
        const hrefs = Array.from(a.querySelectorAll('a[href]')).map((x) => x.href || '');
        if (hrefs.some((h) => idList.some((id) => h.includes(id)))) return true;
        const html = a.innerHTML || '';
        return idList.some((id) => id.length >= 5 && html.includes(id));
      });
      if (match) return { root: match, via: 'url-article' };
    }

    if (articles.length > 0) {
      const sorted = articles.slice().sort((a, b) => {
        const ra = a.getBoundingClientRect();
        const rb = b.getBoundingClientRect();
        const va = ra.bottom > 0 && ra.top < window.innerHeight ? 0 : 1;
        const vb = rb.bottom > 0 && rb.top < window.innerHeight ? 0 : 1;
        if (va !== vb) return va - vb;
        return Math.abs(ra.top) - Math.abs(rb.top);
      });
      return { root: sorted[0], via: 'feed-first' };
    }
    return { root: null, via: 'document' };
  }

  function hasReactionContextNearby(target) {
    if (!target) return false;
    let node = target.parentElement;
    for (let depth = 0; depth < 4 && node && node !== document.body; depth++, node = node.parentElement) {
      if (node.getAttribute && node.getAttribute('role') === 'article') break;
      const txt = cleanText(node.innerText || node.textContent || '');
      if (txt.length > 320) break;
      if (/\b(les gusta esto|like this|personas? (reaccionaron|que reaccionaron)|people (who )?reacted|reaccionaron|reacciones|reactions)\b/i.test(txt)) {
        return true;
      }
      const labels = node.querySelectorAll('[aria-label], img[alt], [title], [role="img"]');
      let checked = 0;
      for (const el of labels) {
        if (el === target || target.contains(el)) continue;
        const raw = `${el.getAttribute('aria-label') || ''} ${el.getAttribute('alt') || ''} ${el.getAttribute('title') || ''}`;
        const type = matchReactionType(raw);
        if (type && type !== 'LIKE') return true;
        if (type === 'LIKE' && /reacci[oó]n|reaction/i.test(raw)) return true;
        if (++checked > 20) break;
      }
      const buttons = node.querySelectorAll('[role="button"], button').length;
      if (buttons > 10) break;
    }
    return false;
  }

  function hasNearbySummaryPhrase(target) {
    if (!target) return false;
    const parent = target.parentElement;
    if (!parent) return false;
    const txt = cleanText(parent.innerText || parent.textContent || '');
    if (txt.length > 260) return false;
    return /\b(les gusta esto|like this|personas (mas|más|que reaccionaron)|people (who )?reacted|y \d+ personas m[áa]s|and \d+ others|reaccionaron)\b/i.test(
      txt
    );
  }

  function findReactionSummaryCandidates() {
    const byTarget = new Map();
    const scored = [];
    const scope = getTargetPostScope();
    diagnostic.reactionScope = scope.via;
    const searchRoot = scope.root || document;
    const reactionAction =
      /^(me gusta|like|me encanta|love|me importa|care|me divierte|haha|me asombra|wow|me entristece|sad|me enoja|angry)(\b|:|\s*\(|\s*\d)/i;
    const countOnly = /^\d[\d.,\s]*(?:mil|millones?|k|m|b)?$/i;
    const actionStart = /^(reaccionar|react|comentar|comment|compartir|share|enviar|send)\b/i;

    // Pattern for detecting "X reactions" summary text
    const reactionSummaryPattern = /\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*(reacciones?|reactions?|personas? que reaccionaron|people who reacted|personas que les gusta|likes this)/i;

    const debugSamples = [];

    const consider = (el, isLeafPass = false) => {
      if (!el || !el.isConnected) return;
      if (scope.root && !scope.root.contains(el)) return;
      if (isInsideExcludedLabel(el)) return;
      if (isExcludedSurface(el)) return;
      if (isInsideCommentBlock(el)) return;
      if (el.closest && el.closest('[contenteditable="true"], textarea, script, style, svg')) return;
      // Permitir enlaces de Facebook que sean candidatos de reacciones
      // (pueden tener URLs como /whisper, /reaction, /permalink.php, etc.)
      if (el.closest && el.closest('a[href]')) {
        const anchor = el.closest('a[href]');
        const href = anchor.getAttribute('href') || '';
        const u = parseUrl(href);
        // Si es un enlace de Facebook o TikTok, no filtrar por palabras "reaccion"
        if (u && (isFacebookHost(u) || url.hostname.includes('tiktok.com'))) {
          // Continuar con el procesamiento
        } else if (!/(reaccion|reaction)/i.test(href)) {
          return;
        }
      }
      if (!isVisible(el)) return;

      const target = getClickableTarget(el);
      if (!target || !target.isConnected || isInsideExcludedLabel(target)) return;
      if (scope.root && !scope.root.contains(target)) return;
      if (isInsideCommentBlock(target)) return;
      if (target.querySelectorAll('[role="button"], button').length > 3) return;
      if (target.querySelector && target.querySelector('[contenteditable="true"]')) return;

      const aria = cleanText(el.getAttribute('aria-label') || '');
      const title = cleanText(el.getAttribute('title') || '');
      const targetAria = cleanText((target.getAttribute && target.getAttribute('aria-label')) || '');
      const targetTitle = cleanText((target.getAttribute && target.getAttribute('title')) || '');
      const text = cleanText(el.innerText || el.textContent || '');
      if (text.length > 160) return;
      const combined = `${aria} ${title} ${targetAria} ${targetTitle}`.trim();
      if (!combined && !text) return;
      if (actionStart.test(combined) || actionStart.test(text)) return;

      const targetText = cleanText(target.innerText || target.textContent || '');
      const searchable = `${combined} ${text.length <= 120 ? text : targetText.slice(0, 120)}`;
      const strong = STRONG_REACTION_SUMMARY.test(searchable);
      const countWord = REACTION_COUNT_WORD.test(searchable);
      const icon = hasReactionIconDescendant(el) || hasReactionIconDescendant(target);
      const numericOnly =
        countOnly.test(text) ||
        (el !== target && countOnly.test(targetText)) ||
        countOnly.test(targetText);
      const clickableTarget =
        isButtonLike(target) ||
        target.tagName === 'BUTTON' ||
        (target.getAttribute && target.getAttribute('role') === 'button');
      const abbreviatedCount = /(?:mil|millon|k|m|b)$/i.test(text.trim());
      const nearbyContext = numericOnly && !strong ? hasReactionContextNearby(target) : false;
      const nearbyPhrase = numericOnly && !strong ? hasNearbySummaryPhrase(target) : false;
      const looksLikeCount =
        numericOnly &&
        (icon || nearbyPhrase || (clickableTarget && (abbreviatedCount || nearbyContext)));

      if (!strong && !countWord && !looksLikeCount) {
        if (
          (clickableTarget || isButtonLike(target)) &&
          numericOnly &&
          debugSamples.length < 5
        ) {
          const sample = `${text || targetText || aria}|${aria || targetAria || title}`.slice(0, 100);
          if (!debugSamples.includes(sample)) debugSamples.push(sample);
        }
        return;
      }
      if (reactionAction.test(combined) && !strong && !countWord && !looksLikeCount) return;
      if (reactionAction.test(text) && !strong && !countWord && !looksLikeCount) return;

      let score = 0;
      if (isButtonLike(target)) score += 4;
      if (target.getAttribute && (target.getAttribute('role') === 'button' || target.tagName === 'BUTTON')) {
        score += 3;
      }
      if (target.getAttribute && target.getAttribute('tabindex') === '0') score += 2;
      if (strong && (STRONG_REACTION_SUMMARY.test(combined) || STRONG_REACTION_SUMMARY.test(targetAria))) {
        score += 6;
      } else if (strong) {
        score += 3;
      }
      if (countWord) score += 4;
      if (looksLikeCount) score += 2;
      if (icon) score += 2;
      if (nearbyContext) score += 3;
      if (nearbyPhrase) score += 5;
      if (/\d|ver|see|qui[eé]n|who|personas|people|todas|all|mil|k/i.test(combined)) score += 2;
      if (/^(ver|see|todas|all)\b/i.test(text) || /^(ver|see)\b/i.test(combined)) score += 1;
      if (target.closest && target.closest('[role="article"]')) score += 1;
      if (scope.root && scope.via !== 'document') score += 2;
      if (isLeafPass && !isButtonLike(target) && target === el) score -= 3;

      const existing = byTarget.get(target);
      if (existing) {
        if (score > existing.score) existing.score = score;
        return;
      }
      const item = { el: target, score };
      byTarget.set(target, item);
      scored.push(item);
    };

    const semantic = searchRoot.querySelectorAll(
      '[role="button"], [tabindex], button, [aria-label], [title], [role="link"], a[href], [data-testid], [role="listitem"]'
    );
    for (const el of semantic) consider(el, false);

    const leaves = searchRoot.querySelectorAll('span, div');
    let leafChecked = 0;
    for (const el of leaves) {
      if (el.children.length > 0) continue;
      const txt = cleanText(el.textContent || '');
      if (!txt || txt.length > 60) continue;
      if (
        !STRONG_REACTION_SUMMARY.test(txt) &&
        !REACTION_COUNT_WORD.test(txt) &&
        !countOnly.test(txt)
      ) {
        continue;
      }
      consider(el, true);
      if (++leafChecked > 400) break;
    }

    // Respaldo: frases de resumen ("A 123 personas les gusta esto") cuyo botón
    // clicable es un elemento hermano o el contenedor inmediato.
    for (const el of searchRoot.querySelectorAll('span, div')) {
      if (el.children.length > 2) continue;
      const txt = cleanText(el.textContent || '');
      if (!txt || txt.length > 90) continue;
      if (
        !/^(a\s+)?\d[\d.,\s]*(?:mil|millones?|k|m)?\s*(personas?\s+)?(les gusta esto|like this|reaccionaron|reacted)/i.test(
          txt
        ) &&
        !/^(y\s+\d+\s+personas\s+m[áa]s|and\s+\d+\s+others)\b/i.test(txt)
      ) {
        continue;
      }
      if (isInsideCommentBlock(el)) continue;
      const parent = el.parentElement;
      const target =
        getClickableTarget(el) !== el
          ? getClickableTarget(el)
          : parent &&
            (parent.querySelector('[role="button"], [tabindex="0"], button') ||
              (parent.getAttribute('role') === 'button' ? parent : null) ||
              parent);
      if (!target || !target.isConnected || !isVisible(target)) continue;
      if (scope.root && !scope.root.contains(target)) continue;
      if (isInsideExcludedLabel(target) || isExcludedSurface(target)) continue;
      if (isInsideCommentBlock(target)) continue;
      const existing = byTarget.get(target);
      if (existing) {
        existing.score += 6;
        continue;
      }
      const item = { el: target, score: 4 };
      byTarget.set(target, item);
      scored.push(item);
    }

    // NUEVO: Buscar elementos que muestren texto como "X reacciones" con role="listitem"
    // Esto es común en la vista de reacciones de Facebook
    for (const el of searchRoot.querySelectorAll('[role="listitem"]')) {
      const txt = cleanText(el.textContent || '');
      if (!txt || txt.length > 150) continue;

      // Detectar texto de reacciones con número
      if (!reactionSummaryPattern.test(txt) && !REACTION_COUNT_WORD.test(txt)) continue;

      // Buscar un enlace de perfil cercano o en contenedores visibles
      const container = el.closest('[role="dialog"], [role="feed"], main, body, [role="article"], [role="list"]');
      if (container) {
        const profileLinks = Array.from(container.querySelectorAll('a[href]')).filter((a) => {
          const href = a.href || '';
          return isFacebookProfileUrl(href) || isRelativeProfileLink(a);
        });
        if (profileLinks.length > 0) {
          const target = getClickableTarget(container) || container;
          if (scope.root && !scope.root.contains(target)) continue;
          if (isInsideExcludedLabel(target) || isExcludedSurface(target)) continue;
          const existing = byTarget.get(target);
          if (existing) {
            existing.score += 5;
            continue;
          }
          const item = { el: target, score: 5 };
          byTarget.set(target, item);
          scored.push(item);
        }
      }
    }

    if (debugSamples.length && !scored.length) {
      diagnostic.reactionSummarySamples = debugSamples;
    }

    scored.sort((a, b) => b.score - a.score);
    return scored.slice(0, 8).map((item) => item.el);
  }

  function clickElement(el) {
    if (!el) return false;
    const target = isButtonLike(el) ? el : el.closest('[role="button"], button') || el;
    try {
      try {
        target.scrollIntoView({ block: 'center', inline: 'center' });
      } catch (_) {}
      for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup']) {
        try {
          target.dispatchEvent(
            new MouseEvent(type, { bubbles: true, cancelable: true, view: window, button: 0 })
          );
        } catch (_) {}
      }
      target.click();
      return true;
    } catch (_) {
      try {
        target.dispatchEvent(
          new MouseEvent('click', { bubbles: true, cancelable: true, view: window, button: 0 })
        );
        return true;
      } catch (_) {
        return false;
      }
    }
  }

  async function ensureReactionRoots() {
    let roots = getReactionRoots();
    if (roots.length > 0) {
      diagnostic.reactionDialogOpen = true;
      diagnostic.reactionRoots = roots.length;
      return roots;
    }

    const candidates = findReactionSummaryCandidates();
    diagnostic.reactionSummaryCandidates = candidates.length;
    if (!candidates.length) return [];

    diagnostic.reactionAttemptedOpen = true;
    for (const candidate of candidates) {
      const preVisibleDialogs = new Set(
        Array.from(document.querySelectorAll('[role="dialog"]')).filter(isVisible)
      );
      clickElement(candidate);
      let pendingDialog = null;

      for (let i = 0; i < 16; i++) {
        await sleep(250);
        roots = getReactionRoots();
        if (roots.length > 0) {
          diagnostic.reactionDialogOpen = true;
          diagnostic.reactionRoots = roots.length;
          return roots;
        }
        const newVisibleDialogs = Array.from(
          document.querySelectorAll('[role="dialog"]')
        ).filter((d) => isVisible(d) && !preVisibleDialogs.has(d));
        if (!pendingDialog) {
          pendingDialog =
            newVisibleDialogs.find(
              (dlg) =>
                !isExcludedSurface(dlg) &&
                !hasCommentInput(dlg) &&
                !hasReplyButton(dlg) &&
                dlg.querySelectorAll('[role="article"]').length === 0
            ) || null;
        }
        const newReactionDialog = newVisibleDialogs.find(
          (dlg) =>
            !isExcludedSurface(dlg) &&
            (isReactionDialog(dlg) ||
              (countProfileLinks(dlg) > 0 &&
                dlg.querySelectorAll('[role="article"]').length === 0 &&
                !hasCommentInput(dlg) &&
                !hasReplyButton(dlg)))
        );
        if (newReactionDialog) {
          diagnostic.reactionDialogOpen = true;
          diagnostic.reactionRoots = 1;
          return [newReactionDialog];
        }
      }
      if (pendingDialog && pendingDialog.isConnected) {
        diagnostic.reactionDialogOpen = true;
        diagnostic.reactionRoots = 1;
        return [pendingDialog];
      }
    }
    return [];
  }

  function addReaction(name, url, reactionType) {
    const cleaned = cleanPersonName(name);
    if (!cleaned) return false;
    if (isNoiseText(cleaned) || isMetadataText(cleaned)) return false;

    const profileUrl = url ? String(url).slice(0, 500) : '';
    const nameKey = cleaned.toLowerCase();
    const key = profileUrl ? profileKey(profileUrl, cleaned) : `name:${nameKey}`;
    if (seenReact.has(key)) return false;
    if (!profileUrl && seenReactNames.has(nameKey)) return false;

    seenReact.add(key);
    seenReactNames.add(nameKey);
    diagnostic.reactionCandidates += 1;
    if (reactions.length < 5) addSampleLink(cleaned, profileUrl);

    reactions.push({
      author_name: cleaned.slice(0, 250),
      profile_url: profileUrl || null,
      reaction_type: reactionType || 'LIKE',
    });
    return true;
  }

  const seenReactionElemSignature = new WeakMap();

  function elementSignature(el) {
    return `${el.href || (el.getAttribute && el.getAttribute('href')) || ''}|${cleanText(
      el.textContent || ''
    )}`;
  }

  function collectReactionsFromRoot(root) {
    if (!root) return;

    // Primera pasada: enlaces de perfil directos (URLs absolutas y relativas)
    for (const a of root.querySelectorAll('a[href], [role="link"][href]')) {
      const url = a.href || a.getAttribute('href') || '';
      if (!url) continue;
      // Aceptar URLs absolutas válidas o URLs relativas que podrían ser perfiles
      const isAbsProfile = isFacebookProfileUrl(url);
      const isRelProfile = isRelativeProfileLink(a);
      if (!isAbsProfile && !isRelProfile) continue;
      const sig = elementSignature(a);
      if (seenReactionElemSignature.get(a) === sig) continue;
      const name = chooseNameText(a);
      if (!name) continue;
      seenReactionElemSignature.set(a, sig);
      addReaction(name, url, inferReactionFromRow(a));
    }

    // Algunos diálogos usan role="link" sin href (navegación SPA de Facebook).
    for (const a of root.querySelectorAll('[role="link"]:not([href])')) {
      if (a.closest('a[href]')) continue;
      if (a.querySelector('a[href]')) continue;
      const sig = elementSignature(a);
      if (seenReactionElemSignature.get(a) === sig) continue;
      const name = chooseNameText(a);
      if (!name) continue;
      seenReactionElemSignature.set(a, sig);
      addReaction(name, '', inferReactionFromRow(a));
    }

    // Respaldo: filas de reacción que no envuelven el nombre en un <a> con href de perfil.
    // Buscar un enlace de perfil no procesado (uno por fila) para evitar duplicados.
    const rows = root.querySelectorAll(
      '[role="listitem"], [role="list"] > div, [role="list"] > li'
    );
    for (const row of rows) {
      // Verificar si esta fila ya fue procesada
      const sig = elementSignature(row);
      if (seenReactionElemSignature.get(row) === sig) continue;
      seenReactionElemSignature.set(row, sig);

      // Buscar enlace de perfil dentro de la fila que no esté ya procesado
      const allProfileLinksInRow = Array.from(
        row.querySelectorAll('a[href], [role="link"][href]')
      ).filter((a) => {
        const href = a.href || a.getAttribute('href') || '';
        return isFacebookProfileUrl(href) || isRelativeProfileLink(a);
      });

      const profileLinkInRow = allProfileLinksInRow.find((a) => {
        const linkSig = elementSignature(a);
        return seenReactionElemSignature.get(a) !== linkSig;
      });

      if (profileLinkInRow) {
        const name = chooseNameText(profileLinkInRow);
        if (!name) {
          // Si no pudimos extraer nombre del enlace, intentar con texto de la fila
          const nameFromText = chooseNameFromRow(row);
          if (nameFromText) {
            addReaction(nameFromText, '', inferReactionFromRow(row));
          }
        } else {
          const url = profileLinkInRow.href || profileLinkInRow.getAttribute('href') || '';
          addReaction(name, url, inferReactionFromRow(row));
        }
        continue;
      }

      // Si no hay enlace de perfil directo en la fila, extraer nombre del texto de la fila
      // Priorizar nombres contenidos en spans/divs hermanos o en la propia fila
      const nameFromText = chooseNameFromRow(row);
      if (nameFromText) {
        addReaction(nameFromText, '', inferReactionFromRow(row));
        continue;
      }

      // Último recurso: buscar enlaces de perfil en el contenedor padre
      // pero excluir los que ya fueron procesados como parte de otra fila
      const container = row.closest('[role="dialog"], [role="feed"], main, body, [role="article"], [role="list"]');
      if (container) {
        const containerProfileLinks = Array.from(container.querySelectorAll('a[href]')).filter((a) => {
          const href = a.href || '';
          return isFacebookProfileUrl(href) || isRelativeProfileLink(a);
        });
        // Buscar un enlace de perfil que no esté ya procesado
        for (const link of containerProfileLinks) {
          const sig = elementSignature(link);
          if (seenReactionElemSignature.get(link) === sig) continue;
          seenReactionElemSignature.set(link, sig);
          const name = chooseNameText(link);
          if (name) {
            const url = link.href || link.getAttribute('href') || '';
            addReaction(name, url, inferReactionFromRow(row));
            break; // Solo procesar un enlace por fila
          }
        }
      }
    }
  }

  function dispatchWheel(el, deltaY) {
    if (!el) return;
    try {
      el.dispatchEvent(
        new WheelEvent('wheel', {
          bubbles: true,
          cancelable: true,
          deltaY,
          deltaMode: 0,
          view: window,
        })
      );
    } catch (_) {}
  }

  function findScrollable(root) {
    if (!root) return null;
    const candidates = [
      root,
      ...root.querySelectorAll('div, ul, ol, section, [role="feed"], [role="list"], [role="listbox"]'),
    ];
    let best = null;
    let bestScore = -1;
    const seen = new Set();
    for (const el of candidates) {
      if (!el || seen.has(el)) continue;
      seen.add(el);
      if (el === document.body || el === document.documentElement) continue;
      if (!isVisible(el)) continue;
      const clientHeight = el.clientHeight || 0;
      if (clientHeight < 50) continue;
      let overflowY = '';
      let overflow = '';
      try {
        const style = getComputedStyle(el);
        overflowY = style.overflowY || '';
        overflow = style.overflow || '';
      } catch (_) {
        overflowY = '';
        overflow = '';
      }
      if (!/(auto|scroll|overlay)/i.test(overflowY) && !/(auto|scroll|overlay)/i.test(overflow)) {
        continue;
      }
      const scrollHeight = el.scrollHeight || 0;
      const delta = scrollHeight - clientHeight;
      let score = 0;
      if (delta > 10) score += 1000000 + delta;
      else if (scrollHeight >= clientHeight && el === root) score += 100 + scrollHeight;
      else continue;
      const area = (el.clientWidth || 0) * clientHeight;
      score += Math.min(area / 1000, 500);
      if (score > bestScore) {
        bestScore = score;
        best = el;
      }
    }
    if (best) return best;

    // Respaldo: contenedor visible con desbordamiento real aunque no declare overflow.
    let fallback = null;
    let fallbackDelta = 0;
    for (const el of candidates) {
      if (!el || el === document.body || !isVisible(el)) continue;
      const delta = (el.scrollHeight || 0) - (el.clientHeight || 0);
      if (delta > fallbackDelta) {
        fallbackDelta = delta;
        fallback = el;
      }
    }
    return fallback;
  }

  function clickLoadMoreReactions(root) {
    if (!root) return false;
    const re =
      /^(ver (m[áa]s|todas las|m[áa]s reacciones|reacciones|qui[eé]n reaccion[oó])|mostrar (m[áa]s|todas)|cargar (m[áa]s|reacciones)|m[áa]s reacciones|see (more|all)( reactions)?|load more|show more|more reactions|view more)$/i;
    for (const btn of root.querySelectorAll('[role="button"], button, [role="link"], a')) {
      if (!isVisible(btn)) continue;
      if (isExcludedSurface(btn)) continue;
      const txt = cleanText(btn.innerText || btn.textContent || '');
      const al = cleanText(btn.getAttribute('aria-label') || '');
      if (txt.length > 90) continue;
      if (!re.test(txt) && !re.test(al)) continue;
      if (clickElement(btn)) {
        diagnostic.reactionLoadMoreClicks += 1;
        return true;
      }
    }
    return false;
  }

  async function collectReactionsFromRoots(roots) {
    const collectAll = () => {
      for (const root of roots) collectReactionsFromRoot(root);
    };

    collectAll();

    for (const root of roots) {
      let sc = findScrollable(root);
      if (!sc) {
        dispatchWheel(root, Math.max(Math.floor((root.clientHeight || 400) * 0.8), 300));
        await sleep(350);
        collectAll();
        if (clickLoadMoreReactions(root)) {
          await sleep(700);
          collectAll();
        }
        sc = findScrollable(root);
        if (!sc) continue;
      }

      let idle = 0;
      let stuck = 0;
      let lastScrollHeight = sc.scrollHeight || 0;
      const startedAt = Date.now();
      const maxMs = 120000;
      const maxSteps = 800;

      for (let step = 0; step < maxSteps && Date.now() - startedAt < maxMs; step++) {
        diagnostic.reactionScrollSteps += 1;
        const beforeCount = reactions.length;
        const beforeTop = sc.scrollTop || 0;
        const viewport = sc.clientHeight || root.clientHeight || 500;
        const amount = Math.max(Math.floor(viewport * 0.88), 240);
        sc.scrollTop = beforeTop + amount;
        dispatchWheel(sc, amount);
        try {
          sc.dispatchEvent(new Event('scroll', { bubbles: true }));
        } catch (_) {}

        await sleep(150);
        collectAll();

        const afterTop = sc.scrollTop || 0;
        const currentHeight = sc.scrollHeight || 0;
        const atBottom = afterTop + (sc.clientHeight || 0) >= currentHeight - 8;
        if (atBottom) {
          stuck = 0;
          await sleep(520);
          collectAll();
          if (reactions.length === beforeCount && currentHeight === lastScrollHeight) {
            if (clickLoadMoreReactions(root)) {
              await sleep(700);
              collectAll();
              idle = 0;
              lastScrollHeight = sc.scrollHeight || 0;
              continue;
            }
            idle += 1;
            if (idle >= 4) break;
          } else {
            idle = 0;
          }
        } else {
          idle = 0;
          const moved = afterTop > beforeTop + 1;
          if (!moved && reactions.length === beforeCount && currentHeight === lastScrollHeight) {
            stuck += 1;
            if (stuck >= 3) break;
          } else {
            stuck = 0;
          }
        }
        lastScrollHeight = currentHeight;
      }
    }

    collectAll();
  }

  function collectReactionSummaryFallback() {
    if (reactions.length > 0) return;
    const candidates = new Set();

    // Buscar elementos con texto de reacciones que contengan nombres
    document.querySelectorAll('div, span, [role="listitem"]').forEach((el) => {
      if (!isVisible(el)) return;
      if (isExcludedSurface(el)) return;
      if (isInsideCommentBlock(el)) return;
      const text = cleanText(el.textContent || '');
      if (!text || text.length > 260) return;

      // Detectar texto de reacciones
      if (!/(les gusta esto|like this|reaccion[oó]|reacted|reaccionaron|\d[\d.,\s]*(?:mil|millones?|k|m|b)?\s*personas?|people (\d+ )?(who )?liked)/i.test(text)) return;

      // Buscar enlaces de perfil dentro del elemento o su contenedor
      const container = el.closest('[role="dialog"], [role="feed"], main, body, [role="article"]') || document;
      const profileLinksInContainer = Array.from(container.querySelectorAll('a[href]')).filter((a) => {
        const href = a.href || '';
        return isFacebookProfileUrl(href) || isRelativeProfileLink(a);
      });
      if (profileLinksInContainer.length === 0) return;

      candidates.add(el);
    });

    // También buscar por contenedores con múltiples enlaces de perfil
    document.querySelectorAll('[role="dialog"], [role="feed"]').forEach((el) => {
      if (!isVisible(el)) return;
      if (isExcludedSurface(el)) return;
      if (isInsideCommentBlock(el)) return;
      if (isInsideCommentBlock(el)) return;

      const profileLinks = Array.from(el.querySelectorAll('a[href]')).filter((a) => {
          const href = a.href || '';
          return isFacebookProfileUrl(href) || isRelativeProfileLink(a);
        });
      if (profileLinks.length > 0 && el.querySelectorAll('[role="listitem"], [role="article"]').length > 0) {
        candidates.add(el);
      }
    });

    const sorted = Array.from(candidates).sort(
      (a, b) => (a.textContent || '').length - (b.textContent || '').length
    );
    for (const el of sorted.slice(0, 20)) {
      collectReactionsFromRoot(el);
      if (reactions.length > 0) break;
    }

    // Último recurso: buscar directamente en role="listitem" del documento
    if (reactions.length === 0) {
      for (const row of document.querySelectorAll('[role="listitem"]')) {
        if (!isVisible(row)) continue;
        if (isExcludedSurface(row)) continue;
        collectReactionsFromRoot(row);
        if (reactions.length > 0) break;
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Lectura de comentarios de Facebook
  // ---------------------------------------------------------------------------

  function authorFromLabel(label) {
    const txt = cleanText(
      String(label || '')
        .replace(/^(comentario|comment|respuesta|reply)\s*(de|by|from)?\s*:?\s*/i, '')
        .replace(/\s*[·•].*$/, '')
        .replace(
          /\s+(hace\s+)?\d+\s*(seg|segundo|segundos|s|min|minuto|minutos|h|hr|hrs|hora|horas|d|día|días|sem|semana|semanas|mes|meses|año|años|m|w|y|day|days|hour|hours|week|weeks|month|months|year|years|minute|minutes|second|seconds)\b.*$/i,
          ''
        )
    );
    if (isNoiseText(txt)) return null;
    return { name: txt.slice(0, 250), url: '' };
  }

  function pickAuthorLink(container) {
    for (const a of container.querySelectorAll('a[href]')) {
      const txt = cleanText(a.innerText || a.textContent || '');
      const url = a.href || '';
      addSampleLink(txt, url);
      if (isNoiseText(txt)) continue;
      const isAbsProfile = isFacebookProfileUrl(url);
      const isRelProfile = isRelativeProfileLink(a);
      if (!isAbsProfile && !isRelProfile) continue;
      return { name: txt.slice(0, 250), url: url.slice(0, 500) };
    }

    for (const el of container.querySelectorAll('[role="link"]')) {
      if (el.tagName === 'A') continue;
      const txt = cleanText(el.innerText || el.textContent || '');
      if (isNoiseText(txt)) continue;
      return { name: txt.slice(0, 250), url: '' };
    }
    return null;
  }

  function hasProfileLink(root) {
    for (const a of root.querySelectorAll('a[href]')) {
      const txt = cleanText(a.innerText || a.textContent || '');
      if (isNoiseText(txt)) continue;
      const href = a.href || '';
      if (isFacebookProfileUrl(href) || isRelativeProfileLink(a)) return true;
    }
    return false;
  }

  function buildCommentRoots() {
    const roots = new Set();
    const commentLabel = (label) => /^(comentario|comment|respuesta|reply)\b/i.test(label || '');

    document.querySelectorAll('[role="article"]').forEach((art) => {
      const label = art.getAttribute('aria-label') || '';
      if (commentLabel(label)) {
        roots.add(art);
        return;
      }
      const hasReply = Array.from(art.querySelectorAll('[role="button"], button')).some(
        isReplyButton
      );
      if (hasReply) roots.add(art);
    });

    document.querySelectorAll('[aria-label]').forEach((el) => {
      const label = el.getAttribute('aria-label') || '';
      if (!commentLabel(label)) return;
      if (el.closest('[role="article"]')) return;
      roots.add(el);
    });

    // Respaldo para Reels / paneles de comentarios sin role="article":
    // se parte del botón "Responder" y se sube hasta el contenedor del comentario.
    for (const btn of document.querySelectorAll('[role="button"], button')) {
      if (!isReplyButton(btn)) continue;
      let insideKnown = false;
      for (const r of roots) {
        if (r.contains(btn)) {
          insideKnown = true;
          break;
        }
      }
      if (insideKnown) continue;

      let node = btn.parentElement;
      let best = null;
      for (
        let depth = 0;
        depth < 10 && node && node !== document.body && node !== document.documentElement;
        depth++
      ) {
        const replyCount = Array.from(
          node.querySelectorAll('[role="button"], button')
        ).filter(isReplyButton).length;
        if (replyCount > 1) break;
        const txtLen = (node.innerText || node.textContent || '').trim().length;
        if (txtLen > 1500) break;
        if (hasProfileLink(node) && txtLen > 0) best = node;
        node = node.parentElement;
      }
      if (best) roots.add(best);
    }

    return Array.from(roots);
  }

  function extractCommentText(root, author) {
    const textEls = Array.from(
      root.querySelectorAll('div[dir="auto"], span[dir="auto"]')
    ).filter((el) => {
      const parent = el.parentElement;
      return !(parent && parent.closest('div[dir="auto"], span[dir="auto"]'));
    });

    const parts = [];
    for (const el of textEls) {
      const txt = cleanText(el.innerText || el.textContent || '');
      if (!txt) continue;
      if (txt === author.name) continue;
      if (isNoiseCommentText(txt)) continue;
      const link = el.closest('a[href]');
      if (link) {
        const linkHref = link.href || '';
        const isAbsProfile = isFacebookProfileUrl(linkHref);
        const isRelProfile = isRelativeProfileLink(link);
        if (!isAbsProfile && !isRelProfile) {
          const linkTxt = cleanText(link.innerText || link.textContent || '');
          if (linkTxt === txt) continue;
        }
      }
      parts.push(txt);
    }

    let commentText = cleanText(parts.join(' '));
    if (commentText) return commentText.slice(0, 4000);

    // Respaldo: nodos de texto hoja fuera de botones y enlaces de perfil.
    try {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      const chunks = [];
      let node;
      while ((node = walker.nextNode())) {
        const parent = node.parentElement;
        if (!parent) continue;
        if (parent.closest('button, [role="button"], a[href], script, style, svg')) continue;
        const txt = cleanText(node.textContent || '');
        if (!txt || txt === author.name) continue;
        if (isNoiseCommentText(txt)) continue;
        chunks.push(txt);
      }
      commentText = cleanText(chunks.join(' '));
    } catch (_) {
      commentText = '';
    }
    return commentText.slice(0, 4000);
  }

  function collectComments() {
    let blocks = 0;
    let withAuthor = 0;
    const roots = buildCommentRoots();

    for (const root of roots) {
      if (!isVisible(root)) continue;
      const label = root.getAttribute('aria-label') || '';
      const commentLabel = /^(comentario|comment|respuesta|reply)\b/i.test(label);
      const hasReply = Array.from(root.querySelectorAll('[role="button"], button')).some(
        isReplyButton
      );
      if (!commentLabel && !hasReply) continue;

      blocks += 1;
      let author = pickAuthorLink(root);
      if (!author && commentLabel) author = authorFromLabel(label);
      if (!author) continue;
      withAuthor += 1;

      const text = extractCommentText(root, author);
      if (!text) continue;

      const key = `${author.name.toLowerCase()}|${text.slice(0, 160)}`;
      if (seenComm.has(key)) continue;
      seenComm.add(key);
      comments.push({
        author_name: author.name,
        profile_url: author.url,
        comment_text: text,
      });
    }

    return { blocks, withAuthor };
  }

  // ---------------------------------------------------------------------------
  // Lectura de comentarios de TikTok
  // ---------------------------------------------------------------------------

  async function collectTikTokComments() {
    await sleep(500);

    const itemSelectors = [
      '[data-e2e="comment-item"]',
      '[data-e2e="comment-item"] [data-e2e="comment-item"]',
      '[class*="comment-item"]',
      '[class*="CommentItem"]',
    ];

    let items = [];
    for (const sel of itemSelectors) {
      const found = Array.from(document.querySelectorAll(sel));
      if (found.length > 0) {
        items = found;
        break;
      }
    }

    let blocks = 0;

    for (const item of items) {
      if (!isVisible(item)) continue;
      blocks += 1;

      let authorName = '';
      let profileUrl = '';

      const usernameSelectors = [
        '[data-e2e="comment-username-1"]',
        '[data-e2e="comment-username-2"]',
        '[data-e2e^="comment-username"]',
      ];
      for (const sel of usernameSelectors) {
        const el = item.querySelector(sel);
        if (!el) continue;
        const name = cleanText(el.innerText || el.textContent || '');
        if (!name || isNoiseText(name)) continue;
        authorName = name;
        const parentLink = el.closest('a[href]');
        if (parentLink) profileUrl = parentLink.href || '';
        break;
      }

      if (!profileUrl) {
        const profileLinks = Array.from(item.querySelectorAll('a[href*="/@"]'));
        const matching = profileLinks.find(
          (a) => cleanText(a.innerText || a.textContent || '').toLowerCase() === authorName.toLowerCase()
        );
        const chosen = matching || profileLinks[0];
        if (chosen) profileUrl = chosen.href || '';
      }

      if (!authorName) {
        for (const a of item.querySelectorAll('a[href*="/@"]')) {
          const name = cleanText(a.innerText || a.textContent || '');
          if (!name || isNoiseText(name)) continue;
          authorName = name;
          profileUrl = a.href || '';
          break;
        }
      }

      if (!authorName) continue;

      let commentText = '';
      const textSelectors = [
        '[data-e2e="comment-level-1"]',
        '[data-e2e="comment-text"]',
        '[class*="comment-text"]',
        '[class*="CommentText"]',
      ];
      for (const sel of textSelectors) {
        for (const el of item.querySelectorAll(sel)) {
          const txt = cleanText(el.innerText || el.textContent || '');
          if (!txt || txt === authorName) continue;
          if (isNoiseCommentText(txt)) continue;
          commentText = txt;
          break;
        }
        if (commentText) break;
      }

      if (!commentText) {
        const parts = [];
        const textEls = Array.from(item.querySelectorAll('[dir="auto"]')).filter((el) => {
          const parent = el.parentElement;
          return !(parent && parent.closest('[dir="auto"]'));
        });
        for (const el of textEls) {
          const txt = cleanText(el.innerText || el.textContent || '');
          if (!txt || txt === authorName) continue;
          if (isNoiseCommentText(txt)) continue;
          if (el.closest('button, [role="button"], a[href]')) continue;
          parts.push(txt);
        }
        commentText = cleanText(parts.join(' '));
      }

      if (!commentText) continue;

      const safeName = cleanText(authorName).slice(0, 250);
      const safeText = commentText.slice(0, 4000);
      const key = `${safeName.toLowerCase()}|${safeText.slice(0, 160)}`;
      if (seenComm.has(key)) continue;
      seenComm.add(key);
      comments.push({
        author_name: safeName,
        profile_url: (profileUrl || '').slice(0, 500),
        comment_text: safeText,
      });
    }

    diagnostic.commentBlocks = blocks;
    diagnostic.commentBlocksWithAuthor = comments.length;
  }

  // ---------------------------------------------------------------------------
  // Flujo principal
  // ---------------------------------------------------------------------------

  let result;
  try {
    if (platform === 'FACEBOOK') {
      try {
        const roots = await ensureReactionRoots();
        if (roots.length > 0) {
          await collectReactionsFromRoots(roots);
        }
        if (reactions.length === 0) {
          collectReactionSummaryFallback();
        }
      } catch (err) {
        console.warn('Error al extraer reacciones de Facebook:', err);
        diagnostic.reactionError = String(err && err.message ? err.message : err);
      }
      diagnostic.reactionLinks = reactions.length;

      try {
        const stats = collectComments();
        diagnostic.commentBlocks = stats.blocks;
        diagnostic.commentBlocksWithAuthor = stats.withAuthor;
      } catch (err) {
        console.warn('Error al extraer comentarios de Facebook:', err);
        diagnostic.commentError = String(err && err.message ? err.message : err);
      }
    } else if (platform === 'TIKTOK') {
      try {
        await collectTikTokComments();
      } catch (err) {
        console.warn('Error al extraer comentarios de TikTok:', err);
        diagnostic.commentError = String(err && err.message ? err.message : err);
      }
      // TikTok no expone en el DOM los nombres de quienes reaccionaron.
      diagnostic.reactionLinks = reactions.length;
    } else {
      diagnostic.supported = false;
      diagnostic.error =
        'Sitio no soportado. Abre una publicación de Facebook o un video de TikTok.';
    }

    diagnostic.dialogs = document.querySelectorAll('[role="dialog"]').length;
    diagnostic.sampleLinks = diagnostic.sampleLinks.slice(0, 4);

    result = {
      post_url: href,
      post_title: document.title || `Publicación ${platform}`,
      platform,
      reactions,
      comments,
      diagnostic,
    };
  } catch (err) {
    console.error('Error en extracción de datos:', err);
    result = {
      post_url: href,
      post_title: document.title || 'Publicación',
      platform,
      reactions,
      comments,
      diagnostic: {
        ...diagnostic,
        dialogs: document.querySelectorAll('[role="dialog"]').length,
        reactionLinks: reactions.length,
        commentBlocks: comments.length,
        error: String(err && err.message ? err.message : err),
      },
    };
  }

  return result;
};
