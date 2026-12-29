import type { PaidItem, PaymentMode } from '../api/client'
import { paidItemsCents, parseMoney } from '../lib/money'
import { Money } from './primitives'

/**
 * Cosa copre un pagamento: i piatti e, se chi paga ha aggiunto degli extra a una quota, anche la
 * quota (la parte già pagata che non è andata ai piatti). Senza piatti non si mostra nulla.
 */
export function PaidItems({
  items,
  payment,
  label = 'Piatti pagati',
  tagExtras = true,
}: {
  items: PaidItem[]
  /** Il pagamento dei piatti, per la riga della quota; assente in un elenco di soli extra. */
  payment?: { amount: string; mode?: PaymentMode }
  label?: string
  /** Falso dove il titolo dice già che sono extra. */
  tagExtras?: boolean
}) {
  if (items.length === 0) return null
  const withShare = payment?.mode === 'ROMANA' || payment?.mode === 'SPLIT'
  return (
    <ul aria-label={label} style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 13.5, textAlign: 'left' }}>
      {payment && withShare && <Row name="Quota" cents={parseMoney(payment.amount) - paidItemsCents(items)} />}
      {items.map((item, index) => (
        <Row
          key={index}
          quantity={item.quantity}
          name={item.name}
          extra={tagExtras && item.extra}
          cents={parseMoney(item.unit_price) * item.quantity}
        />
      ))}
    </ul>
  )
}

function Row({ quantity, name, extra, cents }: { quantity?: number; name: string; extra?: boolean; cents: number }) {
  return (
    <li style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '4px 0' }}>
      <span style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
        {quantity !== undefined && <span className="tnum" style={{ fontWeight: 700 }}>{quantity}× </span>}
        {name}
        {extra && ' (extra)'}
      </span>
      <Money cents={cents} />
    </li>
  )
}
