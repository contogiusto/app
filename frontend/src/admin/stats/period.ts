/** Periodo delle statistiche: date ISO (AAAA-MM-GG) in ora italiana, come le conta il server. */

export type Period = { from: string; to: string }
export type Preset = 'today' | 'month' | 'last-month'

/** Lo stesso limite del server (`app/stats.py`). */
export const MAX_DAYS = 366

const ISO = /^\d{4}-\d{2}-\d{2}$/
const DAY_MS = 86_400_000

const italyDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Europe/Rome',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

export function todayInItaly(now: Date = new Date()): string {
  return italyDate.format(now)
}

/** Data ISO → istante a mezzogiorno UTC: i calcoli sui giorni non risentono dei cambi d'ora. */
function toUtc(iso: string): Date {
  return new Date(`${iso}T12:00:00Z`)
}

function toIso(date: Date): string {
  return date.toISOString().slice(0, 10)
}

function isValidIso(value: string | null): value is string {
  return value !== null && ISO.test(value) && toIso(toUtc(value)) === value
}

export function presetPeriod(preset: Preset, now: Date = new Date()): Period {
  const today = todayInItaly(now)
  const first = `${today.slice(0, 8)}01`
  if (preset === 'today') return { from: today, to: today }
  if (preset === 'month') return { from: first, to: today }
  const lastOfPrevious = new Date(toUtc(first).getTime() - DAY_MS)
  return { from: `${toIso(lastOfPrevious).slice(0, 8)}01`, to: toIso(lastOfPrevious) }
}

export function presetOf(period: Period, now: Date = new Date()): Preset | null {
  const presets: Preset[] = ['today', 'month', 'last-month']
  return (
    presets.find((p) => {
      const candidate = presetPeriod(p, now)
      return candidate.from === period.from && candidate.to === period.to
    }) ?? null
  )
}

export function daysIn(period: Period): number {
  return Math.round((toUtc(period.to).getTime() - toUtc(period.from).getTime()) / DAY_MS) + 1
}

export function validatePeriod(period: Period): string | null {
  if (!isValidIso(period.from) || !isValidIso(period.to)) return 'Scegli la data iniziale e quella finale'
  if (period.to < period.from) return 'La data finale viene prima di quella iniziale'
  if (daysIn(period) > MAX_DAYS) return `Il periodo può durare al massimo ${MAX_DAYS} giorni`
  return null
}

/** Periodo da `?dal=&al=`; se manca o non è valido, il mese in corso. */
export function readPeriod(params: URLSearchParams, now: Date = new Date()): Period {
  const period = { from: params.get('dal') ?? '', to: params.get('al') ?? '' }
  return validatePeriod(period) === null ? period : presetPeriod('month', now)
}

const MONTHS = [
  'gennaio',
  'febbraio',
  'marzo',
  'aprile',
  'maggio',
  'giugno',
  'luglio',
  'agosto',
  'settembre',
  'ottobre',
  'novembre',
  'dicembre',
]

function parts(iso: string) {
  const [year, month, day] = iso.split('-').map(Number)
  return { year, month: MONTHS[month - 1], day }
}

/** "5 mar": etichetta breve per l'asse dei giorni. */
export function dayLabel(iso: string): string {
  const { day, month } = parts(iso)
  return `${day} ${month.slice(0, 3)}`
}

/** "5 marzo 2026": data estesa. */
export function dateLabel(iso: string): string {
  const { day, month, year } = parts(iso)
  return `${day} ${month} ${year}`
}

export function periodLabel(period: Period): string {
  const a = parts(period.from)
  const b = parts(period.to)
  if (period.from === period.to) return dateLabel(period.from)
  if (a.year !== b.year) return `${dateLabel(period.from)} – ${dateLabel(period.to)}`
  if (a.month !== b.month) return `${a.day} ${a.month} – ${b.day} ${b.month} ${b.year}`
  return `${a.day} – ${b.day} ${b.month} ${b.year}`
}

/** Variazione percentuale arrotondata; null se il periodo di confronto non ha incassi. */
export function change(current: number, previous: number): number | null {
  if (previous === 0) return null
  return Math.round(((current - previous) / previous) * 100)
}
