import type { MenuItemOut, PaymentMode } from '../api/client'

export type MenuGroup = { category: string; items: MenuItemOut[] }

/** Piatti disponibili raggruppati per categoria, nell'ordine in cui il menu le presenta. */
export function groupByCategory(menu: MenuItemOut[]): MenuGroup[] {
  const groups = new Map<string, MenuItemOut[]>()
  for (const item of menu) {
    if (!item.available) continue
    groups.set(item.category, [...(groups.get(item.category) ?? []), item])
  }
  return [...groups].map(([category, items]) => ({ category, items }))
}

/** Quanto del conto è già coperto, da 0 a 1 (solo per le barre: la chiusura la decide il server). */
export function paidRatio(paidCents: number, totalCents: number): number {
  return totalCents > 0 ? Math.min(1, paidCents / totalCents) : 0
}

/** Come ha pagato una persona, per l'elenco dei pagamenti del tavolo. */
export function paymentModeLabel(mode: PaymentMode): string {
  if (mode === 'ROMANA') return 'Alla romana'
  if (mode === 'SPLIT') return 'Diviso per parti'
  if (mode === 'OWN') return 'Propri piatti'
  return 'Importo'
}
