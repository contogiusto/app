/** Sala scelta dal cameriere, ricordata su questo dispositivo (gli id sono unici tra i ristoranti). */

import type { RoomGroup, RoomKey } from '../staff/rooms'

export type RoomChoice = 'all' | RoomKey

const KEY = 'cg:waiter-room'

export function loadRoomChoice(): RoomChoice {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw === 'none') return 'none'
    return raw !== null && /^\d+$/.test(raw) ? Number(raw) : 'all'
  } catch {
    return 'all'
  }
}

export function saveRoomChoice(choice: RoomChoice) {
  try {
    localStorage.setItem(KEY, String(choice))
  } catch {
    // storage pieno o bloccato: la scelta vale per la pagina aperta
  }
}

/** Se la sala scelta non c'è più (eliminata, o rimasta senza tavoli) si vedono tutti i tavoli. */
export const validChoice = (choice: RoomChoice, groups: RoomGroup[]): RoomChoice =>
  groups.some((g) => g.key === choice) ? choice : 'all'
