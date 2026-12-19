import type { MenuCategoryOut, MenuItemOut } from '../api/client'

export type MenuSection = {
  category: string
  categoryId: number | null
  items: MenuItemOut[]
}

const key = (name: string) => name.trim().toLowerCase()

/**
 * Sezioni della schermata Menù: le categorie del ristorante nel loro ordine (anche quelle vuote),
 * poi le categorie dei piatti che non sono nell'elenco (dati vecchi), nell'ordine di arrivo.
 */
export function menuSections(categories: MenuCategoryOut[], items: MenuItemOut[]): MenuSection[] {
  const sections: MenuSection[] = categories.map((c) => ({
    category: c.name,
    categoryId: c.id,
    items: [],
  }))
  const byKey = new Map(sections.map((s) => [key(s.category), s]))
  for (const item of items) {
    let section = byKey.get(key(item.category))
    if (!section) {
      section = { category: item.category, categoryId: null, items: [] }
      byKey.set(key(item.category), section)
      sections.push(section)
    }
    section.items.push(item)
  }
  return sections
}

/** Nomi da offrire nella tendina del piatto: le categorie e, se manca, quella attuale del piatto. */
export function categoryOptions(categories: MenuCategoryOut[], current?: string): string[] {
  const names = categories.map((c) => c.name)
  if (current && !names.some((n) => key(n) === key(current))) names.push(current)
  return names
}

export function dishCount(n: number): string {
  if (n === 0) return 'nessun piatto'
  return n === 1 ? '1 piatto' : `${n} piatti`
}
