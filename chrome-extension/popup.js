const loginBox = document.getElementById('loginBox');
const captureBox = document.getElementById('captureBox');
const apiUrlInput = document.getElementById('apiUrl');
const emailInput = document.getElementById('email');
const passwordInput = document.getElementById('password');
const loginBtn = document.getElementById('loginBtn');
const captureBtn = document.getElementById('captureBtn');
const logoutBtn = document.getElementById('logoutBtn');
const connectedHost = document.getElementById('connectedHost');
const statusMsg = document.getElementById('statusMsg');
const resultBox = document.getElementById('resultBox');

const REACTION_LABELS = {
  LIKE: 'Me gusta',
  LOVE: 'Me encanta',
  CARE: 'Me importa',
  HAHA: 'Me divierte',
  WOW: 'Me asombra',
  SAD: 'Me entristece',
  ANGRY: 'Me enoja',
};

function showStatus(msg, type = 'info') {
  statusMsg.textContent = msg;
  statusMsg.className = `status ${type}`;
}

function reactionLabel(type) {
  const key = String(type || 'LIKE').toUpperCase();
  return REACTION_LABELS[key] ? `${REACTION_LABELS[key]} (${key})` : key;
}

function clearResults() {
  if (!resultBox) return;
  resultBox.textContent = '';
  resultBox.style.display = 'none';
}

function appendResultSection(title, warn = false) {
  const section = document.createElement('div');
  section.className = 'result-section';
  const heading = document.createElement('div');
  heading.className = `result-title${warn ? ' warn' : ''}`;
  heading.textContent = title;
  section.appendChild(heading);
  resultBox.appendChild(section);
  return section;
}

function appendResultItem(section, name, badge, meta, extraClass = '') {
  const item = document.createElement('div');
  item.className = `result-item${extraClass ? ` ${extraClass}` : ''}`;
  const nameEl = document.createElement('div');
  nameEl.className = 'result-name';
  nameEl.textContent = name;
  if (badge) {
    const badgeEl = document.createElement('span');
    badgeEl.className = 'result-badge';
    badgeEl.textContent = badge;
    nameEl.appendChild(badgeEl);
  }
  item.appendChild(nameEl);
  if (meta) {
    const metaEl = document.createElement('div');
    metaEl.className = 'result-meta';
    metaEl.textContent = meta;
    item.appendChild(metaEl);
  }
  section.appendChild(item);
  return item;
}

function appendResultNote(section, text) {
  const note = document.createElement('div');
  note.className = 'result-note';
  note.textContent = text;
  section.appendChild(note);
}

