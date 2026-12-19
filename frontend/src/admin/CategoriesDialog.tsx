import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError, api, type MenuCategoryOut } from '../api/client'
import { Icon } from '../ui/Icon'
import { CategoryDot } from '../ui/primitives'
import { AdminIcon } from './icons'
import { dishCount } from './menuSections'
import { Modal } from './Modal'
import { CATEGORIES_KEY, MENU_KEY } from './keys'
import { ErrorNote } from './parts'

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova')

/**
 * Gestione delle categorie: nuova, rinomina, sposta su/giù, elimina (solo se vuota). Rinominare
 * sposta con sé i piatti (lo fa il server), quindi dopo ogni scrittura si ricaricano anche i piatti.
 */
export function CategoriesDialog({ categories, onClose }: { categories: MenuCategoryOut[]; onClose: () => void }) {
  const queryClient = useQueryClient()
  const [newName, setNewName] = useState('')
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null)

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: CATEGORIES_KEY }),
      queryClient.invalidateQueries({ queryKey: MENU_KEY }),
    ])

  const create = useMutation({
    mutationFn: (name: string) => api.staff.menu.categories.create(name),
    onSuccess: async () => {
      setNewName('')
      await refresh()
    },
  })
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => api.staff.menu.categories.rename(id, name),
    onSuccess: async () => {
      setEditing(null)
      await refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.staff.menu.categories.remove(id),
    onSuccess: refresh,
  })
  const reorder = useMutation({
    mutationFn: (ids: number[]) => api.staff.menu.categories.reorder(ids),
    onSuccess: (list) => {
      queryClient.setQueryData(CATEGORIES_KEY, list)
      return refresh()
    },
    onError: refresh,
  })

  const busy = create.isPending || rename.isPending || remove.isPending || reorder.isPending
  const error = create.error ?? rename.error ?? remove.error ?? reorder.error

  const move = (index: number, delta: -1 | 1) => {
    const ids = categories.map((c) => c.id)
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
    <Modal title="Categorie del menù" onClose={onClose}>
      <form onSubmit={submitNew} style={{ display: 'flex', gap: 10, alignItems: 'flex-end' }}>
        <div style={{ flex: 1 }}>
          <label className="field-label" htmlFor="category-new">
            Nuova categoria
          </label>
          <input
            id="category-new"
            className="field"
            value={newName}
            maxLength={60}
            placeholder="Es. Antipasti"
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

      {categories.length === 0 ? (
        <p style={{ color: 'var(--text-2)', marginTop: 18, lineHeight: 1.5 }}>
          Ancora nessuna categoria: aggiungi quelle del tuo menù (Antipasti, Primi, Bevande…) e le ritroverai nella
          tendina quando crei un piatto.
        </p>
      ) : (
        <ul aria-label="Categorie" style={{ listStyle: 'none', margin: '18px 0 0', padding: 0 }}>
          {categories.map((c, index) => (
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
              ) : (
                <>
                  <CategoryDot category={c.name} size={9} />
                  <div style={{ flex: 1, minWidth: 0, marginLeft: 6 }}>
                    <div style={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{c.name}</div>
                    <div style={{ fontSize: 12.5, color: 'var(--text-3)' }}>{dishCount(c.item_count)}</div>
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
                    disabled={busy || index === categories.length - 1}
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
                    disabled={busy || c.item_count > 0}
                    title={c.item_count > 0 ? 'Ha dei piatti: spostali o eliminali prima' : undefined}
                    onClick={() => remove.mutate(c.id)}
                  >
                    <AdminIcon name="trash" size={16} />
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      {categories.some((c) => c.item_count > 0) && (
        <p
          style={{
            fontSize: 12.5,
            color: 'var(--text-3)',
            marginTop: 12,
            lineHeight: 1.45,
          }}
        >
          Si eliminano solo le categorie senza piatti. Rinominando una categoria i suoi piatti la seguono.
        </p>
      )}

      <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 22 }}>
        <button type="button" className="btn btn--ghost" onClick={onClose}>
          Fatto
        </button>
      </div>
    </Modal>
  )
}
