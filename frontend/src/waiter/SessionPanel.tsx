import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type OrderItem, type PaymentOut, type StaffTable } from '../api/client'
import { parseMoney } from '../lib/money'
import { Icon } from '../ui/Icon'
import { CenterMessage } from '../ui/layout'
import { PaidItems } from '../ui/PaidItems'
import { Initial, Money, Progress } from '../ui/primitives'
import { CloseDialog } from './CloseDialog'
import { CashierDialog } from './CashierDialog'
import { paidRatio, paymentModeLabel } from './logic'
import { MenuPicker } from './MenuPicker'
import { ErrorNote } from './parts'
import { useRefresh, useSessionData } from './queries'

// Dopo il primo pagamento il conto iniziale non cambia più: i piatti nuovi sono extra (ADR 0005).
const EXTRAS_AFTER_PAYMENTS =
  'Ci sono già pagamenti: la comanda iniziale non si modifica, i nuovi piatti vanno negli extra.'

type Props = {
  sessionId: number
  table: StaffTable
  /** Si torna al tavolo (libero) dopo aver guardato una sessione ormai chiusa. */
  onLeave: () => void
}

/** Una sessione: comanda, stato dei pagamenti, conferma dei contanti e chiusura forzata. */
export function SessionPanel({ sessionId, table, onLeave }: Props) {
  const { session, orders, payments } = useSessionData(sessionId)
  const refresh = useRefresh()
  const [picking, setPicking] = useState(false)
  const [closing, setClosing] = useState(false)
  const [cashier, setCashier] = useState(false)

  const remove = useMutation({
    mutationFn: (itemId: number) => api.staff.orders.remove(sessionId, itemId),
    onSettled: () => refresh(),
  })
  const confirm = useMutation({
    mutationFn: (paymentId: number) => api.staff.payments.confirmCash(paymentId),
    onSettled: () => refresh(),
  })

  if (session.isPending) return <CenterMessage icon="clock" title="Caricamento…" role="status" />
  if (!session.data) {
    return <CenterMessage role="alert" icon="lock" title="Sessione non disponibile" body={session.error?.message} />
  }

  const { coperti } = session.data
  const closed = session.data.status === 'CLOSED'
  const payList = payments.data?.items ?? []
  const hasPayments = payList.length > 0
  const items = orders.data?.items ?? []
  const initial = items.filter((item) => !item.extra)
  const extras = items.filter((item) => item.extra)
  const dishes = initial.reduce((sum, item) => sum + item.quantity, 0)
  /** Una voce si toglie a sessione aperta: la comanda iniziale prima del primo pagamento,
   * un extra finché nessuno l'ha pagato (lo stesso controllo del server). */
  const removable = (item: OrderItem) =>
    !closed && (item.extra ? item.paid_quantity === 0 : !hasPayments)
  const totalCents = parseMoney(session.data.total)

  return (
    <div>
      <div
        style={{
          padding: '18px 22px',
          border: '1px solid var(--border)',
          borderRadius: 'var(--r-lg)',
          background: 'var(--surface)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 16,
          flexWrap: 'wrap',
          marginBottom: 14,
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h2 className="display" style={{ fontSize: 24 }}>
              Tavolo {table.number}
            </h2>
            <span className={`chip ${closed ? 'chip--text' : 'chip--ok'}`}>
              <span className="dot" />
              {closed ? 'Chiusa' : 'Aperta'}
            </span>
          </div>
          <div style={{ display: 'flex', gap: 16, marginTop: 7, fontSize: 13, color: 'var(--text-3)' }}>
            <span>{coperti} coperti</span>
            <span>
              Totale <Money cents={totalCents} />
            </span>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {closed ? (
            <button type="button" className="btn btn--ghost" onClick={onLeave}>
              Torna al tavolo
            </button>
          ) : (
            <>
              <button type="button" className="btn btn--ghost" onClick={() => setClosing(true)}>
                Chiudi sessione
              </button>
              <button type="button" className="btn" onClick={() => setPicking(true)}>
                <Icon name="plus" size={17} /> {hasPayments ? 'Aggiungi extra' : 'Aggiungi ordine'}
              </button>
            </>
          )}
        </div>
      </div>

      {payments.data && (
        <BillStrip
          totalCents={totalCents}
          paidCents={parseMoney(payments.data.paid_total)}
          remainingCents={parseMoney(payments.data.remaining)}
          payments={payList}
        />
      )}

      <div style={{ display: 'grid', gap: 10, marginBottom: 14 }}>
        <ErrorNote error={remove.error ?? confirm.error ?? orders.error ?? payments.error} />
        {hasPayments && !closed && (
          <p style={{ fontSize: 13, color: 'var(--text-3)' }}>{EXTRAS_AFTER_PAYMENTS}</p>
        )}
      </div>

      <div className="waiter__cols">
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <h3 style={{ fontSize: 15 }}>Comanda</h3>
            <span style={{ fontSize: 12.5, color: 'var(--text-3)' }} className="tnum">
              {dishes} {dishes === 1 ? 'piatto' : 'piatti'}
            </span>
          </div>
          <div className="card" style={{ overflow: 'hidden' }}>
            {orders.isPending && <p role="status" style={{ padding: 24, textAlign: 'center', color: 'var(--text-3)' }}>Caricamento…</p>}
            {orders.data && items.length === 0 && (
              <p style={{ padding: 24, textAlign: 'center', color: 'var(--text-3)', fontSize: 13.5 }}>
                Nessun piatto. Aggiungi dalla comanda.
              </p>
            )}
            {initial.length > 0 && (
              <OrderLines
                label="Comanda"
                items={initial}
                showRemove={!closed}
                canRemove={removable}
                busy={remove.isPending}
                onRemove={(id) => remove.mutate(id)}
              />
            )}
            {orders.data && initial.length > 0 && (
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  padding: '12px 14px',
                  borderTop: '1.5px solid var(--border-strong)',
                  background: 'var(--surface-2)',
                  fontWeight: 700,
                }}
              >
                <span>{extras.length > 0 ? 'Totale iniziale' : 'Totale'}</span>
                <Money cents={parseMoney(orders.data.initial_total)} />
              </div>
            )}
          </div>

          {orders.data && extras.length > 0 && (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '18px 0 12px' }}>
                <h3 style={{ fontSize: 15 }}>Extra</h3>
                <span style={{ fontSize: 12.5, color: 'var(--text-3)' }}>Fuori dalla romana, si pagano per piatto</span>
              </div>
              <div className="card" style={{ overflow: 'hidden' }}>
                <OrderLines
                  label="Extra"
                  items={extras}
                  showRemove={!closed}
                  canRemove={removable}
                  busy={remove.isPending}
                  onRemove={(id) => remove.mutate(id)}
                />
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    padding: '12px 14px',
                    borderTop: '1.5px solid var(--border-strong)',
                    background: 'var(--surface-2)',
                    fontWeight: 700,
                  }}
                >
                  <span>Extra da pagare</span>
                  <span className="tnum">
                    <Money cents={parseMoney(orders.data.extras_remaining)} />
                    <span style={{ fontWeight: 500, color: 'var(--text-3)' }}>
                      {' '}di <Money cents={parseMoney(orders.data.extras_total)} />
                    </span>
                  </span>
                </div>
              </div>
            </>
          )}
        </div>

        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 12 }}>
            <h3 style={{ fontSize: 15 }}>Pagamenti</h3>
            {!closed && payments.data && parseMoney(payments.data.remaining) > 0 && (
              <button type="button" className="btn btn--ghost" onClick={() => setCashier(true)}>
                <Icon name="cash" size={16} /> Registra alla cassa
              </button>
            )}
          </div>
          {payments.data && !hasPayments && (
            <p className="card" style={{ padding: 22, textAlign: 'center', color: 'var(--text-3)', fontSize: 13.5 }}>
              Ancora nessun pagamento.
            </p>
          )}
          {hasPayments && (
            <ul aria-label="Pagamenti" style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }}>
              {payList.map((payment) => (
                <PaymentRow
                  key={payment.id}
                  payment={payment}
                  busy={confirm.isPending}
                  onConfirm={() => confirm.mutate(payment.id)}
                />
              ))}
            </ul>
          )}
        </div>
      </div>

      {cashier && payments.data && (
        <CashierDialog
          sessionId={sessionId}
          tableNumber={table.number}
          remainingCents={parseMoney(payments.data.remaining)}
          extrasRemainingCents={orders.data ? parseMoney(orders.data.extras_remaining) : 0}
          items={items}
          onClose={() => setCashier(false)}
        />
      )}
      {picking && <MenuPicker sessionId={sessionId} extra={hasPayments} onClose={() => setPicking(false)} />}
      {closing && (
        <CloseDialog
          sessionId={sessionId}
          tableNumber={table.number}
          remainingCents={payments.data ? parseMoney(payments.data.remaining) : null}
          onClose={() => setClosing(false)}
        />
      )}
    </div>
  )
}

