/**
 * Proceso de fondo: hace la captura completa. Así puede cerrarse la ventanita de la
 * extensión sin perder el trabajo; el avance y el resultado quedan en storage.session.
 */
importScripts('common.js');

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
      // null = Facebook no dejó ver el tipo; el servidor no lo inventa ni pisa el ya guardado
      reaction_type: r && r.reaction_type ? String(r.reaction_type).toUpperCase().slice(0, 30) : null,
    }))
    .filter((r) => r.author_name.length > 0);

  const comments = (Array.isArray(result.comments) ? result.comments : [])
    .map((c) => ({
      author_name: String((c && c.author_name) || '').trim().slice(0, 250),
      profile_url: c && c.profile_url ? String(c.profile_url).slice(0, 500) : null,
      comment_text: String((c && c.comment_text) || '').slice(0, 4000),
      external_comment_id: c && /^\d+$/.test(c.external_comment_id || '') ? c.external_comment_id : null,
    }))
    .filter((c) => c.author_name.length > 0);

  const platform = String(result.platform || '').toUpperCase();
  const postUrl = String(result.post_url || fallbackUrl || '').slice(0, 500);

  return {
    post_url: postUrl,
    external_post_id: /^\d+$/.test(result.external_post_id || '') ? result.external_post_id : null,
    post_title: result.post_title ? String(result.post_title).slice(0, 500) : null,
    platform: platform === 'TIKTOK' ? 'TIKTOK' : 'FACEBOOK',
    reactions,
    comments,
  };
}

async function setState(state) {
  await chrome.storage.session.set({ captureState: { ...state, updatedAt: Date.now() } });
}

async function showStatus(message, kind = 'info') {
  await setState({ running: true, kind, message });
}

