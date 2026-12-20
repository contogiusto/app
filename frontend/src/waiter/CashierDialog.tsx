import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { centsToDecimal, parsePriceInput } from '../admin/price'
import { api, type OrderItem } from '../api/client'
import { parseMoney } from '../lib/money'
import { Money, Stepper } from '../ui/primitives'
import { ErrorNote, Overlay } from './parts'
import { useRefresh } from './queries'

type Props = {
  sessionId: number
  tableNumber: number
  /** Quanto resta da pagare al tavolo, in centesimi (lo ha calcolato il server). */
  remainingCents: number
  /** Di cui extra non pagati: l'importo libero non li copre, si registrano per piatto. */
  extrasRemainingCents?: number
  items: OrderItem[]
  onClose: () => void
}

type Tab = 'amount' | 'items'

/**
 * Il cameriere registra un pagamento fatto direttamente alla cassa da chi non usa l'app:
 * a importo libero o scegliendo i piatti. Nasce già incassato ed è intestato a «Cliente alla cassa».
 */
export function CashierDialog({
  sessionId,
  tableNumber,
  remainingCents,
  extrasRemainingCents = 0,
  items,
  onClose,
}: Props) {
  const refresh = useRefresh()
  const [tab, setTab] = useState<Tab>('amount')
  const [amountText, setAmountText] = useState('')
  const [selection, setSelection] = useState<Record<number, number>>({})
  const [people, setPeople] = useState(1)

  const free = items.filter((item) => item.quantity - item.paid_quantity > 0)
  const itemsCents = free.reduce(
    (sum, item) => sum + parseMoney(item.unit_price) * (selection[item.id] ?? 0),
    0,
  )
  const chosen = free.filter((item) => (selection[item.id] ?? 0) > 0)
  // Soli extra: non sono la quota di nessuno, quindi 0 persone (il server fa lo stesso).
  const onlyExtras = tab === 'items' && chosen.length > 0 && chosen.every((item) => item.extra)
  const typedCents = parsePriceInput(amountText)
  const cents = tab === 'amount' ? typedCents : itemsCents
  // L'importo libero copre solo il conto iniziale (ADR 0005).
  const limitCents = tab === 'amount' ? remainingCents - extrasRemainingCents : remainingCents
  const tooHigh = cents !== null && cents > limitCents
  const valid = cents !== null && cents > 0 && !tooHigh

  const record = useMutation({
    mutationFn: () =>
      api.staff.payments.recordCashier(
        sessionId,
        tab === 'amount'
          ? { amount: centsToDecimal(cents ?? 0), people }
          : {
              items: Object.entries(selection)
                .filter(([, quantity]) => quantity > 0)
                .map(([id, quantity]) => ({ order_item_id: Number(id), quantity })),
              people: onlyExtras ? 0 : people,
            },
      ),
    onSuccess: () => onClose(),
    onSettled: () => refresh(),
  })

  return (
    <Overlay label={`Pagamento alla cassa, tavolo ${tableNumber}`} placement="center" onClose={onClose}>
      <h3 className="display" style={{ fontSize: 20, marginBottom: 6 }}>
        Pagamento alla cassa
      </h3>
      <p style={{ color: 'var(--text-2)', fontSize: 13.5, marginBottom: 14 }}>
        Per chi paga senza l’app. Resta da pagare <Money cents={remainingCents} />.
      </p>

      <div role="group" aria-label="Cosa ha pagato" style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
        <button
          type="button"
          className={tab === 'amount' ? 'btn' : 'btn btn--ghost'}
          aria-pressed={tab === 'amount'}
          onClick={() => setTab('amount')}
        >
          Importo
        </button>
        <button
          type="button"
          className={tab === 'items' ? 'btn' : 'btn btn--ghost'}
          aria-pressed={tab === 'items'}
          onClick={() => setTab('items')}
        >
          Piatti
        </button>
      </div>

      {tab === 'amount' ? (
        <div style={{ marginBottom: 14 }}>
          <label className="field-label" htmlFor="cashier-amount">
            Importo pagato (€)
          </label>
          <input
            id="cashier-amount"
            className="field tnum"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0,00"
            value={amountText}
            data-autofocus
            onChange={(event) => setAmountText(event.target.value)}
          />
        </div>
      ) : free.length === 0 ? (
        <p style={{ color: 'var(--text-3)', fontSize: 13.5, marginBottom: 14 }}>
          Tutti i piatti sono già stati pagati.
        </p>
      ) : (
        <div style={{ maxHeight: '38vh', overflowY: 'auto', margin: '0 0 14px' }}>
          <ItemList
            label="Piatti da incassare"
            items={free.filter((item) => !item.extra)}
            selection={selection}
            onChange={(id, value) => setSelection((prev) => ({ ...prev, [id]: value }))}
          />
          {free.some((item) => item.extra) && (
            <>
              <p className="eyebrow" style={{ margin: '12px 2px 4px' }}>
                Extra
              </p>
              <ItemList
                label="Extra da incassare"
                items={free.filter((item) => item.extra)}
                selection={selection}
                onChange={(id, value) => setSelection((prev) => ({ ...prev, [id]: value }))}
              />
            </>
          )}
        </div>
      )}

      {onlyExtras ? (
        <p style={{ fontSize: 13, color: 'var(--text-3)', marginBottom: 14 }}>
          Solo extra: non conta come quota di nessuno.
        </p>
      ) : (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
          <span style={{ fontSize: 13.5, fontWeight: 600 }}>Per quante persone</span>
          <Stepper label="persone" value={people} min={1} max={100} onChange={setPeople} />
        </div>
      )}

      {tab === 'items' && (
        <p className="tnum" style={{ fontSize: 14.5, fontWeight: 600, marginBottom: 12 }}>
          Totale piatti <Money cents={itemsCents} />
        </p>
      )}
      {tooHigh && (
        <p role="alert" style={{ color: 'var(--danger-deep)', fontSize: 13.5, fontWeight: 600, marginBottom: 12 }}>
          {tab === 'amount' && extrasRemainingCents > 0 ? (
            <>
              L’importo libero copre il conto iniziale: al massimo <Money cents={limitCents} />. Gli
              extra si registrano per piatto.
            </>
          ) : (
            <>
              Supera il residuo: al massimo <Money cents={limitCents} />.
            </>
          )}
        </p>
      )}
      <div style={{ marginBottom: 14 }}>
        <ErrorNote error={record.error} />
      </div>
      <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
        <button type="button" className="btn btn--ghost" onClick={onClose}>
          Annulla
        </button>
        <button type="button" className="btn" disabled={!valid || record.isPending} onClick={() => record.mutate()}>
          Registra pagamento
        </button>
      </div>
    </Overlay>
  )
}

type ItemListProps = {
  label: string
  items: OrderItem[]
  selection: Record<number, number>
  onChange: (itemId: number, quantity: number) => void
}

/** Voci ancora da pagare, con la quantità da incassare. */
function ItemList({ label, items, selection, onChange }: ItemListProps) {
  return (
    <ul aria-label={label} style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {items.map((item, index) => {
        const left = item.quantity - item.paid_quantity
        return (
          <li
            key={item.id}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              padding: '9px 2px',
              borderTop: index ? '1px solid var(--border)' : 'none',
            }}
          >
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 14 }}>{item.name}</div>
              <div className="tnum" style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
                <Money cents={parseMoney(item.unit_price)} /> · {left} disp.
              </div>
            </div>
            <Stepper
              label={item.name}
              value={selection[item.id] ?? 0}
              min={0}
              max={left}
              onChange={(value) => onChange(item.id, value)}
            />
          </li>
        )
      })}
    </ul>
  )
}
