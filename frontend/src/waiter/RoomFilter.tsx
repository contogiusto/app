import { useRef } from 'react'
import { tableCount, type RoomGroup } from '../staff/rooms'
import { Icon } from '../ui/Icon'
import type { RoomChoice } from './roomChoice'

type Option = { key: RoomGroup['key']; name: string; tables: number; cash: number }

const cashCount = (n: number) => `${n} ${n === 1 ? 'contante' : 'contanti'}`

/**
 * Tendina della sala da guardare (nativa: su telefono apre il selettore del sistema). Con una sala
 * scelta, i contanti da confermare nelle altre restano visibili in un avviso che riporta a tutte.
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
  const select = useRef<HTMLSelectElement>(null)
  const sum = (field: 'tables' | 'cash') => options.reduce((total, option) => total + option[field], 0)
  const all = { key: 'all' as const, name: 'Tutte le sale', tables: sum('tables'), cash: sum('cash') }
  const elsewhere =
    choice === 'all' ? 0 : all.cash - (options.find((option) => option.key === choice)?.cash ?? 0)

  return (
    <div className="room-filter">
      <div className="room-filter__box">
        <select
          ref={select}
          className="field room-filter__select"
          aria-label="Sala"
          value={choice}
          onChange={(e) => {
            const { value } = e.target
            onChoose(value === 'all' || value === 'none' ? value : Number(value))
          }}
        >
          {[all, ...options].map(({ key, name, tables, cash }) => (
            <option key={key} value={key}>
              {name} · {cash > 0 ? cashCount(cash) : tableCount(tables)}
            </option>
          ))}
        </select>
        <svg className="room-filter__arrow" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </div>
      {elsewhere > 0 && (
        <button
          type="button"
          className="room-filter__elsewhere"
          onClick={() => {
            onChoose('all')
            select.current?.focus() // questo pulsante sparisce
          }}
        >
          <Icon name="cash" size={14} /> {cashCount(elsewhere)} in altre sale
          <span className="room-filter__show">Mostra</span>
        </button>
      )}
    </div>
  )
}
