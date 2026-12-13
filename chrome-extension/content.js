/**
 * Script de extracción segura sobre DOM activo de Facebook o TikTok.
 * Se ejecuta únicamente cuando el operador presiona Capturar en el popup.
 */
window.__gameaCapturePostData = async function () {
  const href = window.location.href;
  const isTikTok = /tiktok\.com/i.test(href);
  const platform = isTikTok ? 'TIKTOK' : 'FACEBOOK';

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function inferReactionType(labelText) {
    const t = (labelText || '').toLowerCase();
    if (t.includes('encanta') || t.includes('love')) return 'LOVE';
    if (t.includes('importa') || t.includes('care')) return 'CARE';
    if (t.includes('divierte') || t.includes('haha')) return 'HAHA';
    if (t.includes('asombra') || t.includes('wow')) return 'WOW';
    if (t.includes('entristece') || t.includes('sad')) return 'SAD';
    if (t.includes('enoja') || t.includes('angry')) return 'ANGRY';
    return 'LIKE';
  }

  const reactions = [];
  const comments = [];
  const seenReact = new Set();
  const seenComm = new Set();

  if (!isTikTok) {
    // 1. Si hay un modal abierto (dialog de reacciones en Facebook), hacer auto-scroll breve para cargar la lista
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"]'));
    for (const dlg of dialogs) {
      const scrollable = Array.from(dlg.querySelectorAll('div')).find(
        (el) => el.scrollHeight > el.clientHeight + 40 && getComputedStyle(el).overflowY !== 'hidden'
      );
      if (scrollable) {
        for (let i = 0; i < 8; i++) {
          scrollable.scrollTop = scrollable.scrollHeight;
          await sleep(320);
        }
      }

      const links = dlg.querySelectorAll('a[href*="facebook.com/"], a[href^="/"]');
      for (const a of links) {
        const name = (a.innerText || '').trim();
        const url = a.href || '';
        if (!name || name.length < 3 || name.length > 90) continue;
        if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos)$/i.test(name)) continue;
        if (/\/posts\/|\/photo|\/videos\/|\/watch/i.test(url)) continue;

        const row = a.closest('div[role="listitem"], div') || a.parentElement;
        const img = row ? row.querySelector('img[alt], [aria-label]') : null;
        const rType = inferReactionType(img ? (img.getAttribute('aria-label') || img.getAttribute('alt') || '') : '');
        const key = `${name.toLowerCase()}|${url}`;
        if (!seenReact.has(key)) {
          seenReact.add(key);
          reactions.push({ author_name: name, profile_url: url, reaction_type: rType });
        }
      }
    }

    // 2. Extraer comentarios visibles en el DOM del post
    const articles = document.querySelectorAll('[role="article"]');
    for (const art of articles) {
      const authorLink = art.querySelector('a[role="link"][href], span a[href]');
      if (!authorLink) continue;
      const authorName = (authorLink.innerText || '').trim();
      if (!authorName || authorName.length < 3) continue;
      const profileUrl = authorLink.href || '';

      const textEls = Array.from(art.querySelectorAll('div[dir="auto"], span[dir="auto"]'));
      const commentParts = textEls
        .map((el) => (el.innerText || '').trim())
        .filter((txt) => txt && txt !== authorName && !/^(me gusta|responder|compartir|\d+[hmwd])$/i.test(txt));

      const commentText = commentParts.join(' ').trim();
      if (!commentText) continue;

      const key = `${authorName.toLowerCase()}|${commentText.slice(0, 80)}`;
      if (!seenComm.has(key)) {
        seenComm.add(key);
        comments.push({ author_name: authorName, profile_url: profileUrl, comment_text: commentText });
      }
    }
  } else {
    // TikTok: capturar comentarios visibles del video abierto
    const ttItems = document.querySelectorAll('[data-e2e="comment-item"], [class*="CommentItemContainer"]');
    for (const item of ttItems) {
      const userLink = item.querySelector('a[href*="/@"], [data-e2e="comment-username-1"]');
      if (!userLink) continue;
      const authorName = (userLink.innerText || '').trim();
      const profileUrl = userLink.href || '';
      const textNode = item.querySelector('[data-e2e="comment-level-1"], p');
      const commentText = (textNode ? textNode.innerText : '').trim();
      if (!authorName) continue;
      const key = `${authorName.toLowerCase()}|${commentText.slice(0, 80)}`;
      if (!seenComm.has(key)) {
        seenComm.add(key);
        comments.push({ author_name: authorName, profile_url: profileUrl, comment_text: commentText });
      }
    }
  }

  return {
    post_url: href,
    post_title: document.title || `Publicación ${platform}`,
    platform,
    reactions,
    comments,
  };
};
