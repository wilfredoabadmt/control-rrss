import React from 'react';
import { Facebook, Plus, Trash2 } from 'lucide-react';
import type { AccountActivity, SocialAccount, SocialPlatform } from '../types';
import { SocialAccountDraft, accountUrl, newDraft, renameDraft } from '../utils/socialAccounts';

const NETWORKS: Record<SocialPlatform, { label: string; short: string; text: string; placeholder: string }> = {
  FACEBOOK: { label: 'Facebook', short: 'FB', text: '#60a5fa', placeholder: 'Usuario o enlace del perfil' },
  TIKTOK: { label: 'TikTok', short: 'TT', text: '#f472b6', placeholder: '@usuario o enlace del perfil' },
};

const PlatformIcon: React.FC<{ platform: SocialPlatform; size?: number }> = ({ platform, size = 13 }) =>
  platform === 'FACEBOOK' ? (
    <Facebook size={size} color="#1877f2" style={{ flexShrink: 0 }} />
  ) : (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="#f472b6"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flexShrink: 0 }}
      aria-hidden="true"
    >
      <path d="M9 12a4 4 0 1 0 4 4V4a5 5 0 0 0 5 5" />
    </svg>
  );

const displayName = (username?: string | null) => {
  const name = (username || '').replace(/^https?:\/\//, '').replace(/^(www\.)?(facebook|tiktok)\.com\//, '');
  return /\s/.test(name) ? name : `@${name.replace(/^@/, '')}`;
};

// ---------------------------------------------------------------------------
// Editor: tantas cuentas por red como tenga el funcionario
// ---------------------------------------------------------------------------

export const SocialAccountsEditor: React.FC<{
  value: SocialAccountDraft[];
  onChange: (value: SocialAccountDraft[]) => void;
  /** Motivo por el que no se pudo guardar; el aviso de la página queda detrás del formulario. */
  error?: string;
}> = ({ value, onChange, error }) => {
  const replace = (key: string, next: SocialAccountDraft) => onChange(value.map((d) => (d.key === key ? next : d)));

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '14px' }}>
      {(Object.keys(NETWORKS) as SocialPlatform[]).map((platform) => {
        const network = NETWORKS[platform];
        const rows = value.filter((d) => d.platform === platform);
        return (
          <div key={platform} role="group" aria-label={`Cuentas de ${network.label}`}>
            <div className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <PlatformIcon platform={platform} size={14} /> Cuentas de {network.label}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {rows.map((draft, index) => (
                <div key={draft.key} style={{ display: 'flex', gap: '6px', alignItems: 'flex-start' }}>
                  <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    <input
                      type="text"
                      className="form-input"
                      value={draft.username}
                      onChange={(e) => replace(draft.key, renameDraft(draft, e.target.value))}
                      placeholder={network.placeholder}
                      aria-label={`Cuenta ${index + 1} de ${network.label}`}
                    />
                    {draft.profile_url && (
                      <input
                        type="text"
                        className="form-input"
                        value={draft.profile_url}
                        onChange={(e) => replace(draft.key, { ...draft, profile_url: e.target.value })}
                        aria-label={`Enlace de la cuenta ${index + 1} de ${network.label}`}
                        style={{ fontSize: '0.74rem', padding: '5px 10px', color: 'var(--text-muted)' }}
                      />
                    )}
                    {index === 0 && rows.length > 1 && (
                      <span style={{ fontSize: '0.7rem', color: 'var(--text-faint)' }}>Cuenta principal</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => onChange(value.filter((d) => d.key !== draft.key))}
                    title="Quitar esta cuenta"
                    aria-label={`Quitar la cuenta ${index + 1} de ${network.label}`}
                    style={{
                      padding: '9px',
                      background: 'transparent',
                      border: '1px solid var(--border-subtle)',
                      borderRadius: 'var(--radius-sm)',
                      color: '#f87171',
                      cursor: 'pointer',
                      display: 'flex',
                    }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                onClick={() => onChange([...value, newDraft(platform)])}
                style={{
                  alignSelf: 'flex-start',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  padding: '6px 10px',
                  background: 'transparent',
                  border: '1px dashed var(--border-subtle)',
                  borderRadius: 'var(--radius-sm)',
                  color: network.text,
                  fontSize: '0.78rem',
                  cursor: 'pointer',
                }}
              >
                <Plus size={13} /> Agregar cuenta de {network.label}
              </button>
            </div>
          </div>
        );
      })}
      {error && (
        <div role="alert" style={{ gridColumn: '1 / -1', color: '#fca5a5', fontSize: '0.8rem', lineHeight: 1.4 }}>
          {error}
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------
// Lista de cuentas con enlace al perfil
// ---------------------------------------------------------------------------

export const SocialAccountLinks: React.FC<{
  platform: SocialPlatform;
  accounts: SocialAccount[];
  emptyText?: string;
}> = ({ platform, accounts, emptyText }) => {
  if (!accounts.length) {
    return <span style={{ fontSize: '0.74rem', color: 'var(--text-faint)' }}>{emptyText || '-'}</span>;
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: '4px' }}>
      {accounts.map((account) => {
        const url = accountUrl(platform, account.username, account.profile_url);
        const content = (
          <>
            <PlatformIcon platform={platform} />
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '96px' }}>
              {displayName(account.username)}
            </span>
          </>
        );
        const style: React.CSSProperties = {
          display: 'inline-flex',
          alignItems: 'center',
          gap: '5px',
          color: NETWORKS[platform].text,
          fontSize: '0.76rem',
          fontWeight: 500,
          textDecoration: 'none',
        };
        return url ? (
          <a
            key={account.id || account.username}
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            title={account.username}
            style={style}
          >
            {content}
          </a>
        ) : (
          <span key={account.id || account.username} title={account.username} style={style}>
            {content}
          </span>
        );
      })}
    </div>
  );
};

// ---------------------------------------------------------------------------
// Desglose de reacciones y comentarios por cuenta
// ---------------------------------------------------------------------------

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export const AccountBreakdown: React.FC<{ accounts: AccountActivity[]; detailed?: boolean; emptyText?: string }> = ({
  accounts,
  detailed = false,
  emptyText = 'Sin cuentas vinculadas',
}) => {
  if (!accounts.length) {
    return <span style={{ fontSize: '0.72rem', color: 'var(--text-faint)' }}>{emptyText}</span>;
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: detailed ? '7px' : '3px' }}>
      {accounts.map((account) => {
        const network = NETWORKS[account.platform] || NETWORKS.FACEBOOK;
        const name = account.username ? displayName(account.username) : 'Cuenta sin identificar';
        const activity = [
          plural(account.total_reactions, 'reacción', 'reacciones'),
          plural(account.total_comments, 'comentario', 'comentarios'),
          ...(account.total_shares ? [plural(account.total_shares, 'compartido', 'compartidos')] : []),
        ].join(', ');
        const url = account.username ? accountUrl(account.platform, account.username, account.profile_url) : null;
        return (
          <div
            key={`${account.platform}-${account.account_id || 'sin-cuenta'}`}
            title={`${network.label} ${name}: ${activity}${
              account.username ? '' : '. Capturas anteriores que no indican con qué cuenta se hicieron'
            }`}
            style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: detailed ? '0.8rem' : '0.71rem' }}
          >
            <PlatformIcon platform={account.platform} size={detailed ? 14 : 11} />
            <span
              style={{
                color: account.username ? network.text : 'var(--text-faint)',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
                maxWidth: detailed ? undefined : '105px',
              }}
            >
              {detailed && url ? (
                <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: 'inherit', textDecoration: 'none' }}>
                  {name}
                </a>
              ) : (
                name
              )}
            </span>
            <span style={{ marginLeft: 'auto', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
              {detailed ? activity : `${account.total_reactions} R · ${account.total_comments} C`}
            </span>
          </div>
        );
      })}
    </div>
  );
};
