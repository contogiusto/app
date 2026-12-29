import type { ReactNode } from 'react'

/** Titolo di sezione con sottotitolo e azione principale (come `Header` del prototipo). */
export function SectionHeader({
  title,
  sub,
  action,
  wrap = false,
}: {
  title: string
  sub?: string
  action?: ReactNode
  /** Con più pulsanti: se non c'è posto accanto al titolo vanno a capo. */
  wrap?: boolean
}) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'flex-end',
        justifyContent: 'space-between',
        marginBottom: 26,
        gap: 16,
        flexWrap: wrap ? 'wrap' : 'nowrap',
      }}
    >
      <div>
        <h2 className="display" style={{ fontSize: 28, lineHeight: 1.15 }}>
          {title}
        </h2>
        {sub && <p style={{ color: 'var(--text-3)', fontSize: 13.5, marginTop: 7 }}>{sub}</p>}
      </div>
      {action}
    </div>
  )
}

/** Interruttore on/off (role="switch"): `label` dice allo screen reader cosa cambia. */
export function Toggle({
  on,
  onChange,
  label,
  disabled,
}: {
  on: boolean
  onChange: (next: boolean) => void
  label: string
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!on)}
      style={{
        width: 42,
        height: 25,
        borderRadius: 99,
        border: 'none',
        padding: 3,
        background: on ? 'var(--ok)' : 'var(--border-strong)',
        transition: 'background .2s',
        flexShrink: 0,
        opacity: disabled ? 0.6 : 1,
      }}
    >
      <span
        style={{
          display: 'block',
          width: 19,
          height: 19,
          borderRadius: '50%',
          background: 'var(--on-accent)',
          boxShadow: 'var(--shadow-sm)',
          transform: on ? 'translateX(17px)' : 'none',
          transition: 'transform .2s var(--ease)',
        }}
      />
    </button>
  )
}

/** Errore dell'API sotto un modulo o in cima a un elenco. */
export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      style={{
        color: 'var(--danger-deep)',
        background: 'var(--danger-tint)',
        borderRadius: 10,
        padding: '10px 14px',
        fontSize: 14,
        lineHeight: 1.4,
      }}
    >
      {children}
    </p>
  )
}
