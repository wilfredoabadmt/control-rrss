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

    // Inyectar content.js si no está ya inyectado
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ['content.js'],
    });

    // Esperar a que la función esté disponible (pequeña pausa para asegurar que se definió)
    await new Promise(r => setTimeout(r, 500));

    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => {
        if (typeof window.__gameaCapturePostData !== 'function') {
          throw new Error('La función de contenido no está disponible después de la inyección.');
        }
        return window.__gameaCapturePostData();
      },
    });

    // Manejar caso donde result sea null (error en ejecución del contenido)
    if (!result) {
      throw new Error('Error al ejecutar script de extracción. La función de contenido no retornó datos.');
    }

    const d = (result && result.diagnostic) || {};
    const reactions = (result && result.reactions) || [];
    const comments = (result && result.comments) || [];

    // Validar si hay datos para procesar
    const hasReactions = reactions.length > 0;
    const hasComments = comments.length > 0;
    const hasReactionLinks = d.reactionLinks > 0;
    const hasCommentBlocks = d.commentBlocks > 0 || d.commentBlocksWithAuthor > 0;

    // Si no hay reacciones ni comentarios, lanzar error con diagnóstico detallado
    if (!hasReactions && !hasComments) {
      let detail = `Diagnóstico: ${d.platform || 'desconocido'}, ${d.dialogs || 0} diálogos, ${d.reactionLinks || 0} reacciones y ${d.commentBlocks || 0} bloques de comentarios (${d.commentBlocksWithAuthor || 0} con autor).`;

      // Mensaje específico para Reels cuando el diálogo no se abre pero hay reacciones visibles
      if (d.platform === 'FACEBOOK' && !d.reactionDialogOpen && d.reactionLinks > 0) {
        detail += `. En Reels, se detectaron ${d.reactionLinks} reacciones visibles en el DOM sin necesidad de abrir el diálogo, pero no se pudieron extraer nombres válidos.`;
      }

      // Si hay indicadores en el diagnóstico pero no en el resultado, posible problema de filtrado
      if (hasReactionLinks || hasCommentBlocks) {
        detail += `. Posible problema de filtrado: ${hasReactionLinks ? d.reactionLinks + ' enlaces de reacción' : ''}${hasCommentBlocks ? (hasReactionLinks ? ', ' : '') + (d.commentBlocksWithAuthor || 0) + ' bloques de comentario' : ''}. Los nombres detectados no cumplieron los criterios de longitud o formato.`;
      }

      const dialogState =
        d.platform === 'FACEBOOK' && d.reactionDialogOpen !== false
          ? `, diálogo de reacciones ${d.reactionDialogOpen ? 'abierto' : 'no abierto'}`
          : '';
      detail += dialogState;

      const sample =
        Array.isArray(d.sampleLinks) && d.sampleLinks.length
          ? ` Enlaces vistos: ${d.sampleLinks.slice(0, 2).join(' | ')}`
          : '';
      throw new Error(
        `No se detectaron reacciones ni comentarios visibles. ${detail}${sample} ` +
          'Abre la publicación o el diálogo de reacciones primero.'
      );
    }

    // Si hay reacciones/comentarios indicados en el diagnóstico pero no en el resultado,
    // es posible que los filtros hayan rechazado nombres válidos (problema conocido en Reels)
    if (!hasReactions && hasReactionLinks && d.platform === 'FACEBOOK') {
      console.warn('Captura: se detectaron enlaces de reacción en el diagnóstico pero no se extrajeron nombres válidos. Posible problema de filtrado.');
    }

    if (!hasComments && hasCommentBlocks && d.platform === 'FACEBOOK') {
      console.warn('Captura: se detectaron bloques de comentarios en el diagnóstico pero no se extrajeron comentarios válidos. Posible problema de estructura.');
    }

    showStatus(
      `Enviando ${reactions.length} reacciones y ${comments.length} comentarios al servidor...`,
      'info'
    );

    const payload = {
      post_url: result.post_url,
      post_title: result.post_title,
      platform: result.platform,
      reactions: reactions,
      comments: comments,
    };

    // Debug: Log token state before sending
    console.log('DEBUG: Token present:', !!stored.token);
    console.log('DEBUG: Token preview:', stored.token ? stored.token.substring(0, 20) + '...' : 'NONE');
    console.log('DEBUG: API URL:', stored.apiUrl);
    console.log('DEBUG: Payload:', JSON.stringify(payload).substring(0, 500));

    const requestId = Math.random().toString(36).substring(2, 15);
    console.log('DEBUG: Request ID:', requestId);

    const apiResp = await fetch(`${stored.apiUrl}/api/v1/monitoring/hub/auto-capture`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${stored.token}`,
        'X-Request-ID': requestId,
      },
      body: JSON.stringify(payload),
    });

    const body = await apiResp.json();
    console.log('DEBUG: Response status:', apiResp.status);
    console.log('DEBUG: Response headers:', [...apiResp.headers.entries()]);
    if (apiResp.status === 401) {
      console.error('DEBUG: 401 Error body:', body);
      await chrome.storage.local.remove(['token']);
      throw new Error(`Token inválido o expirado. Detalle: ${body.detail || 'no autorizado'}. Vuelve a iniciar sesión.`);
    }
    if (!apiResp.ok) {
      throw new Error(body.detail || 'Error en el servidor al guardar.');
    }

    const noReactionsHint = reactions.length
      ? body.reactions_matched === 0
        ? ` (se detectaron ${reactions.length} reacciones, pero ninguna coincide con el padrón)`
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
      reactions: reactions.length,
      comments: comments.length,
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
