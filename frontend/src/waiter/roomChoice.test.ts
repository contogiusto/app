import { afterEach, describe, expect, it, vi } from 'vitest'
import { loadRoomChoice, saveRoomChoice, validChoice } from './roomChoice'

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

describe('sala ricordata', () => {
  it.each(['all', 'none', 12] as const)('ricorda %s', (choice) => {
    saveRoomChoice(choice)
    expect(loadRoomChoice()).toBe(choice)
  })

  it('un valore illeggibile vale «Tutte»', () => {
    localStorage.setItem('cg:waiter-room', '{"x":1}')
    expect(loadRoomChoice()).toBe('all')
  })

  it('con lo storage bloccato funziona lo stesso', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('bloccato')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('bloccato')
    })
    expect(() => saveRoomChoice(3)).not.toThrow()
    expect(loadRoomChoice()).toBe('all')
  })

  it('una sala che non c’è più torna a «Tutte»', () => {
    const groups = [{ key: 3, name: 'Terrazza', tables: [] }]
    expect(validChoice(3, groups)).toBe(3)
    expect(validChoice(4, groups)).toBe('all')
    expect(validChoice('none', groups)).toBe('all')
  })
})