type LinesProps = {
  label: string
  items: OrderItem[]
  showRemove: boolean
  canRemove: (item: OrderItem) => boolean
  busy: boolean
  onRemove: (itemId: number) => void
}

/** Voci della comanda o degli extra; per gli extra dice anche quante sono già pagate. */
function OrderLines({ label, items, showRemove, canRemove, busy, onRemove }: LinesProps) {
  return (
    <ul aria-label={label} style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {items.map((item, i) => (
        <li
          key={item.id}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 12,
            padding: '11px 14px',
            borderTop: i ? '1px solid var(--border)' : 'none',
          }}
        >
          <span className="tnum" style={{ fontWeight: 700, color: 'var(--accent)', minWidth: 26 }}>
            {item.quantity}×
          </span>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 14 }}>{item.name}</div>
            <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
              <Money cents={parseMoney(item.unit_price)} /> cad.
              {item.extra && item.paid_quantity > 0 && (
                <span className="tnum" style={{ color: 'var(--ok-deep)', fontWeight: 600 }}>
                  {' · '}pagati {item.paid_quantity} di {item.quantity}
                </span>
              )}
            </div>
          </div>
          <Money cents={parseMoney(item.line_total)} style={{ fontSize: 13.5, color: 'var(--text-2)' }} />
          {showRemove && (
            <button
              type="button"
              className="waiter__remove"
              aria-label={`Rimuovi ${item.name}`}
              disabled={!canRemove(item) || busy}
              onClick={() => onRemove(item.id)}
            >
              <Icon name="close" size={16} />
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}

type BillProps = {
  totalCents: number
  paidCents: number
  remainingCents: number
  payments: PaymentOut[]
}

/** Quanto del conto è coperto. Le cifre le calcola il server: qui si mostrano soltanto. */
function BillStrip({ totalCents, paidCents, remainingCents, payments }: BillProps) {
  const toConfirm = payments.filter((p) => p.status === 'CASH').length
  return (
    <div
      role="group"
      aria-label="Conto"
      style={{
        padding: '14px 22px',
        border: '1px solid var(--border)',
        borderRadius: 'var(--r-lg)',
        marginBottom: 14,
        display: 'grid',
        gap: 10,
      }}
    >
      <Progress value={paidRatio(paidCents, totalCents)} label="Conto pagato" />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 22px', fontSize: 13, color: 'var(--text-2)' }}>
        <div>
          <span style={{ color: 'var(--text-3)' }}>Totale </span>
          <Money cents={totalCents} style={{ fontWeight: 700 }} />
        </div>
        <div>
          <span style={{ color: 'var(--text-3)' }}>Pagato </span>
          <Money cents={paidCents} style={{ fontWeight: 700 }} />
        </div>
        <div>
          <span style={{ color: 'var(--text-3)' }}>Residuo </span>
          <Money cents={remainingCents} style={{ fontWeight: 700 }} />
        </div>
        {toConfirm > 0 && (
          <span className="chip chip--warn" style={{ padding: '2px 9px' }}>
            {toConfirm} {toConfirm === 1 ? 'contante' : 'contanti'} da confermare
          </span>
        )}
      </div>
    </div>
  )
}

function PaymentRow({
  payment,
  busy,
  onConfirm,
}: {
  payment: PaymentOut
  busy: boolean
  onConfirm: () => void
}) {
  const online = payment.method === 'ONLINE'
  return (
    <li className="card pop" style={{ padding: '12px 14px' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <Initial name={payment.customer_nickname} size={36} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 13.5, fontWeight: 600, overflowWrap: 'anywhere' }}>{payment.customer_nickname}</div>
          <div style={{ fontSize: 11.5, color: 'var(--text-3)', display: 'flex', alignItems: 'center', gap: 5 }}>
            <Icon name={online ? 'card' : 'cash'} size={12} />
            {online ? 'Online' : 'Alla cassa'} · {paymentModeLabel(payment.mode)}
            {payment.people > 1 && ` · ${payment.people} persone`}
          </div>
          {payment.recorded_by_username && (
            <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
              Registrato da {payment.recorded_by_username}
            </div>
          )}
        </div>
        <Money cents={parseMoney(payment.amount)} style={{ fontWeight: 700, fontSize: 14 }} />
        {payment.status === 'COMPLETED' && (
          <span className="chip chip--ok" style={{ fontSize: 11 }}>
            <Icon name="check" size={12} /> Incassato
          </span>
        )}
        {payment.status === 'PENDING' && (
          <span className="chip chip--warn" style={{ fontSize: 11 }}>
            <Icon name="clock" size={12} /> In attesa
          </span>
        )}
        {payment.status === 'CASH' && (
          <button
            type="button"
            className="btn btn--ok"
            style={{ padding: '8px 13px', fontSize: 13 }}
            aria-label={`Conferma contanti di ${payment.customer_nickname}`}
            disabled={busy}
            onClick={onConfirm}
          >
            Conferma
          </button>
        )}
      </div>
      {payment.items.length > 0 && (
        <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border)', color: 'var(--text-2)' }}>
          <PaidItems
            items={payment.items}
            payment={payment}
            label={`Piatti del pagamento di ${payment.customer_nickname}`}
          />
        </div>
      )}
    </li>
  )
}
