/** Stesso limite del server (`MAX_TAVOLI_PER_VOLTA` in app/rooms.py). */
export const MAX_TABLES_AT_ONCE = 100

/** Numero di tavolo digitato: intero da 1 a 9999, altrimenti null. */
export function parseTableNumber(text: string): number | null {
  const clean = text.trim()
  const number = Number(clean)
  return /^\d+$/.test(clean) && number >= 1 && number <= 9999 ? number : null
}
