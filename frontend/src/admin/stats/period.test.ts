import { describe, expect, it } from 'vitest'
import { showLabel } from './axis'
import {
  MAX_DAYS,
  change,
  dayLabel,
  periodLabel,
  presetOf,
  presetPeriod,
  readPeriod,
  todayInItaly,
  validatePeriod,
} from './period'

// 15 marzo 2026, 23:30 in Italia (22:30 UTC)
const NOW = new Date('2026-03-15T22:30:00Z')

describe('oggi in Italia', () => {
  it('usa il fuso italiano, non quello del browser', () => {
    expect(todayInItaly(NOW)).toBe('2026-03-15')
    // 00:30 del 16 in Italia, ancora il 15 in UTC
    expect(todayInItaly(new Date('2026-03-15T23:30:00Z'))).toBe('2026-03-16')
  })
})

describe('scorciatoie', () => {
  it('oggi, questo mese, mese scorso', () => {
    expect(presetPeriod('today', NOW)).toEqual({ from: '2026-03-15', to: '2026-03-15' })
    expect(presetPeriod('month', NOW)).toEqual({ from: '2026-03-01', to: '2026-03-15' })
    expect(presetPeriod('last-month', NOW)).toEqual({ from: '2026-02-01', to: '2026-02-28' })
  })

  it('il mese scorso di gennaio è dicembre dell’anno prima', () => {
    const gennaio = new Date('2026-01-10T10:00:00Z')
    expect(presetPeriod('last-month', gennaio)).toEqual({ from: '2025-12-01', to: '2025-12-31' })
  })

  it('riconosce la scorciatoia di un periodo', () => {
    expect(presetOf({ from: '2026-03-01', to: '2026-03-15' }, NOW)).toBe('month')
    expect(presetOf({ from: '2026-03-02', to: '2026-03-15' }, NOW)).toBeNull()
  })
})

describe('periodo dalla query string', () => {
  it('usa dal/al validi, altrimenti il mese in corso', () => {
    expect(readPeriod(new URLSearchParams('dal=2026-02-01&al=2026-02-10'), NOW)).toEqual({
      from: '2026-02-01',
      to: '2026-02-10',
    })
    expect(readPeriod(new URLSearchParams('dal=ieri&al=2026-02-10'), NOW)).toEqual({
      from: '2026-03-01',
      to: '2026-03-15',
    })
    expect(readPeriod(new URLSearchParams('dal=2026-02-10&al=2026-02-01'), NOW)).toEqual({
      from: '2026-03-01',
      to: '2026-03-15',
    })
  })
})

describe('validazione', () => {
  it('controlla date mancanti, ordine e durata', () => {
    expect(validatePeriod({ from: '', to: '2026-03-01' })).toBe('Scegli la data iniziale e quella finale')
    expect(validatePeriod({ from: '2026-03-02', to: '2026-03-01' })).toBe(
      'La data finale viene prima di quella iniziale',
    )
    expect(validatePeriod({ from: '2025-01-01', to: '2026-01-02' })).toBe(
      `Il periodo può durare al massimo ${MAX_DAYS} giorni`,
    )
    expect(validatePeriod({ from: '2025-01-02', to: '2026-01-02' })).toBeNull()
  })
})

describe('etichette', () => {
  it('giorni e periodi in italiano', () => {
    expect(dayLabel('2026-03-05')).toBe('5 mar')
    expect(periodLabel({ from: '2026-03-15', to: '2026-03-15' })).toBe('15 marzo 2026')
    expect(periodLabel({ from: '2026-03-01', to: '2026-03-15' })).toBe('1 – 15 marzo 2026')
    expect(periodLabel({ from: '2026-02-20', to: '2026-03-05' })).toBe('20 febbraio – 5 marzo 2026')
    expect(periodLabel({ from: '2025-12-20', to: '2026-01-05' })).toBe('20 dicembre 2025 – 5 gennaio 2026')
  })
})

describe('variazione', () => {
  it('percentuale arrotondata, assente senza base', () => {
    expect(change(15000, 10000)).toBe(50)
    expect(change(5000, 15000)).toBe(-67)
    expect(change(5000, 0)).toBeNull()
  })
})

describe('etichette dell’asse', () => {
  it('ogni N colonne e l’ultima solo se lontana dalla precedente', () => {
    const shown = (total: number, every: number) =>
      Array.from({ length: total }, (_, i) => i).filter((i) => showLabel(i, total, every))
    expect(shown(30, 5)).toEqual([0, 5, 10, 15, 20, 25, 29])
    expect(shown(27, 5)).toEqual([0, 5, 10, 15, 20, 25])
    expect(shown(31, 5)).toEqual([0, 5, 10, 15, 20, 25, 30])
    expect(shown(29, 5)).toEqual([0, 5, 10, 15, 20, 25, 28])
  })
})
