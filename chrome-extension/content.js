/**
 * Script de extracción segura sobre DOM activo de Facebook o TikTok.
 * Se ejecuta únicamente cuando el operador presiona Capturar en el popup.
 */
window.__gameaCapturePostData = async function () {
  const href = window.location.href;
  const isTikTok = /tiktok\.com/i.test(href);
  const platform = isTikTok ? 'TIKTOK' : 'FACEBOOK';
  // Detectar si estamos viendo un reel de Facebook
  const isFacebookReel = !isTikTok && /\/(reel|\/video\/)(\/|$)/i.test(href);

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

  // Helper to check if URL is a post link (needed early for Reels)
  function isPostLink(url) {
    let path = url || '';
    try {
      path = new URL(url, location.origin).pathname;
    } catch (_) {
      path = String(path).split(/[?#]/)[0];
    }
    return /\/(photo|posts|videos|watch|reel|share|story)\b|permalink\.php/i.test(path);
  }

  const diagnostic = { platform, reactionDialogOpen: undefined, dialogs: 0, reactionLinks: 0 };

  let result;
  try {
    // Facebook solo expone los NOMBRES de quienes reaccionaron dentro del diálogo;
  // la barra lateral únicamente muestra conteos. Si el diálogo no está abierto,
  // se intenta abrir haciendo clic en el resumen de reacciones (nunca en "Me gusta").
  // Además, busca contenedores de reacciones específicos de reels.
  async function openReactionDialogIfNeeded() {
    const dialogHasReactions = (dlg) =>
      /reacci[oó]n|reaction/i.test(
        `${dlg.getAttribute('aria-label') || ''} ${dlg.innerText || ''}`
      );

    const openDialogs = Array.from(document.querySelectorAll('[role="dialog"]'));
    if (openDialogs.some(dialogHasReactions)) return true;

    const likeOnly =
      /^(me gusta|like|me encanta|love|me importa|care|me divierte|haha|me asombra|wow|me entristece|sad|me enoja|angry|responder|reply|compartir|share|comentar|comment|enviar|send)$/i;
    const isVisible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);

    let best = null;
    let bestScore = 0;

    // Estrategia 1: Buscar botones de reacción por cuenta de usuarios (muy común en reels)
    for (const el of document.querySelectorAll('[aria-label]')) {
      const al = (el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
      if (!/reacci[oó]n|reaction/i.test(al)) continue;
      if (likeOnly.test(al) || !isVisible(el) || el.closest('a')) continue;
      let s = 4;
      if (el.getAttribute('role') === 'button') s += 3;
      if (el.getAttribute('tabindex') === '0') s += 1;
      if (/\d|ver|see|qui[eé]n|who|personas|people/i.test(al)) s += 2;
      if (s > bestScore) {
        best = el;
        bestScore = s;
      }
    }

    // Estrategia 2: Buscar botones de reacción con íconos o texto de reacciones
    // Esto funciona tanto para posts normales como para reels
    if (!best) {
      for (const btn of document.querySelectorAll('[role="button"], button, div[role="button"]')) {
        const label = (btn.getAttribute('aria-label') || btn.getAttribute('title') || btn.textContent || '').trim().toLowerCase();
        if (!/reacci[oó]n|reaction|like/i.test(label)) continue;
        if (likeOnly.test(label)) continue;
        if (!isVisible(btn)) continue;
        // Priorizar botones que tengan iconos de reacción
        if (btn.querySelector('svg') || btn.querySelector('svg')) {
          best = btn;
          break;
        }
      }
    }

    // Estrategia 3: Para posts/reels normales - buscar contenedores que muestren reacciones sin abrir diálogo
    // En Reels, las reacciones pueden estar visibles directamente en el DOM sin necesidad de abrir el modal
    if (!best && !isTikTok) {
      // Buscar todos los posibles contenedores de reacciones
      const possibleContainers = [
        '[role="feed"]',
        '[data-testid="fbReactionsView"]',
        '[class*="reaction"]',
        '[class*="Reactions"]',
        'header[role="banner"]',
        'section',
        'div[role="list"]',
      ];

      for (const sel of possibleContainers) {
        const container = document.querySelector(sel);
        if (!container) continue;

        // Buscar enlaces de perfiles (no posts) dentro del contenedor
        const potentialLinks = container.querySelectorAll('a[href*="facebook.com/"]');
        for (const a of potentialLinks) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (likeOnly.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          const row = a.closest('div[role="listitem"], div, li') || a.parentElement;
          if (row) {
            // Buscar icono de reacción en el contenedor
            const img = row.querySelector('img[alt], [aria-label], img, svg');
            if (img) {
              // Encontramos un nombre de reaccionante en la vista - las reacciones están visibles
              return true;
            }
          }
        }
      }

      // Fallback: buscar en contenedores con múltiples enlaces de perfil
      const avatarAndNameSelectors = [
        '[role="listitem"] a[href*="facebook.com/"]',
        'div[role="listitem"] a[href*="facebook.com/"]',
        '.rx4zh9c a[href*="facebook.com/"]',
        '.rq3m a[href*="facebook.com/"]',
        '[data-testid="fbReactionsView"] a[href*="facebook.com/"]',
      ];

      for (const sel of avatarAndNameSelectors) {
        const links = document.querySelectorAll(sel);
        for (const a of links) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (likeOnly.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          const parent = a.closest('div');
          if (parent) {
            const hasReactionIcon = parent.querySelector('svg[aria-label*="reacci"], [aria-label*="reacci"], [class*="reaction"], [class*="like"], img, .rx4zh9c, .rq3m, .rq3m jq4m');
            if (hasReactionIcon) {
              return true;
            }
          }
        }
      }
    }

    if (!best) return false;

    const before = openDialogs.length;
    try {
      best.click();
    } catch (_) {
      try {
        best.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
      } catch (_) {}
    }

    for (let i = 0; i < 8; i++) {
      await sleep(400);
      const dialogsNow = Array.from(document.querySelectorAll('[role="dialog"]'));
      if (dialogsNow.length > before || dialogsNow.some(dialogHasReactions)) return true;
    }
    return false;
  }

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
    }

    // El listado de reacciones puede vivir en un diálogo o en un panel lateral,
    // así que además de los dialogs se revisan los contenedores rotulados como reacciones.
    const reactionScopes = new Set(dialogs);
    document
      .querySelectorAll(
        '[aria-label*="eacciones"], [aria-label*="eactions"], [aria-label*="reactions"], [aria-label*="Reactions"]'
      )
      .forEach((el) => {
        if (!el.closest('[role="article"]')) reactionScopes.add(el);
      });
    diagnostic.dialogs = dialogs.length;

    // ESTRATEGIA PRINCIPAL PARA REELS: Buscar reacciones visibles en el DOM primero
    // En Reels, las reacciones están visibles directamente en sidebar o scroll horizontal
    // SIN necesidad de abrir el diálogo - esto debe ejecutarse ANTES de intentar abrir el diálogo
    if (isFacebookReel && reactions.length === 0) {
      // Estrategia 1: Buscar en sidebar específico de Reels (reactors bar)
      // Los nombres de reaccionantes a veces aparecen en una barra lateral con class específica
      const reelSidebarSelectors = [
        '[data-testid="fbReactionsView"]',
        '.rx4zh9c', // Clase común en Reels
        '.rq3m',    // Otra clase común
        '[role="feed"]',
        'header[role="banner"]',
      ];

      for (const sel of reelSidebarSelectors) {
        const container = document.querySelector(sel);
        if (!container) continue;

        // Buscar enlaces de perfiles dentro del contenedor
        const potentialLinks = container.querySelectorAll('a[href*="facebook.com/"]');
        for (const a of potentialLinks) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry|comment|share)$/i.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          const rType = 'LIKE';
          const key = `${name.toLowerCase()}|${url}`;
          if (!seenReact.has(key)) {
            seenReact.add(key);
            reactions.push({ author_name: name, profile_url: url, reaction_type: rType });
          }
        }
        if (reactions.length > 0) break;
      }

      // Estrategia 2: Hacer scroll horizontal en contenedores de reacciones
      if (reactions.length === 0) {
        const scrollables = document.querySelectorAll('[role="feed"], [class*="scrollable"], [class*="horizontal"], .rx4zh9c, .rq3m');
        for (const sc of scrollables) {
          // Hacer scroll horizontal para revelar más reaccionantes
          for (let i = 0; i < 5; i++) {
            try {
              sc.scrollLeft = sc.scrollLeft + (sc.scrollWidth || 0) / 4;
            } catch (_) {}
            await sleep(200);

            const afterScroll = sc.querySelectorAll('a[href*="facebook.com/"]');
            for (const a of afterScroll) {
              const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
              const url = a.href || '';
              if (!name || name.length < 2 || name.length > 60) continue;
              if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry)$/i.test(name)) continue;
              if (!url || isPostLink(url)) continue;

              const key = `${name.toLowerCase()}|${url}`;
              if (!seenReact.has(key)) {
                seenReact.add(key);
                reactions.push({ author_name: name, profile_url: url, reaction_type: 'LIKE' });
              }
            }
            if (reactions.length > 0) break;
          }
          if (reactions.length > 0) break;
        }
      }

      // Estrategia 3: Búsqueda global en toda la página de enlaces de perfil (fallback Reels)
      if (reactions.length === 0) {
        const allProfileLinks = document.querySelectorAll('a[href*="facebook.com/"]:not([href*="posts"]):not([href*="/photo"]):not([href*="permalink.php"]):not([href*="?comment_id"]):not([href*="/permalink"]):not([href*="/watch"]):not([href*="/"video"])');
        for (const a of allProfileLinks) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry|comment|share)$/i.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          // Verificar que tiene icono relacionado a reacciones o está en contexto de interacción
          const parent = a.closest('div');
          if (parent) {
            const hasIndicator = parent.querySelector('svg, [aria-label*="reacci"], [class*="reaction"], [class*="like"], img');
            if (!hasIndicator) continue;

            const key = `${name.toLowerCase()}|${url}`;
            if (!seenReact.has(key)) {
              seenReact.add(key);
              reactions.push({ author_name: name, profile_url: url, reaction_type: 'LIKE' });
            }
          }
          if (reactions.length > 0) break;
        }
      }

      // Estrategia 4: Buscar en span con emojis de reacción como indicador
      if (reactions.length === 0) {
        const spanWithEmoji = document.querySelectorAll('span');
        for (const sp of spanWithEmoji) {
          const text = sp.innerText || sp.textContent || '';
          // Buscar emojis de reacción comunes
          if (!/[❤️👍👎🎉😂😮😢😡🔥🥰|LIKE|LOVE|WOW|HAHA|SAD|ANGRY|CARE]/i.test(text)) continue;

          // El span con emoji suele estar cerca del nombre del reaccionante
          const container = sp.closest('div, article, [role="listitem"]');
          if (!container) continue;

          const nameLink = container.querySelectorAll('a[href*="facebook.com/"]');
          for (const nl of nameLink) {
            const name = (nl.innerText || nl.textContent || '').replace(/\s+/g, ' ').trim();
            const url = nl.href || '';
            if (!name || name.length < 2 || name.length > 60) continue;
            if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry)$/i.test(name)) continue;
            if (!url || isPostLink(url)) continue;

            const key = `${name.toLowerCase()}|${url}`;
            if (!seenReact.has(key)) {
              seenReact.add(key);
              reactions.push({ author_name: name, profile_url: url, reaction_type: 'LIKE' });
              break;
            }
          }
          if (reactions.length > 0) break;
        }
      }
    }

    // Estrategia de respaldo: buscar enlaces de perfiles en toda la página
    // Útil para reels donde el diálogo no funciona o cuando no se encontraron reacciones
    // Solo ejecutar si no se detectaron reacciones aún
    if (reactions.length === 0) {
      diagnostic.fallbackStrategy = 'started';
      // Buscar todos los enlaces de perfiles visibles
      const allProfileLinks = document.querySelectorAll('a[href*="facebook.com/"]:not([href*="posts"]):not([href*="/photo"]):not([href*="permalink.php"]):not([href*="?comment_id"]):not([href*="/permalink"])');

      // También buscar en elementos que contengan avatares o nombres de usuarios
      const avatarAndNameSelectors = [
        '[role="listitem"] a[href*="facebook.com/"]',
        'div[role="listitem"] a[href*="facebook.com/"]',
        '.rx4zh9c a[href*="facebook.com/"]:not([href*="permalink"])',
        '.rq3m a[href*="facebook.com/"]',
        '[data-testid="fbReactionsView"] a[href*="facebook.com/"]',
      ];

      for (const sel of avatarAndNameSelectors) {
        const links = document.querySelectorAll(sel);
        for (const a of links) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry)$/i.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          const parent = a.closest('div');
          if (parent) {
            const hasReactionIcon = parent.querySelector('svg[aria-label*="reacci"], [aria-label*="reacci"], [class*="reaction"], [class*="like"], img, .rx4zh9c, .rq3m, .rq3m jq4m');
            if (!hasReactionIcon) continue;

            const key = `${name.toLowerCase()}|${url}`;
            if (!seenReact.has(key)) {
              seenReact.add(key);
              reactions.push({ author_name: name, profile_url: url, reaction_type: 'LIKE' });
              diagnostic.fallbackStrategy = `found-${reactions.length}`;
            }
          }
        }
        if (reactions.length > 0) break;
      }

      // Fallback adicional: buscar enlaces sin filtro de icono
      if (reactions.length === 0) {
        for (const a of allProfileLinks) {
          const name = (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 60) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry)$/i.test(name)) continue;
          if (!url || isPostLink(url)) continue;

          const key = `${name.toLowerCase()}|${url}`;
          if (!seenReact.has(key)) {
            seenReact.add(key);
            reactions.push({ author_name: name, profile_url: url, reaction_type: 'LIKE' });
            diagnostic.fallbackStrategy = `found-${reactions.length}`;
            break;
          }
        }
      }
    }

    // INTENTAR ABRIR EL DIÁLOGO DE REACCIONES
    // Esto puede fallar en Reels, pero es importante intentarlo como fallback
    // Solo se intenta si no se encontraron reacciones todavía (o no es Reels)
    try {
      if (reactions.length === 0) {
        diagnostic.reactionDialogOpen = await openReactionDialogIfNeeded();
      } else {
        diagnostic.reactionDialogOpen = false;
      }
    } catch (e) {
      console.warn('Error al intentar abrir diálogo de reacciones:', e);
      diagnostic.reactionDialogOpen = false;
    }

    // Siempre establecer reactionLinks con el total de reacciones detectadas
    diagnostic.reactionLinks = reactions.length;

    // Cuando el diálogo de reacciones está abierto, buscar reacciones dentro del mismo
    // Los diálogos muestran los nombres de quienes reaccionaron con enlaces a sus perfiles
    if (diagnostic.reactionDialogOpen && reactions.length === 0) {
      for (const scope of reactionScopes) {
        const links = scope.querySelectorAll('a[href*="facebook.com/"]:not([href*="posts"]):not([href*="/photo"]):not([href*="/watch"]):not([href*="?comment_id"]):not([href*="permalink"])');
        for (const a of links) {
          const name = (a.innerText || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 90) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos)$/i.test(name)) continue;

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
    } else if (!isFacebookReel) {
      // Para posts normales (no Reels), intentar extraer reacciones de cualquier scope visible
      for (const scope of reactionScopes) {
        const links = scope.querySelectorAll('a[href*="facebook.com/"], a[href^="/"]');
        for (const a of links) {
          const name = (a.innerText || '').replace(/\s+/g, ' ').trim();
          const url = a.href || '';
          if (!name || name.length < 2 || name.length > 90) continue;
          if (/^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos)$/i.test(name)) continue;
          if (/\/posts\/|\/photo|\/videos\/|\/watch|comment_id=|permalink\.php/i.test(url)) continue;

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
    }

    // Actualizar diagnostic con el total de reacciones detectadas
    diagnostic.reactionLinks = reactions.length;

    // 2. Extraer comentarios visibles en el DOM del post.
    //    El <a> del avatar también es role="link" y no tiene texto; por eso se
    //    recorren todos los enlaces y se elige el primero que tenga un nombre real.
    const ACTION_WORDS = /^(me gusta|me encanta|responder|compartir|comentar|seguir|agregar|añadir|ver m[áa]s|ver traducci[óo]n|ocultar|editar|eliminar|todos|cerrar|like|reply|share|comment|follow|see more|see all|view translation|hide|edit|delete)$/i;
    const TIME_ONLY = /^(\d+\s*[smhdw]|\d+\s*(min|h|d|sem|seg|minuto|hora|d[íi]a|semana|mes|año)s?|hace \d+.*|ayer|just now|now)$/i;

    const cleanText = (t) => (t || '').replace(/^[·•\s]+/, '').replace(/\s+/g, ' ').trim();
    const linkSamples = [];

    // Initialize diagnostic.sampleLinks for TikTok branch
    let sampleLinks = [];

    function pickAuthorLink(container) {
      for (const a of container.querySelectorAll('a[href]')) {
        const txt = cleanText(a.innerText || a.textContent);
        const url = a.href || '';
        if (linkSamples.length < 6) linkSamples.push(`${txt.slice(0, 24)} → ${url.slice(0, 70)}`);
        if (!txt || txt.length < 2 || txt.length > 90) continue;
        if (ACTION_WORDS.test(txt) || TIME_ONLY.test(txt)) continue;
        if (/^[\d\s.,:·•+\-]+$/.test(txt)) continue;
        // El enlace del perfil suele arrastrar `?comment_id=`: se descartan solo
        // los enlaces cuya RUTA apunte a la publicación, no la query.
        if (!url || isPostLink(url)) continue;
        return { name: txt, url };
      }
      // Algunos nombres se renderizan como role="link" sin <a> (sin href).
      for (const el of container.querySelectorAll('[role="link"]')) {
        if (el.tagName === 'A') continue;
        const txt = cleanText(el.innerText || el.textContent);
        if (!txt || txt.length < 2 || txt.length > 90) continue;
        if (ACTION_WORDS.test(txt) || TIME_ONLY.test(txt)) continue;
        if (/^[\d\s.,:·•+\-]+$/.test(txt)) continue;
        return { name: txt, url: '' };
      }
      return null;
    }

    function authorFromLabel(label) {
      const txt = cleanText(
        label
          .replace(/^(comentario|comment|respuesta|reply)\b( de| by)?\s*/i, '')
          .replace(/\s+(hace\s+)?\d+\s*[smhdw].*$/i, '')
          .replace(/\s*·.*$/, '')
      );
      if (txt.length < 2 || txt.length > 90) return null;
      return { name: txt, url: '' };
    }

    function collectComments(strict) {
      // `[role="article"]` cubre la vista normal y la barra lateral del reel;
      // el aria-label cubre paneles de comentarios sin role="article".
      const scopes = new Set(document.querySelectorAll('[role="article"]'));
      document
        .querySelectorAll('div[aria-label^="Comentario"], div[aria-label^="Comment"]')
        .forEach((el) => {
          if (!el.querySelector('[role="article"]')) scopes.add(el);
        });

      let blocks = 0;
      let withAuthor = 0;
      for (const art of scopes) {
        const label = art.getAttribute('aria-label') || '';
        const isCommentLabel = /^(comentario|comment|respuesta|reply)/i.test(label);
        const hasReplyButton = Array.from(art.querySelectorAll('[role="button"]')).some((b) =>
          /^(responder|reply)$/i.test((b.innerText || '').trim())
        );
        // El post principal tiene botón "Comentar" pero no "Responder"; se evita
        // confundir su caption con un comentario tanto en modo estricto como en el fallback.
        const hasCommentButton = Array.from(art.querySelectorAll('[role="button"]')).some((b) =>
          /^(comentar|comment)$/i.test((b.innerText || '').trim())
        );
        if (strict) {
          if (!isCommentLabel && !hasReplyButton) continue;
        } else if (hasCommentButton && !hasReplyButton) {
          continue;
        }

        blocks += 1;
        let author = pickAuthorLink(art);
        if (!author && isCommentLabel) author = authorFromLabel(label);
        if (!author) continue;
        withAuthor += 1;

        // Se descartan los `dir="auto"` anidados para no duplicar el mismo texto.
        const textEls = Array.from(art.querySelectorAll('div[dir="auto"], span[dir="auto"]')).filter(
          (el) => !(el.parentElement && el.parentElement.closest('div[dir="auto"], span[dir="auto"]'))
        );
        const commentParts = textEls
          .map((el) => (el.innerText || '').trim())
          .filter(
            (txt) =>
              txt &&
              txt !== author.name &&
              !ACTION_WORDS.test(txt) &&
              !TIME_ONLY.test(txt) &&
              !/^ver (m[áa]s|traducci[óo]n)$/i.test(txt)
          );

        const commentText = commentParts.join(' ').trim();
        if (!commentText) continue;

        const key = `${author.name.toLowerCase()}|${commentText.slice(0, 80)}`;
        if (!seenComm.has(key)) {
          seenComm.add(key);
          comments.push({ author_name: author.name, profile_url: author.url, comment_text: commentText });
        }
      }
      return { blocks, withAuthor };
    }

    let commentStats = collectComments(true);
    if (!comments.length) commentStats = collectComments(false);

    // ESTRATEGIA ADICIONAL PARA REELS DE FACEBOOK
    // Cuando collectComments no encuentra comentarios, intentar estrategias específicas para Reels
    if (isFacebookReel && comments.length === 0) {
      diagnostic.commentFallback = 'started';

      // Estrategia 1: Buscar en [role="feed"] (sidebar de Reels)
      // Los comentarios en Reels a veces están discretos en la sidebar
      if (commentStats.blocks === 0) {
        const feedElements = document.querySelectorAll('[role="feed"]');
        for (const feed of feedElements) {
          // Buscar elementos con texto de comentario en la sidebar
          const textElements = feed.querySelectorAll('div[dir="auto"]');
          for (const textEl of textElements) {
            const text = textEl.innerText.trim();
            if (!text || text.length < 5 || text.length > 500) continue;
            // Filtrar acciones/botones pero permitir comentarios reales
            const isAction = /^(me gusta|me encanta|responder|compartir|agregar|seguir|cerrar|todos|\d+ seg|\d+ hr|\d+ min|ver más|ver traducción|hide|edit|delete|reply)$/i;
            if (isAction.test(text)) continue;

            // Buscar autor vinculado
            const parent = textEl.closest('div');
            if (!parent) continue;
            const authorLink = parent.querySelector('a[href*="facebook.com/"]');
            if (authorLink) {
              const authorName = (authorLink.innerText || '').replace(/\s+/g, ' ').trim();
              const authorUrl = authorLink.href;
              // Validar nombre de autor (más flexible para Reels)
              if (authorName && authorName.length >= 2 && authorName.length <= 60) {
                if (isAction.test(authorName)) continue;
                const key = `${authorName.toLowerCase()}|${text.slice(0, 80)}`;
                if (!seenComm.has(key)) {
                  seenComm.add(key);
                  comments.push({ author_name: authorName, profile_url: authorUrl, comment_text: text });
                }
              }
            }
          }
          if (comments.length > 0) break;
        }
      }

      // Estrategia 2: Buscar en section y divs con rol listitem (estructura Reels)
      if (commentStats.blocks === 0) {
        const containers = document.querySelectorAll('section, div[role="listitem"], [role="feed"]');
        for (const container of containers) {
          const items = container.querySelectorAll(':scope > div, :scope > article, .rq3m, .rx4zh9c');
          for (const item of items) {
            // Buscar texto
            const textDivs = item.querySelectorAll('div[dir="auto"], span');
            for (const textDiv of textDivs) {
              const text = textDiv.innerText.trim();
              if (!text || text.length < 5 || text.length > 500) continue;
              // Filtrar acciones/tiempos pero permitir contenido real
              const isAction = /^(me gusta|me encanta|responder|compartir|\d+\s*(hace|hrs|horas|días|dias|seg|min)|ayer|just now|ver más|ver traducción)$/i;
              if (isAction.test(text)) continue;

              // Buscar autor
              const links = item.querySelectorAll('a[href*="facebook.com/"]');
              for (const link of links) {
                const url = link.href;
                // Más permissivo con los filtros de URL para Reels
                const pathPart = url.split('?')[0];
                if (!url || /\/posts\/|\/photo\b/.test(pathPart)) continue;
                const name = (link.innerText || '').replace(/\s+/g, ' ').trim();
                if (name && name.length >= 2 && name.length <= 60) {
                  if (/^(me gusta|responder|compartir|agregar|seguir|cerrar|todos)$/i.test(name)) continue;
                  const key = `${name.toLowerCase()}|${text.slice(0, 80)}`;
                  if (!seenComm.has(key)) {
                    seenComm.add(key);
                    comments.push({ author_name: name, profile_url: url, comment_text: text });
                    break;
                  }
                }
              }
              if (comments.length > 0) break;
            }
            if (comments.length > 0) break;
          }
          if (comments.length > 0) break;
        }
      }

      // Estrategia 3: Búsqueda global de spans con texto
      if (commentStats.blocks === 0) {
        const allTextSpans = document.querySelectorAll('span');
        const processedSpans = new Set();
        for (const span of allTextSpans) {
          if (processedSpans.has(span)) continue;
          const text = span.innerText.trim();
          if (!text || text.length < 10 || text.length > 400) continue;
          // Filtrar acciones/botones
          if (/^(me gusta|responder|compartir|ver más|\d+ seg|\d+ hr|\d+ min|ayer|just now)$/i.test(text)) continue;

          processedSpans.add(span);
          // Buscar autor en el contenedor
          const container = span.closest('[role="article"], div[role="listitem"], section, article, .rq3m, .rx4zh9c');
          if (container) {
            const authorLinks = container.querySelectorAll('a[href*="facebook.com/"]');
            for (const authorLink of authorLinks) {
              const url = authorLink.href;
              if (!url || /posts|photo/.test(url)) continue;
              const name = (authorLink.innerText || '').replace(/\s+/g, ' ').trim();
              if (name && name.length >= 2 && name.length <= 60) {
                const key = `${name.toLowerCase()}|${text.slice(0, 80)}`;
                if (!seenComm.has(key)) {
                  seenComm.add(key);
                  comments.push({ author_name: name, profile_url: url, comment_text: text });
                  break;
                }
              }
            }
          }
          if (comments.length > 0) break;
        }
      }

      // Estrategia 4: Búsqueda directa de perfiles en sidebar
      if (commentStats.blocks === 0) {
        const profileLinks = document.querySelectorAll('[role="feed"] a[href*="facebook.com/"]', '.rx4zh9c a[href*="facebook.com/"]');
        for (const link of profileLinks) {
          const name = (link.innerText || '').trim();
          const url = link.href;
          if (!name || name.length < 2 || name.length > 60) continue;
          if (/^(me gusta|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|haha|wow|sad|angry)$/i.test(name)) continue;

          // Buscar texto hermano o padre
          const parent = link.closest('div');
          if (parent) {
            const textNodes = [];
            for (const child of parent.childNodes) {
              if (child.nodeType === Node.TEXT_NODE && child.textContent.trim()) {
                textNodes.push(child.textContent.trim());
              }
            }
            for (const span of parent.querySelectorAll('span')) {
              const t = span.innerText.trim();
              if (t && t !== name && t.length >= 5 && t.length <= 400) {
                // Verificar que no es un botón de acción
                if (!/^(me gusta|responder|compartir|\d+\s*(hace|hrs|horas))/i.test(t)) {
                  const key = `${name.toLowerCase()}|${t.slice(0, 80)}`;
                  if (!seenComm.has(key)) {
                    seenComm.add(key);
                    comments.push({ author_name: name, profile_url: url, comment_text: t });
                    break;
                  }
                }
              }
            }
            if (comments.length > 0) break;
          }
        }
      }

      // EstrATEGIA 5: Búsqueda en sidebar de Reels sin abrir diálogo
      // Los comentarios en Reels a veces están discretos en la sidebar derecha
      if (commentStats.blocks === 0) {
        const reelSidebarSelectors = [
          'div[role="feed"]',
          '[data-testid="fbReactionsView"]',
          '.rx4zh9c',
          '.rq3m',
          'section',
          'div[aria-label="Reels"]',
        ];

        for (const sel of reelSidebarSelectors) {
          const containers = document.querySelectorAll(sel);
          if (containers.length === 0) continue;

          for (const container of containers) {
            // Buscar pares de enlace + texto en el sidebar
            const links = container.querySelectorAll('a[href*="facebook.com/"]:not([href*="/posts/"]):not([href*="/photo"]):not([href*="/video/"]):not([href*="?"])');
            for (const link of links) {
              const name = (link.innerText || '').trim();
              const url = link.href;
              if (!name || name.length < 2 || name.length > 60) continue;
              // Filtrar nombres de acciones/reacciones
              if (/^(me gusta|me encanta|me va bien|wow|aha|llame atención|responder|compartir|agregar|seguir|cerrar|todos|like|love|care|wow|sad|angry|ha ha)/i.test(name)) continue;

              // Buscar texto hermano o hijo
              const parent = link.closest('div, article, section');
              if (!parent) continue;

              const siblingText = parent.querySelector(':scope > span, :scope > div > span, :scope > span[dir="auto"]');
              if (siblingText) {
                const txt = (siblingText.innerText || '').trim();
                if (txt && txt.length >= 5 && txt.length <= 400) {
                  const isActionText = /^(me gusta|responder|compartir|\d+\s*(hace|hrs|horas|días|dias|seg|min|ayer|just now|ver más|ver traducción|hide))/i;
                  if (!isActionText.test(txt)) {
                    const key = `${name.toLowerCase()}|${txt.slice(0, 80)}`;
                    if (!seenComm.has(key)) {
                      seenComm.add(key);
                      comments.push({ author_name: name, profile_url: url, comment_text: txt });
                      break;
                    }
                  }
                }
              }
            }
            if (comments.length > 0) break;
          }
          if (comments.length > 0) break;
        }
      }

      commentStats = {
        blocks: comments.length,
        withAuthor: comments.filter((c) => c.author_name).length
      };
      diagnostic.commentFallback = comments.length > 0 ? `found-${comments.length}` : 'exhausted';
    }

    diagnostic.commentBlocks = comments.length;
    diagnostic.commentBlocksWithAuthor = comments.filter((c) => c.author_name).length || 0;
    diagnostic.sampleLinks = linkSamples.slice(0, 4);
  } else {
    // TikTok: capturar comentarios visibles del video abierto
    // Soporte para videos normales y Reels (estructuras diferentes de DOM)
    await sleep(500); // Espera adicional para cargar dinámicamente los comentarios

    // Detectar si estamos viendo un Reel vs video normal
    const isReel = /(reel|tiktok\/video\/)(\/|$)/i.test(href) || document.querySelector('video[style*="object-fit:contain"]') !== null;

    const extractCommentData = (item, authorName, profileUrl, commentText) => {
      if (!authorName || authorName.length < 2) return null;
      const safeName = authorName.replace(/[^\w\s@.-]/g, '').trim();
      const safeText = (commentText || '').trim();
      const key = `${safeName.toLowerCase()}|${safeText.slice(0, 80)}`;
      if (!seenComm.has(key)) {
        seenComm.add(key);
        return { author_name: safeName, profile_url: profileUrl, comment_text: safeText };
      }
      return null;
    };

    if (isReel) {
      // === CAPTURA PARA REELS ===
      // Los Reels tienen estructura diferente - los comentarios suelen estar en scroll horizontal o modal
      const reelSelectors = [
        '[data-e2e="comment-item"]',
        '[class*="comment-item"]',
        '.comment-item-wrap',
        'div[role="listitem"] .comment',
        '[data-testid="comment-item"]',
      ];

      for (const sel of reelSelectors) {
        const reelItems = document.querySelectorAll(sel);
        for (const item of reelItems) {
          // Buscar nombre de usuario en múltiples patrones
          let authorName = '';
          let profileUrl = '';

          // Patrón 1: texto del usuario sigue un enlace @
          const userLinks = item.querySelectorAll('a[href*="@"]');
          for (const ul of userLinks) {
            const linkText = (ul.innerText || '').trim();
            if (linkText && linkText.length > 1 && linkText.length < 50) {
              authorName = linkText;
              profileUrl = ul.href;
              break;
            }
          }

          // Patrón 2: div con clase de autor
          if (!authorName) {
            const authorDiv = item.querySelector('[class*="author"], [class*="user-name"], .eo1og1y5');
            if (authorDiv) {
              authorName = (authorDiv.innerText || '').trim();
              const parentLink = authorDiv.closest('a');
              if (parentLink) profileUrl = parentLink.href;
            }
          }

          // Patrón 3: span con nombre directo
          if (!authorName) {
            const spans = item.querySelectorAll('span');
            for (const sp of spans) {
              const txt = (sp.textContent || '').trim();
              if (txt && /^\S/.test(txt) && txt.length > 1 && txt.length < 50 && !['me gusta', 'responder', 'compartir', 'ver más'].includes(txt.toLowerCase())) {
                authorName = txt;
                const parentLink = sp.closest('a');
                if (parentLink && parentLink.href.includes('@')) {
                  profileUrl = parentLink.href;
                }
                break;
              }
            }
          }

          // Buscar texto del comentario
          let commentText = '';
          const textSelectors = ['[data-e2e="comment-text"]', '.comment-text', '.eo1og1y5', '[class*="comment-body"]'];
          for (const ts of textSelectors) {
            const txtEl = item.querySelector(ts);
            if (txtEl) {
              commentText = txtEl.innerText || txtEl.textContent || '';
              break;
            }
          }

          // Fallback: buscar texto descartando botones
          if (!commentText) {
            const allSpans = item.querySelectorAll('div span, span span, p, div');
            for (const el of allSpans) {
              const txt = (el.textContent || '').trim();
              if (txt && txt.length > 3 && txt.length < 300 && !/^(me gusta|responder|compartir|ver más|\d+ seg|\d+ hr|\d+ min)$/i.test(txt)) {
                const hasButtonAncestor = el.closest('[data-e2e="comment-button"], .like-button, .reply-button');
                if (!hasButtonAncestor) {
                  commentText = txt;
                  break;
                }
              }
            }
          }

          const result = extractCommentData(item, authorName, profileUrl, commentText);
          if (result) {
            comments.push(result);
          }
        }
        if (reelItems.length > 0) break; // Solo necesitamos una selección que funcione
      }
    } else {
      // === CAPTURA PARA VIDEOS NORMALES ===
      // Estructura estándar de TikTok con data-e2e attributes
      const ttItems = document.querySelectorAll('[data-e2e="comment-item"], [class*="CommentItemContainer"]');

      for (const item of ttItems) {
        let authorName = '';
        let profileUrl = '';

        // Nombre de usuario
        const userLink = item.querySelector('a[href*="/@"], [data-e2e="comment-username-1"]');
        if (userLink) {
          authorName = (userLink.innerText || '').trim();
          profileUrl = userLink.href || '';
        } else {
          // Fallback: buscar en texto
          const nameSpans = item.querySelectorAll('span, div');
          for (const span of nameSpans) {
            const txt = (span.innerText || '').trim();
            if (txt && txt.length > 1 && txt.length < 50 && !['me gusta', 'responder', 'compartir'].includes(txt.toLowerCase())) {
              const parentA = span.closest('a');
              if (parentA && parentA.href.includes('@')) {
                authorName = txt;
                profileUrl = parentA.href;
                break;
              }
            }
          }
        }

        // Texto del comentario
        let commentText = '';
        const textElem = item.querySelector('[data-e2e="comment-level-1"], .comment-text');
        if (textElem) {
          commentText = textElem.innerText || '';
        } else {
          const divs = item.querySelectorAll('div');
          for (const div of divs) {
            const txt = (div.innerText || '').trim();
            if (txt && txt !== authorName && txt.length > 3 && !/^(me gusta|responder|compartir)$/i.test(txt)) {
              commentText = txt;
              break;
            }
          }
        }

        const result = extractCommentData(item, authorName, profileUrl, commentText);
        if (result) {
          comments.push(result);
        }
      }
    }

    diagnostic.commentBlocks = comments.length;
    diagnostic.commentBlocksWithAuthor = comments.length;
    diagnostic.sampleLinks = linkSamples.slice(0, 4);

    result = {
      post_url: href,
      post_title: document.title || `Publicación ${platform}`,
      platform,
      reactions,
      comments,
      diagnostic,
    };
  }
} catch (err) {
    console.error('Error en extracción de datos:', err);
    // Retornar estructura por defecto para evitar que popup.js falle
    result = {
      post_url: window.location.href,
      post_title: document.title || 'Publicación',
      platform,
      reactions: [],
      comments: [],
      diagnostic: { platform, error: err.message, reactionLinks: 0, commentBlocks: 0 },
    };
  }

  return result;
};
