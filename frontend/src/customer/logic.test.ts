import { describe, expect, it } from 'vitest'
import type { PublicSession } from '../api/client'
import {
  fullName,
  ownTotalCents,
  remainingCents,
  extraItems,
  initialItems,
  myExtrasCents,
  remaining,
  splitRange,
  tableProgress,
  toDecimal,
  toPaymentItems,
} from './logic'

type Item = PublicSession['items'][number]

const item = (over: Partial<Item> = {}): Item => ({
  id: 1,
  name: 'Pizza',
  category: 'Pizze',
  quantity: 2,
  unit_price: '8.50',
  line_total: '17.00',
  paid_quantity: 0,
  extra: false,
  ...over,
})

const session = (over: Partial<PublicSession> = {}): PublicSession => ({
  id: 1,
  status: 'OPEN',
  coperti: 4,
  payment_mode: 'ROMANA',
  total: '40.00',
  paid_total: '0.00',
  remaining: '40.00',
  next_share: '10.00',
  items: [],
  payments: [],
  parts: 4,
  people_paid: 0,
  people_left: 4,
  romana_locked: false,
  initial_total: '17.00',
  extras_total: '0.00',
  extras_remaining: '0.00',
  ...over,
})

describe('remaining', () => {
  it('è la quantità non ancora coperta da altri', () => {
    expect(remaining(item({ quantity: 3, paid_quantity: 1 }))).toBe(2)
    expect(remaining(item({ quantity: 1, paid_quantity: 1 }))).toBe(0)
  })
})

describe('ownTotalCents', () => {
  it('somma quantità × prezzo delle voci scelte', () => {
    const items = [item({ id: 1, unit_price: '8.50' }), item({ id: 2, unit_price: '3.00' })]
    expect(ownTotalCents(items, { 1: 1, 2: 2 })).toBe(850 + 600)
  })

  it('ignora quantità zero, voci sconosciute e non supera il residuo', () => {
    const items = [item({ id: 1, quantity: 2, paid_quantity: 1, unit_price: '10.00' })]
    expect(ownTotalCents(items, { 1: 0 })).toBe(0)
    expect(ownTotalCents(items, { 99: 3 })).toBe(0)
    expect(ownTotalCents(items, { 1: 5 })).toBe(1000)
  })
})

describe('toPaymentItems', () => {
  it('invia solo le voci con quantità positiva', () => {
    expect(toPaymentItems({ 1: 2, 2: 0, 3: 1 })).toEqual([
      { order_item_id: 1, quantity: 2 },
      { order_item_id: 3, quantity: 1 },
    ])
  })
})

describe('tableProgress', () => {
  it('conta gli euro pagati sul totale, qualunque sia il modo di pagare', () => {
    expect(tableProgress(session({ total: '40.00', paid_total: '10.00' }))).toBe(0.25)
  })

  it('è zero senza ordini', () => {
    expect(tableProgress(session({ total: '0.00', paid_total: '0.00' }))).toBe(0)
  })

  it('non supera mai 1', () => {
    expect(tableProgress(session({ total: '10.00', paid_total: '12.00' }))).toBe(1)
  })
})

describe('toDecimal e remainingCents', () => {
  it('converte i centesimi nella stringa dell\'API', () => {
    expect(toDecimal(850)).toBe('8.50')
    expect(toDecimal(5)).toBe('0.05')
  })

  it('legge il residuo in centesimi', () => {
    expect(remainingCents(session({ remaining: '12.34' }))).toBe(1234)
    expect(remainingCents(session({ remaining: '0.00' }))).toBe(0)
  })
})

describe('fullName', () => {
  it('unisce nome e cognome senza spazi in eccesso', () => {
    expect(fullName('  Anna ', ' Russo  ')).toBe('Anna Russo')
    expect(fullName('Anna', '')).toBe('Anna')
  })
})

describe('splitRange', () => {
  it('va da chi ha già pagato + 1 ai coperti, partendo dalle parti attuali', () => {
    expect(splitRange(session({ coperti: 6, parts: 6 }))).toEqual({ min: 1, max: 6, initial: 6 })
    expect(splitRange(session({ coperti: 6, parts: 2, people_paid: 3 }))).toEqual({ min: 4, max: 6, initial: 4 })
  })

  it('non parte mai oltre i coperti', () => {
    expect(splitRange(session({ coperti: 4, parts: 10 }))).toEqual({ min: 1, max: 4, initial: 4 })
  })

  it('nessun numero valido se hanno già pagato tutti i coperti', () => {
    expect(splitRange(session({ coperti: 4, people_paid: 4 }))).toBeNull()
    expect(splitRange(session({ coperti: 4, people_paid: 3 }))).toEqual({ min: 4, max: 4, initial: 4 })
  })
})

describe('conto iniziale ed extra (0009)', () => {
  const items = [
    item({ id: 1, extra: false }),
    item({ id: 2, extra: true, quantity: 2, paid_quantity: 2 }),
    item({ id: 3, extra: true, quantity: 1, paid_quantity: 0 }),
  ]

  it('separa le voci; tra gli extra da pagare solo quelli con qualcosa di libero', () => {
    expect(initialItems(items).map((i) => i.id)).toEqual([1])
    expect(extraItems(items).map((i) => i.id)).toEqual([2, 3])
    expect(extraItems(items, true).map((i) => i.id)).toEqual([3])
  })

  it('somma gli extra pagati da questa persona (pagamenti a 0 persone col suo nome)', () => {
    const pay = (customer_nickname: string, amount: string, people: number) => ({
      customer_nickname,
      amount,
      people,
      method: 'ONLINE' as const,
      status: 'COMPLETED' as const,
    })
    const payments = [pay('Anna', '10.00', 1), pay('Anna', '1.50', 0), pay('Luca', '3.00', 0), pay('Anna', '2.00', 0)]
    expect(myExtrasCents(session({ payments }), 'Anna')).toBe(350)
    expect(myExtrasCents(session({ payments }), null)).toBe(0)
  })
})
