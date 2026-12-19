import { describe, expect, it } from 'vitest'
import type { MenuCategoryOut, MenuItemOut } from '../api/client'
import { categoryOptions, dishCount, menuSections } from './menuSections'

const cat = (id: number, name: string): MenuCategoryOut => ({
  id,
  name,
  position: id,
  item_count: 0,
})
const dish = (id: number, category: string): MenuItemOut => ({
  id,
  name: `Piatto ${id}`,
  category,
  price: '1.00',
  available: true,
})

describe('menuSections', () => {
  it('segue l’ordine delle categorie, tiene quelle vuote e mette in fondo le sconosciute', () => {
    const sections = menuSections(
      [cat(1, 'Primi'), cat(2, 'Dolci'), cat(3, 'Bevande')],
      [dish(1, 'Bevande'), dish(2, 'Vecchia'), dish(3, 'primi')],
    )
    expect(sections.map((s) => [s.category, s.categoryId, s.items.map((i) => i.id)])).toEqual([
      ['Primi', 1, [3]],
      ['Dolci', 2, []],
      ['Bevande', 3, [1]],
      ['Vecchia', null, [2]],
    ])
  })
})

describe('categoryOptions', () => {
  it('aggiunge la categoria attuale del piatto se non è nell’elenco', () => {
    expect(categoryOptions([cat(1, 'Primi')], 'Vecchia')).toEqual(['Primi', 'Vecchia'])
    expect(categoryOptions([cat(1, 'Primi')], 'primi')).toEqual(['Primi'])
  })
})

it('dishCount', () => {
  expect([0, 1, 4].map(dishCount)).toEqual(['nessun piatto', '1 piatto', '4 piatti'])
})
