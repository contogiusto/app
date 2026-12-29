import { useEffect, useRef } from 'react'
import { Icon } from '../ui/Icon'
import { cashLabel } from './logic'
import type { RoomChoice } from './roomChoice'

type Option = { key: RoomChoice; name: string; cash: number }

/**
 * Scelta della sala da guardare. Ogni voce porta i contanti da confermare: con una sala scelta ci
 * si accorge comunque di quelli delle altre, perché «Tutte» (col totale) resta sempre visibile.
 */
export function RoomFilter({
  choice,
  options,
  shown,
  onChoose,
}: {
  choice: RoomChoice
  options: Option[]
  /** Falso quando su telefono si guarda un tavolo: l'elenco è nascosto e non si può misurare. */
  shown: boolean
  onChoose: (choice: RoomChoice) => void
}) {
  const total = options.reduce((sum, option) => sum + option.cash, 0)
  const ref = useRef<HTMLDivElement>(null)

  // Su telefono la riga scorre: la sala scelta (anche quella ricordata) deve vedersi.
  useEffect(() => {
    const row = ref.current
    const all = row?.firstElementChild as HTMLElement | null | undefined
    const item = row?.querySelector<HTMLElement>('input:checked')?.parentElement
    // «Tutte» resta ferma a sinistra e coprirebbe la voce scelta: la si mette subito dopo.
    if (row && all && item) row.scrollLeft = item === all ? 0 : item.offsetLeft - all.offsetWidth - 12
  }, [choice, shown])

  return (
    <div ref={ref} role="radiogroup" aria-label="Sala" className="room-filter">
      {[{ key: 'all' as const, name: 'Tutte', cash: total }, ...options].map(({ key, name, cash }) => (
        <label key={key} className={`room-filter__item ${key === 'all' ? 'room-filter__item--all' : ''}`}>
          <input
            type="radio"
            name="waiter-room"
            className="sr-only"
            checked={choice === key}
            onChange={() => onChoose(key)}
            aria-label={cash > 0 ? `${name}, ${cashLabel(cash)}` : name}
          />
          <span className="room-filter__name">{name}</span>
          {cash > 0 && (
            <span className="room-filter__cash tnum" aria-hidden="true">
              <Icon name="cash" size={13} /> {cash}
            </span>
          )}
        </label>
      ))}
    </div>
  )
}
