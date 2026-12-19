import type { PaymentMode } from '../api/client'

/** Come ha pagato una persona (elenco dei pagamenti del cameriere, statistiche del ristoratore). */
export function paymentModeLabel(mode: PaymentMode): string {
  if (mode === 'ROMANA') return 'Alla romana'
  if (mode === 'SPLIT') return 'Diviso per parti'
  if (mode === 'OWN') return 'Propri piatti'
  return 'Importo'
}
