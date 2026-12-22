import type { AccountActivity, PostAccountActivity, SocialAccount, SocialPlatform } from '../types';

/** Fila del editor: sin `id` es una cuenta nueva. */
export interface SocialAccountDraft {
  id?: string;
  key: string;
  platform: SocialPlatform;
  username: string;
  profile_url: string;
}

interface AccountOwner {
  social_accounts?: SocialAccount[];
  facebook_account?: string | null;
  tiktok_account?: string | null;
}

const isLink = (text: string) => /^https?:\/\//i.test(text) || /(facebook|fb|tiktok)\.com/i.test(text);

const defaultUrl = (platform: SocialPlatform, username: string) => {
  const handle = username.trim().replace(/^@/, '');
  return platform === 'FACEBOOK' ? `https://facebook.com/${handle}` : `https://tiktok.com/@${handle}`;
};

/** Enlace para abrir el perfil. Un nombre visible con espacios no identifica ningún perfil. */
export const accountUrl = (platform: SocialPlatform, username?: string | null, profileUrl?: string | null) => {
  if (profileUrl) return profileUrl;
  const name = (username || '').trim();
  if (!name) return null;
  if (isLink(name)) return /^https?:\/\//i.test(name) ? name : `https://${name}`;
  return /\s/.test(name) ? null : defaultUrl(platform, name);
};

/** Cuentas del funcionario en una red, la principal primero. */
export const accountsOf = (owner: AccountOwner, platform: SocialPlatform): SocialAccount[] => {
  if (owner.social_accounts) return owner.social_accounts.filter((a) => a.platform === platform);
  const single = platform === 'FACEBOOK' ? owner.facebook_account : owner.tiktok_account;
  return single ? [{ platform, username: single, is_primary: true }] : [];
};

/** Texto en minúsculas para buscar por cualquiera de las cuentas. */
export const accountsSearchText = (accounts: Array<{ username?: string | null; profile_url?: string | null }>) =>
  accounts.map((a) => `${a.username || ''} ${a.profile_url || ''}`).join(' ').toLowerCase();

/** Usuarios de todas las cuentas de una fila de la matriz. */
export const matrixHandles = (row: {
  accounts?: AccountActivity[];
  facebook_handle?: string;
  tiktok_handle?: string;
}): string[] => {
  const names = [row.facebook_handle, row.tiktok_handle, ...(row.accounts || []).map((a) => a.username)];
  return Array.from(new Set(names.filter((n): n is string => Boolean(n))));
};

/**
 * Cuentas del funcionario en la red de una publicación, con lo que hizo cada una en ella.
 * Lo que consta sin indicar la cuenta va al final, como «sin identificar».
 */
export const accountsForPost = (
  accounts: AccountActivity[],
  post: { platform: string; accounts?: PostAccountActivity[] }
): AccountActivity[] => {
  const platform: SocialPlatform = post.platform.toUpperCase() === 'TIKTOK' ? 'TIKTOK' : 'FACEBOOK';
  const activity = post.accounts || [];
  const totals = (a?: PostAccountActivity) => ({
    total_reactions: a?.reaction_type ? 1 : 0,
    total_comments: a?.comment_text ? 1 : 0,
    total_shares: a?.shared ? 1 : 0,
  });
  const linked = accounts
    .filter((a) => a.platform === platform && a.account_id)
    .map((a) => ({ ...a, ...totals(activity.find((p) => p.account_id === a.account_id)) }));
  const unidentified = activity.filter((p) => !p.account_id).map((p) => ({ platform, ...totals(p) }));
  return [...linked, ...unidentified];
};

let draftCounter = 0;
export const newDraft = (platform: SocialPlatform): SocialAccountDraft => ({
  key: `draft-${++draftCounter}`,
  platform,
  username: '',
  profile_url: '',
});

export const draftsFrom = (owner: AccountOwner): SocialAccountDraft[] =>
  (['FACEBOOK', 'TIKTOK'] as SocialPlatform[]).flatMap((platform) => {
    const accounts = accountsOf(owner, platform);
    if (!accounts.length) return [newDraft(platform)];
    return accounts.map((a) => ({
      ...newDraft(platform),
      id: a.id,
      username: a.username,
      profile_url: a.profile_url || '',
    }));
  });

/** Al cambiar el usuario se descarta el enlace que solo repetía el usuario anterior. */
export const renameDraft = (draft: SocialAccountDraft, username: string): SocialAccountDraft => {
  const plain = (url: string) => url.toLowerCase().replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '');
  const derived = plain(draft.profile_url) === plain(defaultUrl(draft.platform, draft.username));
  return { ...draft, username, profile_url: derived || isLink(username) ? '' : draft.profile_url };
};

/** Lista que se envía al servidor: las filas vacías no cuentan. */
export const draftsToPayload = (drafts: SocialAccountDraft[]) =>
  drafts
    .filter((d) => d.username.trim() || d.profile_url.trim())
    .map((d) => ({
      id: d.id,
      platform: d.platform,
      username: d.username.trim(),
      profile_url: d.profile_url.trim() || null,
    }));
