import { describe, expect, it } from 'vitest'
import type { StaffTable } from '../api/client'
import { groupByRoom } from './rooms'

const inside = { id: 5, name: 'Interno', position: 1 }
const terrace = { id: 9, name: 'Terrazza', position: 0 }
const table = (number: number, room: StaffTable['room'] = null): StaffTable => ({
  id: number * 10,
  number,
  room,
  open_session_id: null,
})
const shape = (groups: ReturnType<typeof groupByRoom>) =>
  groups.map((g) => [g.name, g.tables.map((t) => t.number)])

describe('groupByRoom', () => {
  it('segue l’ordine delle sale e mette «Senza sala» in fondo', () => {
    const tables = [table(1, inside), table(2), table(3, terrace), table(4, inside)]
    expect(shape(groupByRoom(tables))).toEqual([
      ['Terrazza', [3]],
      ['Interno', [1, 4]],
      ['Senza sala', [2]],
    ])
  })

  it('«Senza sala» non c’è se è vuoto; le sale vuote solo se passate', () => {
    expect(shape(groupByRoom([table(1, inside)]))).toEqual([['Interno', [1]]])
    expect(shape(groupByRoom([table(1, inside)], [terrace, inside]))).toEqual([
      ['Terrazza', []],
      ['Interno', [1]],
    ])
  })

  it('senza sale dà un solo gruppo senza titolo, com’era prima', () => {
    expect(shape(groupByRoom([table(1), table(2)]))).toEqual([[null, [1, 2]]])
    expect(groupByRoom([])).toEqual([])
  })
})
