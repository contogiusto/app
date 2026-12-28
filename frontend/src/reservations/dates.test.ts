import { describe, expect, it } from 'vitest'
import { byDay, dayLabel, relativeDayLabel } from './dates'

describe('date delle prenotazioni', () => {
  it('scrive il giorno per esteso, con l’anno solo se è un altro', () => {
    expect(dayLabel('2027-01-05', '2027-01-04')).toBe('martedì 5 gennaio')
    expect(dayLabel('2027-01-05', '2026-12-28')).toBe('martedì 5 gennaio 2027')
  })

  it('dice oggi e domani, anche a cavallo del cambio d’ora', () => {
    expect(relativeDayLabel('2027-03-27', '2027-03-27')).toBe('Oggi, sabato 27 marzo')
    expect(relativeDayLabel('2027-03-28', '2027-03-27')).toBe('Domani, domenica 28 marzo')
    expect(relativeDayLabel('2027-03-29', '2027-03-27')).toBe('Lunedì 29 marzo')
  })

  it('raggruppa i giorni nell’ordine di arrivo', () => {
    const items = [{ date: 'a', n: 1 }, { date: 'a', n: 2 }, { date: 'b', n: 3 }]
    expect(byDay(items).map((g) => [g.date, g.items.length])).toEqual([['a', 2], ['b', 1]])
  })
})
