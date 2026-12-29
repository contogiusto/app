import type { Room } from '../api/client'
import { NO_ROOM_LABEL, type RoomKey } from '../staff/rooms'

/** Tendina delle sale con «Senza sala». `placeholder` si vede finché non si è scelto. */
export function RoomSelect({
  rooms,
  value,
  onChange,
  placeholder,
  ...rest
}: {
  rooms: Room[]
  value: RoomKey | null
  onChange: (key: RoomKey) => void
  placeholder?: string
  id?: string
  className?: string
  'aria-label'?: string
}) {
  return (
    <select
      {...rest}
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value === 'none' ? 'none' : Number(e.target.value))}
    >
      {placeholder && (
        <option value="" disabled>
          {placeholder}
        </option>
      )}
      <option value="none">{NO_ROOM_LABEL}</option>
      {rooms.map((r) => (
        <option key={r.id} value={r.id}>
          {r.name}
        </option>
      ))}
    </select>
  )
}
