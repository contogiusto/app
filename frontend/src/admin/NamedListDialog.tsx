import { useMutation } from '@tanstack/react-query'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError } from '../api/client'
import { Icon } from '../ui/Icon'
import { AdminIcon } from './icons'
import { Modal } from './Modal'
import { ErrorNote } from './parts'

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova')

type Props<T> = {
  title: string
  newLabel: string
  placeholder: string
  listLabel: string
  emptyText: string
  footnote?: string
  items: T[]
  /** Segno davanti al nome (es. il punto colorato della categoria). */
  lead?: (item: T) => ReactNode
  /** Riga sotto il nome (es. «3 piatti»). */
  describe: (item: T) => string
  /** Perché la voce non si può eliminare; niente = si può. */
  cannotRemove?: (item: T) => string | undefined
  /** Domanda da fare prima di eliminare; niente = si elimina subito. */
  confirmRemove?: (item: T) => string | undefined
  onCreate: (name: string) => Promise<unknown>
  onRename: (id: number, name: string) => Promise<unknown>
  onRemove: (id: number) => Promise<unknown>
  onReorder: (ids: number[]) => Promise<unknown>
  /** Rilegge i dati dopo ogni scrittura (e se il riordino fallisce: l'elenco era vecchio). */
  refresh: () => Promise<unknown>
  onClose: () => void
}

