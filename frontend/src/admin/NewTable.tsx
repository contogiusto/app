import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError, api, type Room } from '../api/client'
import { NO_ROOM_LABEL, tableCount } from '../staff/rooms'
import { Modal } from './Modal'
import { ErrorNote } from './parts'
import { MAX_TABLES_AT_ONCE, parseTableNumber } from './tableNumbers'

const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova'

/** Un tavolo, oppure un intervallo di numeri (tutti o nessuno: lo decide il server). */
export function NewTable({
  rooms,
  initialRoom,
  onClose,
  onCreated,
}: {
  rooms: Room[]
  initialRoom: number | null
  onClose: () => void
  onCreated: (count: number) => void
}) {
  const [text, setText] = useState('')
  const [lastText, setLastText] = useState('')
  const [many, setMany] = useState(false)
  const [room, setRoom] = useState(initialRoom === null ? '' : String(initialRoom))
  const [error, setError] = useState<string | null>(null)
  const create = useMutation({
    mutationFn: async ({ first, last }: { first: number; last: number | null }) => {
      const roomId = room === '' ? null : Number(room)
      if (last === null) await api.staff.tables.create(first, roomId)
      else await api.staff.tables.createMany(first, last, roomId)
      return last === null ? 1 : last - first + 1
    },
    onSuccess: onCreated,
  })

  const edited = () => {
    setError(null)
    create.reset()
  }

  const first = parseTableNumber(text)
  const last = parseTableNumber(lastText)
  const count = many && first !== null && last !== null && last >= first ? last - first + 1 : null

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (first === null || (many && last === null)) {
      setError(
        many
          ? 'I numeri dei tavoli devono essere interi da 1 a 9999'
          : 'Il numero del tavolo deve essere un intero da 1 a 9999',
      )
    } else if (many && count === null) {
      setError('Il primo numero non può essere più grande dell’ultimo')
    } else if (count !== null && count > MAX_TABLES_AT_ONCE) {
      setError(`Puoi creare al massimo ${MAX_TABLES_AT_ONCE} tavoli per volta`)
    } else {
      setError(null)
      create.mutate({ first, last: many ? last : null })
    }
  }

  return (
    <Modal title={many ? 'Nuovi tavoli' : 'Nuovo tavolo'} onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <div style={{ display: 'flex', gap: 12 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <label className="field-label" htmlFor="table-number">
              {many ? 'Dal numero' : 'Numero del tavolo'}
            </label>
            <input
              id="table-number"
              className="field tnum"
              inputMode="numeric"
              value={text}
              aria-invalid={error !== null}
              onChange={(e) => {
                setText(e.target.value)
                edited()
              }}
              placeholder={many ? 'Es. 101' : 'Es. 12'}
            />
          </div>
          {many && (
            <div style={{ flex: 1, minWidth: 0 }}>
              <label className="field-label" htmlFor="table-last">
                Al numero
              </label>
              <input
                id="table-last"
                className="field tnum"
                inputMode="numeric"
                value={lastText}
                aria-invalid={error !== null}
                onChange={(e) => {
                  setLastText(e.target.value)
                  edited()
                }}
                placeholder="Es. 120"
              />
            </div>
          )}
        </div>
        <label className="check-row">
          <input
            type="checkbox"
            checked={many}
            onChange={(e) => {
              setMany(e.target.checked)
              edited()
            }}
          />
          Crea più tavoli insieme
        </label>
        {rooms.length > 0 && (
          <div style={{ marginTop: 8 }}>
            <label className="field-label" htmlFor="table-room">
              Sala
            </label>
            <select
              id="table-room"
              className="field"
              value={room}
              onChange={(e) => {
                setRoom(e.target.value)
                edited()
              }}
            >
              <option value="">{NO_ROOM_LABEL}</option>
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </div>
        )}
        <div style={{ marginTop: 14 }}>
          {error ? <ErrorNote>{error}</ErrorNote> : create.isError && <ErrorNote>{messageOf(create.error)}</ErrorNote>}
        </div>
        <div style={{ display: 'flex', gap: 10, marginTop: 26, justifyContent: 'flex-end' }}>
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Annulla
          </button>
          <button
            type="submit"
            className="btn"
            disabled={text.trim() === '' || (many && lastText.trim() === '') || create.isPending}
          >
            {many ? (count === null ? 'Crea tavoli' : `Crea ${tableCount(count)}`) : 'Crea tavolo'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
