import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api, type Room } from '../api/client'
import { NO_ROOM_LABEL, existingRoom, roomIdOf, tableCount, type RoomGroup, type RoomKey } from '../staff/rooms'
import { messageOf } from './messageOf'
import { ErrorNote } from './parts'
import { RoomSelect } from './RoomSelect'

/** Scelta di uno o più tavoli da mettere in un'altra sala: caselle per sala e barra in basso. */
export function MoveTables({
  groups,
  rooms,
  refresh,
  onCancel,
  onMoved,
}: {
  groups: RoomGroup[]
  rooms: Room[]
  refresh: () => Promise<unknown>
  onCancel: () => void
  onMoved: (message: string) => void
}) {
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set())
  const [chosen, setChosen] = useState<RoomKey | null>(null)
  const target = existingRoom(chosen, rooms)
  const intro = useRef<HTMLParagraphElement>(null)
  // Il pulsante che ha aperto la scelta non c'è più: il fuoco riparte da qui.
  useEffect(() => intro.current?.focus(), [])
  const move = useMutation({
    mutationFn: (key: RoomKey) => api.staff.tables.move([...selected], roomIdOf(key)),
    onSuccess: async (_, key) => {
      await refresh()
      const name = key === 'none' ? NO_ROOM_LABEL : rooms.find((r) => r.id === key)?.name
      const n = selected.size
      onMoved(`${n === 1 ? '1 tavolo spostato' : `${n} tavoli spostati`} in «${name ?? ''}»`)
    },
    // La sala può essere stata eliminata da un altro: si rilegge l'elenco.
    onError: refresh,
  })

  const change = (ids: number[], on: boolean) => {
    move.reset()
    setSelected((current) => {
      const next = new Set(current)
      for (const id of ids) if (on) next.add(id); else next.delete(id)
      return next
    })
  }

  return (
    <>
      <p ref={intro} tabIndex={-1} style={{ color: 'var(--text-2)', marginBottom: 20, outline: 'none' }}>
        Scegli i tavoli e poi la sala. Numeri, QR e conti aperti non cambiano.
      </p>
      {groups
        .filter((group) => group.tables.length > 0)
        .map((group) => {
          const ids = group.tables.map((t) => t.id)
          const all = ids.every((id) => selected.has(id))
          return (
            <section key={group.key} aria-label={group.name ?? 'Tavoli'} className="room-section">
              <div className="room-section__head">
                <h3>{group.name}</h3>
                <button
                  type="button"
                  className="btn btn--ghost"
                  style={{ fontSize: 13, padding: '8px 14px' }}
                  aria-label={`${all ? 'Deseleziona' : 'Seleziona'} tutti: ${group.name}`}
                  onClick={() => change(ids, !all)}
                >
                  {all ? 'Deseleziona tutti' : 'Seleziona tutti'}
                </button>
              </div>
              <ul className="pick-grid">
                {group.tables.map((table) => (
                  <li key={table.id}>
                    <label className="pick">
                      <input
                        type="checkbox"
                        checked={selected.has(table.id)}
                        onChange={(e) => change([table.id], e.target.checked)}
                      />
                      <span className="tnum">Tavolo {table.number}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </section>
          )
        })}

      <div className="move-bar card">
        {move.isError && <ErrorNote>{messageOf(move.error)}</ErrorNote>}
        <div className="move-bar__row">
          <span role="status" className="tnum" style={{ fontWeight: 600 }}>
            {selected.size === 0 ? 'Nessun tavolo scelto' : `${tableCount(selected.size)} ${selected.size === 1 ? 'scelto' : 'scelti'}`}
          </span>
          <RoomSelect
            className="field move-bar__target"
            aria-label="Sposta in"
            placeholder="Sposta in…"
            rooms={rooms}
            value={target}
            onChange={(key) => {
              move.reset()
              setChosen(key)
            }}
          />
          <button type="button" className="btn btn--ghost" onClick={onCancel}>
            Annulla
          </button>
          <button
            type="button"
            className="btn"
            disabled={selected.size === 0 || target === null || move.isPending}
            onClick={() => target !== null && move.mutate(target)}
          >
            Sposta
          </button>
        </div>
      </div>
    </>
  )
}
