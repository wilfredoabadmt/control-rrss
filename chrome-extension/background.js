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
function captureWarnings(d, reactionCount, commentCount, withoutLink) {
  const out = [];
  if (d.reactionTotal > reactionCount) {
    out.push(`Facebook muestra ${d.reactionTotal} reacciones y se leyeron ${reactionCount}.`);
  }
  if (withoutLink > 0) {
    out.push(`En ${withoutLink} reacciones Facebook no entregó el enlace a la cuenta: solo se pudieron comparar por nombre.`);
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
  if (d.reelPages) out.push(`Dato técnico para soporte: ${d.reelPages}`);
  if (d.likeChanged) out.unshift(`Revisa tu "Me gusta" en este reel: el botón cambió durante la captura (${d.likeChanged}).`);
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

// Página oficial del municipio, por si Facebook no dice de qué página es el reel.
const OFFICIAL_PAGE = { id: '100069139572852' };

/**
 * Publicación a la que pertenece un reel (su número es distinto del número del video).
 * El código embebido de Facebook la declara como "S:_I<página>:<publicación>:<publicación>".
 */
async function reelPost(tabId, reelId) {
  try {
    const [res] = await chrome.scripting.executeScript({
      target: { tabId },
      args: [reelId],
      func: async (id) => {
        const read = async (path, credentials) => {
          try {
            return await (await fetch(path, { credentials })).text();
          } catch (_) {
            return '';
          }
        };
        const embed = `/plugins/post.php?href=${encodeURIComponent(`https://www.facebook.com/reel/${id}/`)}`;
        for (const credentials of ['omit', 'include']) {
          const m = (await read(embed, credentials)).match(/S:_I(\d+):(\d{8,}):\2(?!\d)/);
          if (m) return { pageId: m[1], postId: m[2] };
        }
        const m = (await read(`/reel/${id}/`, 'include')).match(/"post_id":"?(\d{8,})/);
        return m ? { pageId: null, postId: m[1] } : null;
      },
    });
    return (res && res.result) || null;
  } catch (_) {
    return null;
  }
}

/** ¿Esta página muestra el mismo video y el botón que abre la lista de reacciones? Solo mira. */
async function probeReactionPage(tabId, reelId) {
  const [res] = await chrome.scripting.executeScript({
    target: { tabId },
    args: [reelId],
    func: async (id) => {
      const opener = () =>
        Array.from(document.querySelectorAll('[role="button"][aria-label]')).some(
          (b) =>
            /^[^:]{2,25}:\s*\d[\d.,]*\s*(mil|k|m)?\s*(personas?|people|person)$/i.test(
              b.getAttribute('aria-label').replace(/\s+/g, ' ').trim()
            ) && b.getBoundingClientRect().width > 0
        );
      for (let i = 0; i < 12 && !opener(); i++) await new Promise((r) => setTimeout(r, 400));
      return {
        opener: opener(),
        sameVideo: location.href.includes(id) || document.documentElement.innerHTML.includes(id),
        path: location.pathname.replace(/\d{5,}/g, 'N').slice(0, 40),
      };
    },
  });
  return res.result;
}

/** Ejecuta la lectura de content.js en la pestaña y devuelve lo que encontró. */
async function captureInTab(tabId, wallTarget = null) {
  await chrome.scripting.executeScript({ target: { tabId }, files: ['content.js'] });
  // Esperar a que la función esté disponible
  await new Promise((r) => setTimeout(r, 400));
  const injection = await chrome.scripting.executeScript({
    target: { tabId },
    args: [wallTarget],
    func: async (target) => {
      window.__gameaWallTarget = target;
      if (typeof window.__gameaCapturePostData !== 'function') {
        throw new Error('La función de contenido no está disponible después de la inyección.');
      }
      return await window.__gameaCapturePostData();
    },
  });
  return injection && injection[0] ? injection[0].result : null;
}

/** Busca el reel en el muro de su página, donde Facebook sí muestra quién reaccionó. */
async function readReactionsOnWall(tabId, pageId, reelId, postId) {
  await showStatus('Buscando el video en el muro de la página. Deja esta pestaña visible...');
  try {
    await openInTab(tabId, `https://www.facebook.com/${pageId}`);
    const result = await captureInTab(tabId, { reelId, postId });
    const d = (result && result.diagnostic) || {};
    const reactions = (result && result.reactions) || [];
    return { reactions, total: d.reactionTotal || 0, note: `${d.wall || 'sin datos'}; ${reactions.length} leídas; ${d.reactionError || d.error || d.reactionStructure || ''}` };
  } catch (err) {
    return { reactions: [], total: 0, note: `error ${String(err.message).slice(0, 120)}` };
  }
}

/**
 * Busca una página del reel donde Facebook deje ver quién reaccionó. Con sesión iniciada suele
 * devolver los videos al visor de reels, que no tiene esa lista; la publicación original sí.
 */
async function openReelWithReactions(tabId, reelId) {
  const post = await reelPost(tabId, reelId);
  const postId = post && post.postId;
  const pageId = (post && post.pageId) || OFFICIAL_PAGE.id;
  const urls = [postId ? `https://www.facebook.com/${pageId}/posts/${postId}` : `https://www.facebook.com/watch/?v=${reelId}`];
  const tried = [];
  for (const [i, url] of urls.entries()) {
    await showStatus(`Buscando la lista de reacciones del reel (intento ${i + 1} de ${urls.length})...`);
    const tab = await openInTab(tabId, url);
    if (/\/(login|checkpoint)/i.test(tab.url || '')) {
      throw new Error('Facebook pide iniciar sesión. Entra a tu cuenta en esta ventana de Chrome y vuelve a capturar.');
    }
    const seen = await probeReactionPage(tabId, reelId);
    tried.push(`${new URL(url).pathname.replace(/\d{5,}/g, 'N')}→${seen.path}${seen.opener ? ' con lista' : ''}${seen.sameVideo ? '' : ' otro video'}`);
    if (seen.opener && seen.sameVideo) return { tab, postId, tried, found: true };
  }
  // Facebook devolvió al visor: las reacciones se leen en el muro y los comentarios en el reel.
  const wall = await readReactionsOnWall(tabId, pageId, reelId, postId);
  tried.push(`muro: ${wall.note}`);
  const tab = await openInTab(tabId, `https://www.facebook.com/reel/${reelId}/`);
  if (!(tab.url || '').includes(reelId)) {
    throw new Error('Facebook no abrió la página de este reel. No se guardó nada; vuelve a intentarlo.');
  }
  return { tab, postId, tried, found: false, wall };
}

let running = false;

async function runCapture(tabId) {
  if (running) return;
  running = true;
  // Chrome apaga el proceso tras 30 s sin actividad; una captura larga necesita más.
  const keepAlive = setInterval(() => chrome.runtime.getPlatformInfo(() => {}), 20000);
  await showStatus('Extrayendo reacciones y comentarios. Deja esta pestaña visible...');
  let returnUrl = null;
  let reel = null;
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
      reel = await openReelWithReactions(tabId, reelId);
      tab = reel.tab;
      await showStatus('Extrayendo reacciones y comentarios. Deja esta pestaña visible...');
    }

    const result = await captureInTab(tab.id);
    if (!result) {
      throw new Error(
        'Error al ejecutar el script de extracción. La función de contenido no retornó datos.'
      );
    }

    const d = result.diagnostic || {};
    if (reel && reel.wall && reel.wall.reactions.length && !(result.reactions || []).length) {
      result.reactions = reel.wall.reactions;
      d.reactionLinks = result.reactions.length;
      d.reactionTotal = Math.max(d.reactionTotal || 0, reel.wall.total);
      d.reactionTypeUnknown = result.reactions.filter((r) => !r.reaction_type).length;
    }
    if (reel && !(result.reactions || []).length) {
      d.reelPages = `publicación ${reel.postId ? 'hallada' : 'no hallada'}; ${reel.tried.join(' | ')}`;
    }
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
      if (d.reelPages) detail += ` Dato técnico para soporte: ${d.reelPages}.`;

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
    const warnings = captureWarnings(
      d,
      reactions.length,
      comments.length,
      reactions.filter((r) => !r.profile_url).length
    );
    await setState({
      running: false,
      kind: warnings.length ? 'warn' : 'ok',
      message: `✅ Guardado: ${reactionsMatched} funcionarios con reacción, ${commentsMatched} con comentario y ${citizenSaved} comentarios ciudadanos.${noReactionsHint} (${diagInfo})`,
      warnings,
      result: { body, payload, diagnostic: d },
    });
  } catch (err) {
    const message = /Failed to fetch|NetworkError/i.test(String(err.message || ''))
      ? 'No se pudo conectar con el sistema: la captura no se guardó. Revisa tu conexión y repite.'
      : err.message;
    await setState({ running: false, kind: 'err', message: `❌ ${message}` });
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
