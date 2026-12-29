import type { PaidItem, PaymentIn, PublicSession } from '../api/client'
import { parseMoney } from '../lib/money'
import type { MyExtras, MyPayment } from './storage'

type OrderItem = PublicSession['items'][number]

/** Quantità scelte dal cliente nel "proprio conto": id della voce → quantità. */
export type Selection = Record<number, number>

/** Quante unità di una voce non sono ancora coperte da altri pagamenti. */
export function remaining(item: OrderItem): number {
  return item.quantity - item.paid_quantity
}

/** Totale in centesimi delle voci scelte, mai oltre ciò che è ancora libero. */
export function ownTotalCents(items: OrderItem[], selection: Selection): number {
  return items.reduce((sum, item) => {
    const wanted = Math.min(selection[item.id] ?? 0, remaining(item))
    return wanted > 0 ? sum + parseMoney(item.unit_price) * wanted : sum
  }, 0)
}

export function toPaymentItems(selection: Selection): NonNullable<PaymentIn['items']> {
  return Object.entries(selection)
    .filter(([, quantity]) => quantity > 0)
    .map(([id, quantity]) => ({ order_item_id: Number(id), quantity }))
}

/** Voci del conto iniziale (ordinate prima del primo pagamento): si dividono alla romana. */
export function initialItems(items: OrderItem[]): OrderItem[] {
  return items.filter((item) => !item.extra)
}

/** Voci extra (ADR 0005): si pagano per voce. Con `onlyOpen`, solo quelle con qualcosa da pagare. */
export function extraItems(items: OrderItem[], onlyOpen = false): OrderItem[] {
  return items.filter((item) => item.extra && (!onlyOpen || remaining(item) > 0))
}

/** Extra già pagati da questa persona: i suoi pagamenti che non coprono una quota (0 persone). */
export function myExtrasCents(session: PublicSession, me: string | null): number {
  if (!me) return 0
  return session.payments
    .filter((p) => p.customer_nickname === me && p.people === 0)
    .reduce((sum, p) => sum + parseMoney(p.amount), 0)
}

/**
 * A tavolo chiuso il server non dà più la sessione: il riepilogo viene dalla memoria del browser.
 * Vale l'ultima sessione in cui questa persona ha pagato, così due visite non si mescolano.
 */
export function lastVisit(
  payment: MyPayment | null,
  extras: MyExtras | null,
): { payment: MyPayment | null; extras: PaidItem[] } | null {
  if (!payment && !extras) return null
  const last = (payment?.paidAt ?? 0) >= (extras?.paidAt ?? 0) ? payment : extras
  return {
    payment: payment?.sessionId === last?.sessionId ? payment : null,
    extras: extras && extras.sessionId === last?.sessionId ? extras.items : [],
  }
}

/** Come paga questa persona: il modo è del singolo pagamento, non del tavolo. */
export type PayMode = 'ROMANA' | 'SPLIT' | 'OWN'

/** Importo in centesimi → stringa decimale per l'API ("8.50"). */
export function toDecimal(cents: number): string {
  return (cents / 100).toFixed(2)
}

/** Quanto resta da pagare, in centesimi. */
export function remainingCents(session: PublicSession): number {
  return Math.max(0, parseMoney(session.remaining))
}

/** Avanzamento del pagamento del tavolo, da 0 a 1 (solo per la barra: il server decide la chiusura). */
export function tableProgress(session: PublicSession): number {
  const total = parseMoney(session.total)
  return total > 0 ? Math.min(1, parseMoney(session.paid_total) / total) : 0
}

/**
 * Le parti ammesse per «dividi per»: più di chi ha già pagato e al massimo i coperti (la regola è
 * del server, qui serve solo a non chiedere valori impossibili). `null`: nessun numero valido.
 */
export function splitRange(session: PublicSession): { min: number; max: number; initial: number } | null {
  const min = session.people_paid + 1
  const max = session.coperti
  if (min > max) return null
  return { min, max, initial: Math.min(max, Math.max(session.parts, min)) }
}

export function fullName(first: string, last: string): string {
  return `${first.trim()} ${last.trim()}`.trim()
}