/** Renueva la sesión con el refresh token (el token de acceso dura 30 minutos). */
async function refreshSession(apiUrl, refreshToken) {
  if (!refreshToken) return null;
  const resp = await fetch(`${apiUrl}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!resp.ok) return null;
  const data = await readResponseBody(resp);
  if (!data.access_token) return null;
  await chrome.storage.local.set({ token: data.access_token, refreshToken: data.refresh_token || refreshToken });
  return data.access_token;
}

async function apiPost(path, payload) {
  const { apiUrl, token, refreshToken } = await chrome.storage.local.get(['apiUrl', 'token', 'refreshToken']);
  const send = (bearer) =>
    fetch(`${apiUrl}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${bearer}` },
      body: JSON.stringify(payload),
    });
  const resp = await send(token);
  if (resp.status !== 401) return resp;
  const renewed = await refreshSession(apiUrl, refreshToken);
  return renewed ? send(renewed) : resp;
}

/** Avisos cuando lo capturado puede estar incompleto. */
function captureWarnings(d, reactionCount, commentCount) {
  const out = [];
  if (d.reactionTotal > reactionCount) {
    out.push(`Facebook muestra ${d.reactionTotal} reacciones y se leyeron ${reactionCount}.`);
  }
  if (d.commentTotal > commentCount) {
    out.push(`La publicación indica ${d.commentTotal} comentarios y se leyeron ${commentCount} (los ocultos o eliminados no se ven).`);
  }
  if (d.reactionTypeUnknown > 0) {
    out.push(`En ${d.reactionTypeUnknown} reacciones no se pudo ver el tipo (me gusta, me encanta...).`);
  }
  if (d.reactionStructure && (reactionCount === 0 || d.reactionTypeUnknown > 0)) {
    out.push(`Dato técnico para soporte (sin nombres): ${d.reactionStructure}`);
  }
  if (d.movedAway) {
    out.unshift('Facebook cambió a otra publicación durante la lectura. Se guardó solo lo leído de la que abriste; vuelve a ella y repite.');
  }
  if (d.pageHidden) out.push('La pestaña quedó oculta durante la lectura; déjala visible y repite si falta gente.');
  if (d.reactionError) out.push(`Error al leer reacciones: ${d.reactionError}`);
  if (d.commentError) out.push(`Error al leer comentarios: ${d.commentError}`);
  return out;
}

/** Carga una dirección en la pestaña y espera a que termine. */
async function openInTab(tabId, url) {
  await chrome.tabs.update(tabId, { url });
  await new Promise((r) => setTimeout(r, 500));
  for (let i = 0; i < 60; i++) {
    const tab = await chrome.tabs.get(tabId);
    if (tab.status === 'complete') break;
    await new Promise((r) => setTimeout(r, 400));
  }
  await new Promise((r) => setTimeout(r, 3000));
  return chrome.tabs.get(tabId);
}

function reelIdFromUrl(url) {
  const m = String(url || '').match(/facebook\.com\/reels?\/(?:[^/?]+\/)*?(\d{5,})/i);
  return m ? m[1] : null;
}

let running = false;

async function runCapture(tabId) {
  if (running) return;
  running = true;
  // Chrome apaga el proceso tras 30 s sin actividad; una captura larga necesita más.
  const keepAlive = setInterval(() => chrome.runtime.getPlatformInfo(() => {}), 20000);
  await showStatus('Extrayendo reacciones y comentarios. Deja esta pestaña visible...');
  let returnUrl = null;
  try {
    let tab = await chrome.tabs.get(tabId);
    if (tab.url && !isSupportedTabUrl(tab.url)) {
      throw new Error(
        'Abre una publicación de Facebook o un video de TikTok antes de capturar.'
      );
    }

    // El visor de reels no ofrece la lista de quién reaccionó y pasa solo al siguiente.
    // El mismo video en su página normal sí la muestra: se lee ahí y luego se vuelve.
    const reelId = reelIdFromUrl(tab.url);
    if (reelId) {
      returnUrl = tab.url;
      await showStatus('Abriendo el reel en su página de video para poder leer las reacciones...');
      tab = await openInTab(tabId, `https://www.facebook.com/watch/?v=${reelId}`);
      if (/\/(login|checkpoint)/i.test(tab.url || '')) {
        throw new Error('Facebook pide iniciar sesión. Entra a tu cuenta en esta ventana de Chrome y vuelve a capturar.');
      }
      if (!(tab.url || '').includes(reelId)) {
        throw new Error('Facebook no abrió la página de este reel. No se guardó nada; vuelve a intentarlo.');
      }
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
    if (d.loginRequired && !(result.reactions || []).length) {
      throw new Error('Facebook pide iniciar sesión. Entra a tu cuenta en esta ventana de Chrome y vuelve a capturar.');
    }
    if (d.movedAway && !(result.reactions || []).length && !(result.comments || []).length) {
      throw new Error('Facebook cambió a otra publicación antes de poder leer. No se guardó nada: vuelve a la que quieres y repite.');
    }
    if (d.supported === false) {
      throw new Error(d.error || 'La página actual no es compatible con la captura.');
    }

    const payload = sanitizeCapturePayload(result, tab.url);
    if (returnUrl) payload.post_url = `https://www.facebook.com/reel/${reelId}/`;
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

    await showStatus(
      `Enviando ${reactions.length} reacciones y ${comments.length} comentarios al servidor...`,
      'info'
    );

    const apiResp = await apiPost('/api/v1/monitoring/hub/auto-capture', payload);

    const body = await readResponseBody(apiResp);
    if (apiResp.status === 401) {
      await chrome.storage.local.remove(['token', 'refreshToken']);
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
    const warnings = captureWarnings(d, reactions.length, comments.length);
    await setState({
      running: false,
      kind: warnings.length ? 'warn' : 'ok',
      message: `✅ Guardado: ${reactionsMatched} funcionarios con reacción, ${commentsMatched} con comentario y ${citizenSaved} comentarios ciudadanos.${noReactionsHint} (${diagInfo})`,
      warnings,
      result: { body, payload, diagnostic: d },
    });
  } catch (err) {
    await setState({ running: false, kind: 'err', message: `❌ ${err.message}` });
  } finally {
    if (returnUrl) await chrome.tabs.update(tabId, { url: returnUrl }).catch(() => {});
    clearInterval(keepAlive);
    running = false;
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === 'gamea-capture' && (sender.url || '').startsWith(chrome.runtime.getURL(''))) {
    runCapture(msg.tabId);
    sendResponse({ started: true });
  } else if (msg && msg.type === 'gamea-progress' && running) {
    showStatus(String(msg.message || '').slice(0, 200));
  }
});

chrome.runtime.onStartup.addListener(() => chrome.storage.session.remove('captureState'));