function renderCaptureResult(body, payload, diagnostic) {
  if (!resultBox) return;
  clearResults();

  const matchedReactions = Array.isArray(body.matched_employees) ? body.matched_employees : [];
  const matchedComments = Array.isArray(body.matched_comment_employees)
    ? body.matched_comment_employees
    : [];
  const unmatched = Array.isArray(body.unmatched_names) ? body.unmatched_names : [];
  const ambiguous = Array.isArray(body.ambiguous_names) ? body.ambiguous_names : [];
  const capturedReactions = Array.isArray(payload.reactions) ? payload.reactions : [];
  const capturedComments = Array.isArray(payload.comments) ? payload.comments : [];
  const reactionsMatched = Number(body.reactions_matched || 0);
  const commentsMatched = Number(body.comments_matched || 0);

  if (matchedReactions.length > 0) {
    const section = appendResultSection(
      `Funcionarios que reaccionaron (${matchedReactions.length})`
    );
    for (const item of matchedReactions) {
      const name = item.full_name || item.employee_id || 'Funcionario';
      const metaParts = [item.department, item.match_reason, item.match_score].filter(
        (v) => v !== undefined && v !== null && v !== ''
      );
      appendResultItem(
        section,
        name,
        reactionLabel(item.reaction_type),
        metaParts.join(' · '),
        'result-reaction'
      );
    }
  } else if (capturedReactions.length > 0 && reactionsMatched === 0) {
    const section = appendResultSection(
      `Reacciones capturadas sin coincidencia en el padrón (${capturedReactions.length})`,
      true
    );
    appendResultNote(
      section,
      `Se detectaron ${capturedReactions.length} reacciones en la página, pero ninguna coincidió con los funcionarios activos.`
    );
    const names = unmatched.length
      ? unmatched
      : capturedReactions.map((r) => r.author_name).filter(Boolean);
    if (names.length) {
      appendResultNote(
        section,
        `Nombres detectados (muestra): ${names.slice(0, 10).join(', ')}${names.length > 10 ? '…' : ''}`
      );
    }
  } else if (capturedReactions.length > 0 && reactionsMatched > 0 && !Array.isArray(body.matched_employees)) {
    const section = appendResultSection(
      `Reacciones de funcionarios detectadas (${reactionsMatched})`
    );
    appendResultNote(
      section,
      'El servidor confirmó coincidencias, pero no devolvió el detalle nominal en esta respuesta.'
    );
  }

  if (matchedComments.length > 0) {
    const section = appendResultSection(
      `Funcionarios que comentaron (${matchedComments.length})`
    );
    for (const item of matchedComments) {
      const name = item.full_name || item.employee_id || 'Funcionario';
      const metaParts = [item.department, item.match_reason, item.match_score].filter(
        (v) => v !== undefined && v !== null && v !== ''
      );
      const commentText = String(item.comment_text || '').trim();
      const preview = commentText.length > 140 ? `${commentText.slice(0, 140)}…` : commentText;
      const itemEl = appendResultItem(section, name, 'COMENTARIO', metaParts.join(' · '));
      if (preview) {
        const quote = document.createElement('div');
        quote.className = 'result-note';
        quote.textContent = `"${preview}"`;
        itemEl.appendChild(quote);
      }
    }
  }

  if (ambiguous.length > 0) {
    const section = appendResultSection(
      `Nombres ambiguos que requieren revisión manual (${ambiguous.length})`,
      true
    );
    appendResultNote(
      section,
      `${ambiguous.slice(0, 10).join(', ')}${ambiguous.length > 10 ? '…' : ''}`
    );
  }

  if (unmatched.length > 0 && (matchedReactions.length > 0 || reactionsMatched > 0)) {
    const section = appendResultSection(
      `Otras reacciones sin coincidencia en el padrón (${unmatched.length})`,
      true
    );
    appendResultNote(
      section,
      `${unmatched.slice(0, 10).join(', ')}${unmatched.length > 10 ? '…' : ''}`
    );
  }

  if (
    capturedReactions.length === 0 &&
    String(diagnostic.platform || '').toUpperCase() === 'FACEBOOK'
  ) {
    const section = appendResultSection('Diagnóstico de reacciones', true);
    const buttonInfo = diagnostic.reactionAttemptedOpen
      ? `se intentó abrir (${diagnostic.reactionSummaryCandidates || 0} candidatos)`
      : 'no se encontró el botón de reacciones';
    let sampleHint = '';
    if (
      Array.isArray(diagnostic.reactionSummarySamples) &&
      diagnostic.reactionSummarySamples.length > 0
    ) {
      sampleHint = ` Botones numéricos descartados (muestra): ${diagnostic.reactionSummarySamples
        .slice(0, 3)
        .join(' | ')}.`;
    }
    const scopeLabels = {
      modal: 'ventana de publicación abierta',
      'url-article': 'publicación del enlace actual',
      'feed-first': 'primer post visible',
      document: 'toda la página',
    };
    const scopeLabel =
      scopeLabels[diagnostic.reactionScope] || diagnostic.reactionScope || 'toda la página';
    appendResultNote(
      section,
      `Ámbito del post: ${scopeLabel}; botón de reacciones: ${buttonInfo}; diálogo de reacciones: ${
        diagnostic.reactionDialogOpen ? 'abierto' : 'no detectado'
      }; raíces analizadas: ${diagnostic.reactionRoots || 0}; desplazamientos: ${
        diagnostic.reactionScrollSteps || 0
      }; clics en "ver más": ${diagnostic.reactionLoadMoreClicks || 0}.${sampleHint}`
    );
  }

  if (resultBox.children.length === 0) {
    const section = appendResultSection('Resumen de la captura');
    appendResultNote(
      section,
      `Reacciones capturadas: ${capturedReactions.length} (coincidencias: ${reactionsMatched}); comentarios capturados: ${capturedComments.length} (coincidencias: ${commentsMatched}). Diagnóstico: ${diagnostic.platform || 'desconocido'}, ${diagnostic.dialogs || 0} diálogos, ${diagnostic.reactionLinks || 0} reacciones detectadas, ${diagnostic.commentBlocks || 0} bloques de comentario.`
    );
  }

  resultBox.style.display = 'block';
}

function formatApiError(detail, fallback) {
  if (detail === undefined || detail === null || detail === '') return fallback;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === 'object' && item.msg) {
          const loc = Array.isArray(item.loc) ? item.loc.slice(-1)[0] : '';
          return loc ? `${loc}: ${item.msg}` : item.msg;
        }
        return typeof item === 'string' ? item : JSON.stringify(item);
      })
      .join('; ');
  }
  if (typeof detail === 'object') {
    return detail.message || detail.error || JSON.stringify(detail);
  }
  return String(detail);
}

async function readResponseBody(resp) {
  try {
    const text = await resp.text();
    if (!text) return {};
    try {
      return JSON.parse(text);
    } catch (_) {
      return { detail: text.slice(0, 300) };
    }
  } catch (_) {
    return {};
  }
}

