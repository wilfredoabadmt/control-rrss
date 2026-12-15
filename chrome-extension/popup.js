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

function showStatus(msg, type = 'info') {
  statusMsg.textContent = msg;
  statusMsg.className = `status ${type}`;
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
    const data = await resp.json();
    if (!resp.ok || !data.access_token) {
      throw new Error(data.detail || 'Credenciales inválidas');
    }
    await chrome.storage.local.set({ apiUrl: base, token: data.access_token });
    loginBox.style.display = 'none';
    captureBox.style.display = 'block';
    connectedHost.textContent = base;
    showStatus('Sesión conectada. Listo para capturar.', 'ok');
  } catch (err) {
    showStatus(`Error al conectar: ${err.message}`, 'err');
  } finally {
    loginBtn.disabled = false;
  }
});

logoutBtn.addEventListener('click', async () => {
  await chrome.storage.local.remove(['token']);
  captureBox.style.display = 'none';
  loginBox.style.display = 'block';
  statusMsg.className = 'status';
});

captureBtn.addEventListener('click', async () => {
  const stored = await chrome.storage.local.get(['apiUrl', 'token']);
  if (!stored.token) {
    showStatus('Sesión expirada. Inicia sesión nuevamente.', 'err');
    return;
  }

  captureBtn.disabled = true;
  showStatus('Extrayendo reacciones y comentarios de la pestaña...', 'info');

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) throw new Error('No se detectó pestaña activa.');

    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ['content.js'],
    });

    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => window.__gameaCapturePostData(),
    });

    const d = (result && result.diagnostic) || {};

    if (!result || (!result.reactions.length && !result.comments.length)) {
      let detail = `Diagnóstico: ${d.platform || 'desconocido'}, ${d.dialogs || 0} diálogos, ${d.reactionLinks || 0} reacciones y ${d.commentBlocks || 0} bloques de comentarios (${d.commentBlocksWithAuthor || 0} con autor.`;

      // Mensaje específico para Reels cuando el diálogo no se abre pero hay reacciones visibles
      if (d.platform === 'FACEBOOK' && d.reactionDialogOpen === false && d.reactionLinks > 0) {
        detail += `. En Reels, las reacciones están visibles en el DOM sin necesidad de abrir el diálogo.`;
      }

      const dialogState =
        d.platform === 'FACEBOOK' && d.reactionDialogOpen !== false
          ? `, diálogo de reacciones ${d.reactionDialogOpen ? 'abierto' : 'no abierto'}`
          : '';
      detail += dialogState;

      const sample =
        !d.commentBlocksWithAuthor && Array.isArray(d.sampleLinks) && d.sampleLinks.length
          ? ` Enlaces vistos: ${d.sampleLinks.slice(0, 2).join(' | ')}`
          : '';
      throw new Error(
        `No se detectaron reacciones ni comentarios visibles. ${detail}${sample} ` +
          'Abre la publicación o el diálogo de reacciones primero.'
      );
    }

    showStatus(
      `Enviando ${result.reactions.length} reacciones y ${result.comments.length} comentarios al servidor...`,
      'info'
    );

    const payload = {
      post_url: result.post_url,
      post_title: result.post_title,
      platform: result.platform,
      reactions: result.reactions,
      comments: result.comments,
    };

    const apiResp = await fetch(`${stored.apiUrl}/api/v1/monitoring/hub/auto-capture`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${stored.token}`,
      },
      body: JSON.stringify(payload),
    });

    const body = await apiResp.json();
    if (apiResp.status === 401) {
      await chrome.storage.local.remove(['token']);
      throw new Error('Token expirado. Vuelve a iniciar sesión.');
    }
    if (!apiResp.ok) {
      throw new Error(body.detail || 'Error en el servidor al guardar.');
    }

    const noReactionsHint = result.reactions.length
      ? body.reactions_matched === 0
        ? ` (se detectaron ${result.reactions.length} reacciones, pero ninguna coincide con el padrón)`
        : ''
      : ` (sin reacciones${d.platform === 'FACEBOOK' ? ` - diálogo ${d.reactionDialogOpen ? 'abierto' : 'cerrado'}, ${d.reactionLinks} enlaces, ${d.dialogs} diálogos` : d.platform === 'TIKTOK' ? '' : ''})`;

    const diagInfo = `Diagnóstico: ${d.platform}, ${d.dialogs || 0} diálogos, ${d.reactionLinks || 0} enlaces de reacción, ${d.commentBlocks || 0} bloques de comentario`;
    showStatus(
      `✅ Guardado: ${body.reactions_matched} funcionarios con reacción, ${body.comments_matched} con comentario y ${body.citizen_comments_saved} comentarios ciudadanos.${noReactionsHint} (${diagInfo})`,
      'ok'
    );

    // Log diagnóstico para depurar reels y casos sin reacciones
    console.log('Captura:', {
      platform: d.platform,
      reactions: result.reactions.length,
      comments: result.comments.length,
      dialogs: d.dialogs,
      reactionLinks: d.reactionLinks,
      reactionDialogOpen: d.reactionDialogOpen,
      commentBlocks: d.commentBlocks,
      sampleLinks: d.sampleLinks,
    });
  } catch (err) {
    showStatus(`❌ ${err.message}`, 'err');
  } finally {
    captureBtn.disabled = false;
  }
});

init();
