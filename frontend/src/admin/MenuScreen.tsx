import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError, api, type MenuCategoryOut, type MenuItemOut } from '../api/client'
import { parseMoney } from '../lib/money'
import { Icon } from '../ui/Icon'
import { CategoryDot, Money } from '../ui/primitives'
import { CategoriesDialog } from './CategoriesDialog'
import { CATEGORIES_KEY, MENU_KEY } from './keys'
import { AdminIcon } from './icons'
import { categoryOptions, menuSections } from './menuSections'
import { Modal } from './Modal'
import { ErrorNote, SectionHeader, Toggle } from './parts'
import { centsToDecimal, decimalToInput, parsePriceInput } from './price'

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova')

type Dialog =
  | { kind: 'edit'; item: MenuItemOut | null; category?: string }
  | { kind: 'delete'; item: MenuItemOut }
  | { kind: 'categories' }

export function MenuScreen() {
  const queryClient = useQueryClient()
  const menu = useQuery({
    queryKey: MENU_KEY,
    queryFn: () => api.staff.menu.all(),
  })
  const categories = useQuery({
    queryKey: CATEGORIES_KEY,
    queryFn: () => api.staff.menu.categories.list(),
  })
  const [dialog, setDialog] = useState<Dialog | null>(null)
  // Salvare un piatto può creare una categoria e cambiare i conteggi: si ricaricano entrambi.
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: MENU_KEY }),
      queryClient.invalidateQueries({ queryKey: CATEGORIES_KEY }),
    ])

  const toggle = useMutation({
    mutationFn: (item: MenuItemOut) =>
      api.staff.menu.update(item.id, {
        name: item.name,
        category: item.category,
        price: item.price,
        available: !item.available,
      }),
    onSuccess: refresh,
  })

  if (menu.isPending || categories.isPending) return <p role="status">Caricamento del menù…</p>
  if (menu.isError) return <ErrorNote>{messageOf(menu.error)}</ErrorNote>
  if (categories.isError) return <ErrorNote>{messageOf(categories.error)}</ErrorNote>

  const items = menu.data
  const unavailable = items.filter((item) => !item.available).length
  const sections = menuSections(categories.data, items)

  return (
    <div style={{ maxWidth: 880, margin: '0 auto', padding: '10px 16px' }}>
      <SectionHeader
        title="Menù"
        sub={`${items.length} ${items.length === 1 ? 'piatto' : 'piatti'} · ${unavailable} non disponibili`}
        action={
          <div
            style={{
              display: 'flex',
              gap: 10,
              flexWrap: 'wrap',
              justifyContent: 'flex-end',
            }}
          >
            <button type="button" className="btn btn--ghost" onClick={() => setDialog({ kind: 'categories' })}>
              <AdminIcon name="tag" size={17} /> Categorie
            </button>
            <button type="button" className="btn" onClick={() => setDialog({ kind: 'edit', item: null })}>
              <Icon name="plus" size={17} /> Nuovo piatto
            </button>
          </div>
        }
      />

      {toggle.isError && (
        <div style={{ marginBottom: 16 }}>
          <ErrorNote>{messageOf(toggle.error)}</ErrorNote>
        </div>
      )}

      {items.length === 0 && (
        <p style={{ color: 'var(--text-2)', marginBottom: 20 }}>
          {categories.data.length === 0
            ? 'Il menù è vuoto: crea le categorie (Antipasti, Primi, Bevande…) e poi aggiungi i piatti.'
            : 'Il menù è vuoto: aggiungi il primo piatto.'}
        </p>
      )}

      {sections.map(({ category, items: list }) => (
        <section key={category} aria-label={category} style={{ marginBottom: 26 }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 9,
              margin: '0 2px 10px',
            }}
          >
            <CategoryDot category={category} size={9} />
            <h3 className="eyebrow">{category}</h3>
            <span style={{ flex: 1, height: 1, background: 'var(--border)' }} />
          </div>
          {list.length === 0 && (
            <div
              className="card"
              style={{
                padding: '13px 18px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12,
                color: 'var(--text-3)',
                fontSize: 14,
              }}
            >
              Nessun piatto in questa categoria
              <button
                type="button"
                className="btn btn--ghost"
                style={{ padding: '7px 13px', fontSize: 13 }}
                onClick={() => setDialog({ kind: 'edit', item: null, category })}
              >
                <Icon name="plus" size={15} /> Aggiungi un piatto
              </button>
            </div>
          )}
          {list.length > 0 && (
            <ul
              className="card stagger"
              style={{
                overflow: 'hidden',
                listStyle: 'none',
                margin: 0,
                padding: 0,
              }}
            >
              {list.map((item, index) => (
                <li
                  key={item.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 14,
                    padding: '13px 18px',
                    borderTop: index ? '1px solid var(--border)' : 'none',
                  }}
                >
                  <div style={{ flex: 1, opacity: item.available ? 1 : 0.55 }}>
                    <div style={{ fontSize: 15, fontWeight: 600 }}>{item.name}</div>
                    {!item.available && (
                      <span
                        style={{
                          fontSize: 11.5,
                          color: 'var(--accent-deep)',
                          fontWeight: 600,
                        }}
                      >
                        Non disponibile
                      </span>
                    )}
                  </div>
                  <Money
                    cents={parseMoney(String(item.price))}
                    style={{
                      fontWeight: 700,
                      fontSize: 15,
                      minWidth: 80,
                      textAlign: 'right',
                    }}
                  />
                  <Toggle
                    on={item.available}
                    label={`Disponibile: ${item.name}`}
                    disabled={toggle.isPending}
                    onChange={() => toggle.mutate(item)}
                  />
                  <button
                    type="button"
                    className="iconbtn"
                    aria-label={`Modifica ${item.name}`}
                    onClick={() => setDialog({ kind: 'edit', item })}
                  >
                    <AdminIcon name="edit" size={16} />
                  </button>
                  <button
                    type="button"
                    className="iconbtn"
                    style={{ color: 'var(--accent-deep)' }}
                    aria-label={`Elimina ${item.name}`}
                    onClick={() => setDialog({ kind: 'delete', item })}
                  >
                    <AdminIcon name="trash" size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}

      {dialog?.kind === 'edit' && (
        <DishForm
          item={dialog.item}
          initialCategory={dialog.category}
          categories={categories.data}
          onClose={() => setDialog(null)}
          onSaved={() => {
            setDialog(null)
            void refresh()
          }}
        />
      )}
      {dialog?.kind === 'categories' && (
        <CategoriesDialog categories={categories.data} onClose={() => setDialog(null)} />
      )}
      {dialog?.kind === 'delete' && (
        <DeleteDish
          item={dialog.item}
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null)
            void refresh()
          }}
        />
      )}
    </div>
  )
}

/** Valore della voce «Nuova categoria…» nella tendina (non può essere un nome: i nomi non sono vuoti). */
const NEW_CATEGORY = ''

function DishForm({
  item,
  initialCategory,
  categories,
  onClose,
  onSaved,
}: {
  item: MenuItemOut | null
  initialCategory?: string
  categories: MenuCategoryOut[]
  onClose: () => void
  onSaved: () => void
}) {
  const options = categoryOptions(categories, item?.category)
  const [name, setName] = useState(item?.name ?? '')
  const [choice, setChoice] = useState(item?.category ?? initialCategory ?? options[0] ?? NEW_CATEGORY)
  const [newCategory, setNewCategory] = useState('')
  const category = choice === NEW_CATEGORY ? newCategory : choice
  const [price, setPrice] = useState(item ? decimalToInput(item.price) : '')
  const [available, setAvailable] = useState(item?.available ?? true)
  const [priceError, setPriceError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: (payload: { name: string; category: string; price: string; available: boolean }) =>
      item ? api.staff.menu.update(item.id, payload) : api.staff.menu.create(payload),
    onSuccess: onSaved,
  })

  const canSave = name.trim() !== '' && category.trim() !== '' && price.trim() !== ''

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const cents = parsePriceInput(price)
    if (cents === null) {
      setPriceError('Inserisci un prezzo valido, con al massimo due decimali (es. 8,50)')
      return
    }
    setPriceError(null)
    save.mutate({
      name: name.trim(),
      category: category.trim(),
      price: centsToDecimal(cents),
      available,
    })
  }

  return (
    <Modal title={item ? 'Modifica piatto' : 'Nuovo piatto'} onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div>
            <label className="field-label" htmlFor="dish-name">
              Nome
            </label>
            <input
              id="dish-name"
              className="field"
              value={name}
              maxLength={120}
              onChange={(e) => setName(e.target.value)}
              placeholder="Es. Tagliolini al tartufo"
            />
          </div>
          <div style={{ display: 'flex', gap: 14 }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <label className="field-label" htmlFor="dish-category">
                Categoria
              </label>
              <select id="dish-category" className="field" value={choice} onChange={(e) => setChoice(e.target.value)}>
                {options.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
                <option value={NEW_CATEGORY}>Nuova categoria…</option>
              </select>
            </div>
            <div style={{ width: 140 }}>
              <label className="field-label" htmlFor="dish-price">
                Prezzo €
              </label>
              <input
                id="dish-price"
                className="field tnum"
                inputMode="decimal"
                value={price}
                aria-invalid={priceError !== null}
                aria-describedby={priceError ? 'dish-price-error' : undefined}
                onChange={(e) => {
                  setPrice(e.target.value)
                  setPriceError(null)
                }}
                placeholder="0.00"
              />
            </div>
          </div>
          {choice === NEW_CATEGORY && (
            <div>
              <label className="field-label" htmlFor="dish-new-category">
                Nome della nuova categoria
              </label>
              <input
                id="dish-new-category"
                className="field"
                value={newCategory}
                maxLength={60}
                placeholder="Es. Pizze"
                onChange={(e) => setNewCategory(e.target.value)}
              />
            </div>
          )}
          {priceError && (
            <p id="dish-price-error" role="alert" style={{ color: 'var(--danger-deep)', fontSize: 13.5 }}>
              {priceError}
            </p>
          )}
          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              fontSize: 14.5,
            }}
          >
            <Toggle on={available} onChange={setAvailable} label="Disponibile" />
            Disponibile
          </label>
          {save.isError && <ErrorNote>{messageOf(save.error)}</ErrorNote>}
        </div>
        <div
          style={{
            display: 'flex',
            gap: 10,
            marginTop: 26,
            justifyContent: 'flex-end',
          }}
        >
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Annulla
          </button>
          <button type="submit" className="btn" disabled={!canSave || save.isPending}>
            Salva piatto
          </button>
        </div>
      </form>
    </Modal>
  )
}