function isSupportedTabUrl(url) {
  try {
    const u = new URL(url);
    return /(^|\.)(facebook\.com|tiktok\.com|fb\.watch)$/i.test(u.hostname);
  } catch (_) {
    return false;
  }
}

function sanitizeCapturePayload(result, fallbackUrl) {
  const reactions = (Array.isArray(result.reactions) ? result.reactions : [])
    .map((r) => ({
      author_name: String((r && r.author_name) || '').trim().slice(0, 250),
      profile_url: r && r.profile_url ? String(r.profile_url).slice(0, 500) : null,
      reaction_type: String((r && r.reaction_type) || 'LIKE').toUpperCase().slice(0, 30),
    }))
    .filter((r) => r.author_name.length > 0);

  const comments = (Array.isArray(result.comments) ? result.comments : [])
    .map((c) => ({
      author_name: String((c && c.author_name) || '').trim().slice(0, 250),
      profile_url: c && c.profile_url ? String(c.profile_url).slice(0, 500) : null,
      comment_text: String((c && c.comment_text) || '').slice(0, 4000),
    }))
    .filter((c) => c.author_name.length > 0);

  const platform = String(result.platform || '').toUpperCase();
  const postUrl = String(result.post_url || fallbackUrl || '').slice(0, 500);

  return {
    post_url: postUrl,
    post_title: result.post_title ? String(result.post_title).slice(0, 500) : null,
    platform: platform === 'TIKTOK' ? 'TIKTOK' : 'FACEBOOK',
    reactions,
    comments,
  };
}

async function init() {
  const stored = await chrome.storage.local.get(['apiUrl', 'token']);
  if (stored.apiUrl) apiUrlInput.value = stored.apiUrl;
  if (stored.token) {
    loginBox.style.display = 'none';
    captureBox.style.display = 'block';
    connectedHost.textContent = stored.apiUrl || 'https://rrss.elalto.gob.bo';
  }
}

