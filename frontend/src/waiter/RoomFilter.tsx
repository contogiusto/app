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
  onChoose,
}: {
  choice: RoomChoice
  options: Option[]
  onChoose: (choice: RoomChoice) => void
}) {
  const total = options.reduce((sum, option) => sum + option.cash, 0)
  return (
    <div role="radiogroup" aria-label="Sala" className="room-filter">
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
