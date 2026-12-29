import type { Reservation } from '../api/client'

type Status = Reservation['status']

/** Gli stessi stati, detti a chi ha prenotato e a chi lavora nel locale. */
const LABELS: Record<Status, { customer: string; staff: string; tone: string }> = {
  PENDING: { customer: 'In attesa di conferma', staff: 'Da confermare', tone: ' chip--warn' },
  CONFIRMED: { customer: 'Confermata', staff: 'Confermata', tone: ' chip--ok' },
  REJECTED: { customer: 'Rifiutata dal ristorante', staff: 'Rifiutata', tone: ' res-chip--no' },
  REVOKED: { customer: 'Disdetta dal ristorante', staff: 'Disdetta da voi', tone: ' res-chip--no' },
  CANCELLED: { customer: 'Annullata da te', staff: 'Annullata dal cliente', tone: '' },
  EXPIRED: { customer: 'Scaduta senza risposta', staff: 'Scaduta', tone: '' },
}

export function StatusChip({ status, view }: { status: Status; view: 'customer' | 'staff' }) {
  const { tone, [view]: label } = LABELS[status]
  return <span className={`chip${tone}`}>{label}</span>
}
