/** Tavoli divisi per sala: la usano la gestione e il cameriere (intent 0013). */

import type { Room, StaffTable } from '../api/client'

export const NO_ROOM_LABEL = 'Senza sala'

/** Id della sala, o `none` per i tavoli senza sala. */
export type RoomKey = number | 'none'

export type RoomGroup = {
  key: RoomKey
  /** Nullo quando il locale non usa le sale: un solo gruppo, senza titolo. */
  name: string | null
  tables: StaffTable[]
}

type RoomRef = { id: number; name: string; position: number }

export const tableCount = (n: number) => `${n} ${n === 1 ? 'tavolo' : 'tavoli'}`

/**
 * Sale nell'ordine scelto dal ristoratore, tavoli nell'ordine di arrivo (per numero), «Senza sala»
 * in fondo e solo se serve. `rooms` aggiunge le sale vuote; senza, si vedono solo quelle con tavoli.
 */
export function groupByRoom(tables: StaffTable[], rooms: RoomRef[] = []): RoomGroup[] {
  const known = new Map<number, RoomRef>()
  for (const table of tables) if (table.room) known.set(table.room.id, table.room)
  for (const room of rooms) known.set(room.id, room)
  if (known.size === 0) return tables.length > 0 ? [{ key: 'none', name: null, tables }] : []

  const groups: RoomGroup[] = [...known.values()]
    .sort((a, b) => a.position - b.position || a.id - b.id)
    .map(({ id, name }) => ({ key: id, name, tables: tables.filter((t) => t.room?.id === id) }))
  const loose = tables.filter((t) => t.room === null)
  if (loose.length > 0) groups.push({ key: 'none', name: NO_ROOM_LABEL, tables: loose })
  return groups
}

/** La sala scelta, se esiste ancora (un altro admin può averla eliminata nel frattempo). */
export const existingRoom = (key: RoomKey | null, rooms: Room[]): RoomKey | null =>
  key === 'none' || rooms.some((r) => r.id === key) ? key : null

/** `null` nell'API vuol dire «Senza sala». */
export const roomIdOf = (key: RoomKey) => (key === 'none' ? null : key)
