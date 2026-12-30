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

const ALIAS_HINT =
  'Si alguno es un funcionario, escribe ese nombre tal cual en su cuenta de Facebook dentro del sistema y repite la captura.';

/** Cómo se reconoció a la persona, en palabras claras. */
function matchLabel(reason) {
  const labels = {
    URL_HANDLE: 'por el enlace de su cuenta',
    HANDLE: 'por el nombre de su cuenta',
    KNOWN_ALIAS: 'por el alias de su cuenta',
  };
  return labels[reason] || (reason ? 'por parecido con su nombre (revisar)' : '');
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
  // Quien llegó sin enlace solo se pudo comparar por nombre: se marca para revisarlo.
  const withoutLink = new Set(capturedReactions.filter((r) => !r.profile_url).map((r) => r.author_name));
  const listNames = (names) => names.map((n) => (withoutLink.has(n) ? `${n} (sin enlace)` : n)).join(', ');
  const reactionsMatched = Number(body.reactions_matched || 0);
  const commentsMatched = Number(body.comments_matched || 0);

  if (matchedReactions.length > 0) {
    const section = appendResultSection(
      `Funcionarios que reaccionaron (${matchedReactions.length})`
    );
    for (const item of matchedReactions) {
      const name = item.full_name || item.employee_id || 'Funcionario';
      const metaParts = [item.department, matchLabel(item.match_reason)].filter(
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
        `Nombres detectados: ${listNames(names)}`
      );
      appendResultNote(section, ALIAS_HINT);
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
      const metaParts = [item.department, matchLabel(item.match_reason)].filter(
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
      ambiguous.join(', ')
    );
  }

  if (unmatched.length > 0 && (matchedReactions.length > 0 || reactionsMatched > 0)) {
    const section = appendResultSection(
      `Otras reacciones sin coincidencia en el padrón (${unmatched.length})`,
      true
    );
    appendResultNote(
      section,
      listNames(unmatched)
    );
    appendResultNote(section, ALIAS_HINT);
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
    await chrome.storage.local.set({ apiUrl: base, token: data.access_token, refreshToken: data.refresh_token || null });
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
  await chrome.storage.local.remove(['token', 'refreshToken']);
  await chrome.storage.session.remove('captureState');
  captureBox.style.display = 'none';
  loginBox.style.display = 'block';
  statusMsg.className = 'status';
  clearResults();
});

captureBtn.addEventListener('click', async () => {
  const stored = await chrome.storage.local.get(['token']);
  if (!stored.token) {
    showStatus('Sesión expirada. Inicia sesión nuevamente.', 'err');
    return;
  }
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id) {
    showStatus('No se detectó pestaña activa.', 'err');
    return;
  }
  captureBtn.disabled = true;
  clearResults();
  showStatus('Iniciando captura...', 'info');
  await chrome.runtime.sendMessage({ type: 'gamea-capture', tabId: tab.id });
});

// La captura corre en background.js: aquí solo se muestra su avance y su resultado.
async function renderState(state) {
  if (!state) return;
  // Sin noticias en 90 s: el proceso se interrumpió (por ejemplo, se cerró Chrome).
  const stale = state.running && Date.now() - state.updatedAt > 90000;
  captureBtn.disabled = Boolean(state.running) && !stale;
  if (stale) {
    showStatus('La captura anterior se interrumpió. Vuelve a intentarlo.', 'err');
    return;
  }
  const warnings = Array.isArray(state.warnings) ? state.warnings : [];
  showStatus([state.message, ...warnings.map((w) => `⚠️ ${w}`)].join('\n'), state.kind || 'info');
  if (state.result) renderCaptureResult(state.result.body, state.result.payload, state.result.diagnostic);
  const { token } = await chrome.storage.local.get(['token']);
  if (!token) {
    loginBox.style.display = 'block';
    captureBox.style.display = 'none';
  }
}

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === 'session' && changes.captureState) renderState(changes.captureState.newValue);
});

init().then(async () => {
  const { captureState } = await chrome.storage.session.get('captureState');
  renderState(captureState);
});