function DeleteDish({ item, onClose, onDone }: { item: MenuItemOut; onClose: () => void; onDone: () => void }) {
  const remove = useMutation({
    mutationFn: () => api.staff.menu.remove(item.id),
    onSuccess: onDone,
  })
  const hide = useMutation({
    mutationFn: () =>
      api.staff.menu.update(item.id, {
        name: item.name,
        category: item.category,
        price: item.price,
        available: false,
      }),
    onSuccess: onDone,
  })
  const error = remove.error ?? hide.error
  // Un piatto già ordinato non si cancella (i conti passati lo citano): si offre di nasconderlo.
  const alreadyOrdered = remove.error instanceof ApiError && remove.error.status === 409

  return (
    <Modal title="Eliminare il piatto?" role="alertdialog" onClose={onClose}>
      <p style={{ color: 'var(--text-2)', lineHeight: 1.5 }}>
        «{item.name}» verrà rimosso dal menù. L'operazione non si può annullare.
      </p>
      {error && (
        <div style={{ marginTop: 16 }}>
          <ErrorNote>{messageOf(error)}</ErrorNote>
        </div>
      )}
      <div
        style={{
          display: 'flex',
          gap: 10,
          marginTop: 26,
          justifyContent: 'flex-end',
          flexWrap: 'wrap',
        }}
      >
        <button type="button" className="btn btn--ghost" onClick={onClose}>
          Annulla
        </button>
        {alreadyOrdered && item.available && (
          <button type="button" className="btn btn--ok" disabled={hide.isPending} onClick={() => hide.mutate()}>
            Rendi non disponibile
          </button>
        )}
        {!alreadyOrdered && (
          <button type="button" className="btn btn--danger" disabled={remove.isPending} onClick={() => remove.mutate()}>
            Elimina
          </button>
        )}
      </div>
    </Modal>
  )
}
