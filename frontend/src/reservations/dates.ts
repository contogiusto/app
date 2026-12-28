/** Date delle prenotazioni: AAAA-MM-GG in ora italiana, già pronte dal server (nessun fuso qui). */
import { todayInItaly } from '../admin/stats/period'

const long = new Intl.DateTimeFormat('it-IT', {
  timeZone: 'UTC',
  weekday: 'long',
  day: 'numeric',
  month: 'long',
})
const withYear = new Intl.DateTimeFormat('it-IT', {
  timeZone: 'UTC',
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
})

// Mezzogiorno UTC: il giorno non cambia qualunque sia il fuso del browser.
const toDate = (iso: string) => new Date(`${iso}T12:00:00Z`)

/** "martedì 5 gennaio" (con l'anno se non è quello in corso). */
export function dayLabel(iso: string, today: string = todayInItaly()): string {
  return (iso.slice(0, 4) === today.slice(0, 4) ? long : withYear).format(toDate(iso))
}

/** Come `dayLabel`, con "Oggi" e "Domani" davanti. */
export function relativeDayLabel(iso: string, today: string = todayInItaly()): string {
  const days = Math.round((toDate(iso).getTime() - toDate(today).getTime()) / 86_400_000)
  const label = dayLabel(iso, today)
  if (days === 0) return `Oggi, ${label}`
  if (days === 1) return `Domani, ${label}`
  return label[0].toUpperCase() + label.slice(1)
}

export const peopleLabel = (people: number) => (people === 1 ? '1 persona' : `${people} persone`)

/** Raggruppa mantenendo l'ordine di arrivo. */
export function byDay<T extends { date: string }>(items: T[]): { date: string; items: T[] }[] {
  const groups: { date: string; items: T[] }[] = []
  for (const item of items) {
    const last = groups.at(-1)
    if (last?.date === item.date) last.items.push(item)
    else groups.push({ date: item.date, items: [item] })
  }
  return groups
}