/** Finestra per un elenco di nomi ordinati dal ristoratore: categorie del menù e sale. */
export function NamedListDialog<T extends { id: number; name: string }>({
  title,
  newLabel,
  placeholder,
  listLabel,
  emptyText,
  footnote,
  items,
  lead,
  describe,
  cannotRemove,
  confirmRemove,
  onCreate,
  onRename,
  onRemove,
  onReorder,
  refresh,
  onClose,
}: Props<T>) {
  const inputId = useId()
  const [newName, setNewName] = useState('')
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null)
  const [confirming, setConfirming] = useState<number | null>(null)

  const create = useMutation({
    mutationFn: (name: string) => onCreate(name),
    onSuccess: async () => {
      setNewName('')
      await refresh()
    },
  })
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => onRename(id, name),
    onSuccess: async () => {
      setEditing(null)
      await refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (id: number) => onRemove(id),
    onSuccess: refresh,
    onSettled: () => setConfirming(null),
  })
  const reorder = useMutation({
    mutationFn: (ids: number[]) => onReorder(ids),
    onSuccess: refresh,
    onError: refresh,
  })

  const busy = create.isPending || rename.isPending || remove.isPending || reorder.isPending
  const error = create.error ?? rename.error ?? remove.error ?? reorder.error

  const move = (index: number, delta: -1 | 1) => {
    const ids = items.map((c) => c.id)
    const [id] = ids.splice(index, 1)
    ids.splice(index + delta, 0, id)
    reorder.mutate(ids)
  }

  const submitNew = (event: FormEvent) => {
    event.preventDefault()
    if (newName.trim()) create.mutate(newName.trim())
  }

  const submitRename = (event: FormEvent) => {
    event.preventDefault()
    if (editing && editing.name.trim()) rename.mutate({ id: editing.id, name: editing.name.trim() })
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submitNew} style={{ display: 'flex', gap: 10, alignItems: 'flex-end' }}>
        <div style={{ flex: 1 }}>
          <label className="field-label" htmlFor={inputId}>
            {newLabel}
          </label>
          <input
            id={inputId}
            className="field"
            value={newName}
            maxLength={60}
            placeholder={placeholder}
            onChange={(e) => setNewName(e.target.value)}
          />
        </div>
        <button type="submit" className="btn" disabled={busy || newName.trim() === ''}>
          <Icon name="plus" size={17} /> Aggiungi
        </button>
      </form>

      {error && (
        <div style={{ marginTop: 14 }}>
          <ErrorNote>{messageOf(error)}</ErrorNote>
        </div>
      )}

      {items.length === 0 ? (
        <p style={{ color: 'var(--text-2)', marginTop: 18, lineHeight: 1.5 }}>
          {emptyText}
        </p>
      ) : (
        <ul aria-label={listLabel} style={{ listStyle: 'none', margin: '18px 0 0', padding: 0 }}>
          {items.map((c, index) => (
            <li
              key={c.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 0',
                borderTop: index ? '1px solid var(--border)' : 'none',
              }}
            >
              {editing?.id === c.id ? (
                <form onSubmit={submitRename} style={{ flex: 1, display: 'flex', gap: 8 }}>
                  <input
                    className="field"
                    aria-label={`Nuovo nome di ${c.name}`}
                    value={editing.name}
                    maxLength={60}
                    autoFocus
                    onChange={(e) => setEditing({ id: c.id, name: e.target.value })}
                    onKeyDown={(e) => {
                      // Esc annulla la rinomina senza chiudere la finestra.
                      if (e.key === 'Escape') {
                        e.stopPropagation()
                        e.nativeEvent.stopImmediatePropagation()
                        setEditing(null)
                      }
                    }}
                  />
                  <button type="submit" className="btn" disabled={busy || editing.name.trim() === ''}>
                    Salva
                  </button>
                </form>
              ) : confirming === c.id ? (
                <div
                  role="group"
                  aria-label={`Conferma: elimina ${c.name}`}
                  style={{ flex: 1, minWidth: 0 }}
                  onKeyDown={(e) => {
                    // Esc annulla l'eliminazione senza chiudere la finestra.
                    if (e.key === 'Escape') {
                      e.stopPropagation()
                      e.nativeEvent.stopImmediatePropagation()
                      setConfirming(null)
                    }
                  }}
                >
                  <p role="alert" style={{ color: 'var(--text-2)', lineHeight: 1.5, overflowWrap: 'anywhere' }}>
                    {confirmRemove?.(c)}
                  </p>
                  <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 10 }}>
                    <button type="button" className="btn btn--ghost" autoFocus onClick={() => setConfirming(null)}>
                      Annulla
                    </button>
                    <button
                      type="button"
                      className="btn btn--danger"
                      disabled={busy}
                      onClick={() => remove.mutate(c.id)}
                    >
                      Elimina
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  {lead?.(c)}
                  <div style={{ flex: 1, minWidth: 0, marginLeft: lead ? 6 : 0 }}>
                    <div style={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{c.name}</div>
                    <div style={{ fontSize: 12.5, color: 'var(--text-3)' }}>{describe(c)}</div>
                  </div>
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label={`Sposta su ${c.name}`}
                    disabled={busy || index === 0}
                    onClick={() => move(index, -1)}
                  >
                    <AdminIcon name="up" size={17} />
                  </button>
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label={`Sposta giù ${c.name}`}
                    disabled={busy || index === items.length - 1}
                    onClick={() => move(index, 1)}
                  >
                    <AdminIcon name="down" size={17} />
                  </button>
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label={`Rinomina ${c.name}`}
                    disabled={busy}
                    onClick={() => setEditing({ id: c.id, name: c.name })}
                  >
                    <AdminIcon name="edit" size={16} />
                  </button>
                  <button
                    type="button"
                    className="iconbtn"
                    style={{ color: 'var(--accent-deep)' }}
                    aria-label={`Elimina ${c.name}`}
                    disabled={busy || cannotRemove?.(c) !== undefined}
                    title={cannotRemove?.(c)}
                    onClick={() => (confirmRemove?.(c) === undefined ? remove.mutate(c.id) : setConfirming(c.id))}
                  >
                    <AdminIcon name="trash" size={16} />
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      {footnote && (
        <p style={{ fontSize: 12.5, color: 'var(--text-3)', marginTop: 12, lineHeight: 1.45 }}>{footnote}</p>
      )}

      <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 22 }}>
        <button type="button" className="btn btn--ghost" onClick={onClose}>
          Fatto
        </button>
      </div>
    </Modal>
  )
}