loginBtn.addEventListener('click', async () => {
  const base = apiUrlInput.value.trim().replace(/\/+$/, '');
  const email = emailInput.value.trim();
  const password = passwordInput.value;
  if (!base || !email || !password) {
    showStatus('Completa URL, correo y contraseña.', 'err');
    return;
  }

  loginBtn.disabled = true;
  showStatus('Autenticando...', 'info');
  try {
    const resp = await fetch(`${base}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const data = await readResponseBody(resp);
    if (!resp.ok || !data.access_token) {
      throw new Error(formatApiError(data.detail, 'Credenciales inválidas'));
    }
    await chrome.storage.local.set({ apiUrl: base, token: data.access_token });
    loginBox.style.display = 'none';
    captureBox.style.display = 'block';
    connectedHost.textContent = base;
    clearResults();
    showStatus('Sesión conectada. Listo para capturar.', 'ok');
  } catch (err) {
    const msg = /Failed to fetch|NetworkError/i.test(String(err.message || ''))
      ? 'No se pudo conectar con el servidor. Verifica la URL del sistema.'
      : err.message;
    showStatus(`Error al conectar: ${msg}`, 'err');
  } finally {
    loginBtn.disabled = false;
  }
});

logoutBtn.addEventListener('click', async () => {
  await chrome.storage.local.remove(['token']);
  captureBox.style.display = 'none';
  loginBox.style.display = 'block';
  statusMsg.className = 'status';
  clearResults();
});

captureBtn.addEventListener('click', async () => {
  const stored = await chrome.storage.local.get(['apiUrl', 'token']);
  if (!stored.token) {
    showStatus('Sesión expirada. Inicia sesión nuevamente.', 'err');
    return;
  }

  captureBtn.disabled = true;
  clearResults();
  showStatus('Extrayendo reacciones y comentarios de la pestaña...', 'info');

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) throw new Error('No se detectó pestaña activa.');
    if (tab.url && !isSupportedTabUrl(tab.url)) {
      throw new Error(
        'Abre una publicación de Facebook o un video de TikTok antes de capturar.'
      );
    }

    // Inyectar content.js si no está ya inyectado
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ['content.js'],
    });

    // Esperar a que la función esté disponible
    await new Promise((r) => setTimeout(r, 400));

    const injection = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: async () => {
        if (typeof window.__gameaCapturePostData !== 'function') {
          throw new Error('La función de contenido no está disponible después de la inyección.');
        }
        return await window.__gameaCapturePostData();
      },
    });

    const result = injection && injection[0] ? injection[0].result : null;
    if (!result) {
      throw new Error(
        'Error al ejecutar el script de extracción. La función de contenido no retornó datos.'
      );
    }

    const d = result.diagnostic || {};
    if (d.supported === false) {
      throw new Error(d.error || 'La página actual no es compatible con la captura.');
    }

    const payload = sanitizeCapturePayload(result, tab.url);
    const reactions = payload.reactions;
    const comments = payload.comments;

    if (reactions.length === 0 && comments.length === 0) {
      const platformName = d.platform || result.platform || 'desconocido';
      let detail = `Diagnóstico: ${platformName}, ${d.dialogs || 0} diálogos, ${
        d.reactionLinks || 0
      } reacciones y ${d.commentBlocks || 0} bloques de comentario (${
        d.commentBlocksWithAuthor || 0
      } con autor).`;

      if (d.error) detail += ` ${d.error}`;
      if (d.reactionError) detail += ` Error reacciones: ${d.reactionError}.`;
      if (d.commentError) detail += ` Error comentarios: ${d.commentError}.`;

      if (platformName === 'TIKTOK') {
        detail +=
          ' TikTok no expone nombres de reacciones en el DOM y los comentarios solo se leen si el panel de comentarios está abierto.';
      } else if (platformName === 'FACEBOOK') {
        if (d.reactionAttemptedOpen && !d.reactionDialogOpen) {
          detail +=
            ' No se pudo abrir automáticamente el diálogo de reacciones; abre "Ver quién reaccionó" manualmente.';
        } else if (d.reactionDialogOpen) {
          detail += ' El diálogo de reacciones está abierto pero no se encontraron nombres de perfil.';
        }
      }

      const sample =
        Array.isArray(d.sampleLinks) && d.sampleLinks.length
          ? ` Enlaces vistos: ${d.sampleLinks.slice(0, 2).join(' | ')}`
          : '';
      throw new Error(
        `No se detectaron reacciones ni comentarios visibles. ${detail}${sample} ` +
          'Abre la publicación y su panel de reacciones/comentarios, luego vuelve a intentar.'
      );
    }

    showStatus(
      `Enviando ${reactions.length} reacciones y ${comments.length} comentarios al servidor...`,
      'info'
    );

    const requestId = Math.random().toString(36).substring(2, 15);
    const apiResp = await fetch(`${stored.apiUrl}/api/v1/monitoring/hub/auto-capture`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${stored.token}`,
        'X-Request-ID': requestId,
      },
      body: JSON.stringify(payload),
    });

    const body = await readResponseBody(apiResp);
    if (apiResp.status === 401) {
      await chrome.storage.local.remove(['token']);
      clearResults();
      loginBox.style.display = 'block';
      captureBox.style.display = 'none';
      throw new Error(
        `Token inválido o expirado. Detalle: ${formatApiError(
          body.detail,
          'no autorizado'
        )}. Vuelve a iniciar sesión.`
      );
    }
    if (!apiResp.ok) {
      throw new Error(
        formatApiError(body.detail, `Error en el servidor al guardar (HTTP ${apiResp.status}).`)
      );
    }

    const reactionsMatched = body.reactions_matched || 0;
    const commentsMatched = body.comments_matched || 0;
    const citizenSaved = body.citizen_comments_saved || 0;
    let noReactionsHint = '';
    const platformLabel = d.platform || result.platform;
    if (reactions.length > 0) {
      if (reactionsMatched === 0) {
        noReactionsHint = ` (se detectaron ${reactions.length} reacciones, pero ninguna coincide con el padrón)`;
      }
    } else if (platformLabel === 'TIKTOK') {
      noReactionsHint = ' (TikTok no expone nombres de reacciones en el DOM)';
    } else if (platformLabel === 'FACEBOOK') {
      if (!d.reactionAttemptedOpen) {
        noReactionsHint =
          ' (no se capturaron reacciones: no se encontró el botón de reacciones de la publicación)';
      } else if (!d.reactionDialogOpen) {
        noReactionsHint = ` (no se capturaron reacciones: se probaron ${d.reactionSummaryCandidates || 0} botones candidatos pero no se abrió el diálogo de reacciones)`;
      } else {
        noReactionsHint =
          ' (no se capturaron reacciones: el diálogo de reacciones se abrió pero no se encontraron nombres de perfil)';
      }
    }

    const diagInfo = `Diagnóstico: ${d.platform || result.platform}, ${d.dialogs || 0} diálogos, ${
      d.reactionLinks || 0
    } enlaces de reacción, ${d.commentBlocks || 0} bloques de comentario`;
    renderCaptureResult(body, payload, d);
    showStatus(
      `✅ Guardado: ${reactionsMatched} funcionarios con reacción, ${commentsMatched} con comentario y ${citizenSaved} comentarios ciudadanos.${noReactionsHint} (${diagInfo})`,
      'ok'
    );
  } catch (err) {
    showStatus(`❌ ${err.message}`, 'err');
  } finally {
    captureBtn.disabled = false;
  }
});

init();
