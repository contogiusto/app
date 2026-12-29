import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api, type StaffTable } from '../api/client'
import { groupByRoom, tableCount } from '../staff/rooms'
import { Icon } from '../ui/Icon'
import { AdminIcon } from './icons'
import { ROOMS_KEY, TABLES_KEY } from './keys'
import { MoveTables } from './MoveTables'
import { NewTable } from './NewTable'
import { messageOf } from './messageOf'
import { ErrorNote, SectionHeader } from './parts'
import { RoomsDialog } from './RoomsDialog'
import { TableCard } from './TableCard'

const summary = (tables: StaffTable[]) =>
  `${tableCount(tables.length)} · ${tables.filter((t) => t.open_session_id !== null).length} occupati`

type Mode = { kind: 'new'; room: number | null } | { kind: 'rooms' } | { kind: 'move' }

/** Tavoli e QR, divisi per sala se il ristoratore ne ha create (altrimenti un elenco unico). */
export function TablesScreen() {
  const queryClient = useQueryClient()
  const tables = useQuery({ queryKey: TABLES_KEY, queryFn: () => api.staff.tables.list() })
  const rooms = useQuery({ queryKey: ROOMS_KEY, queryFn: () => api.staff.rooms.list() })
  const [mode, setMode] = useState<Mode | null>(null)
  // L'ingresso a cascata vale solo la prima volta, non tornando dallo spostamento.
  const [animated, setAnimated] = useState(true)
  const [done, setDone] = useState<string | null>(null)

  // Finito lo spostamento si torna al pulsante da cui si era partiti.
  const moveButton = useRef<HTMLButtonElement>(null)
  const moving = mode?.kind === 'move'
  const wasMoving = useRef(false)
  useEffect(() => {
    if (wasMoving.current && !moving) moveButton.current?.focus()
    wasMoving.current = moving
  }, [moving])

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: TABLES_KEY }),
      queryClient.invalidateQueries({ queryKey: ROOMS_KEY }),
    ])
  const open = (next: Mode) => {
    setDone(null)
    setMode(next)
  }

  if (tables.isPending || rooms.isPending) return <p role="status">Caricamento dei tavoli…</p>
  if (!tables.data) return <ErrorNote>{messageOf(tables.error)}</ErrorNote>

  // Se un aggiornamento fallisce restano i dati di prima (e ciò che si stava facendo); se mancano
  // le sale i tavoli e i QR si usano lo stesso.
  const list = tables.data
  const roomList = rooms.data ?? []
  const groups = groupByRoom(list, roomList)
  const loadError = tables.error ?? rooms.error

  return (
    <div style={{ maxWidth: 880, margin: '0 auto', padding: '10px 16px' }}>
      <SectionHeader
        title={moving ? 'Sposta tavoli' : 'Tavoli & QR'}
        sub={summary(list)}
        wrap
        action={
          !moving && (
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {rooms.data && (
                <button type="button" className="btn btn--ghost" onClick={() => open({ kind: 'rooms' })}>
                  <Icon name="table" size={17} /> Sale
                </button>
              )}
              {roomList.length > 0 && list.length > 0 && (
                <button
                  ref={moveButton}
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => {
                    setAnimated(false)
                    open({ kind: 'move' })
                  }}
                >
                  <AdminIcon name="move" size={17} /> Sposta tavoli
                </button>
              )}
              <button type="button" className="btn" onClick={() => open({ kind: 'new', room: null })}>
                <Icon name="plus" size={17} /> Nuovo tavolo
              </button>
            </div>
          )
        }
      />
      {loadError && (
        <div style={{ marginBottom: 18 }}>
          <ErrorNote>{messageOf(loadError)}</ErrorNote>
        </div>
      )}
      <p role="status" className={done ? 'chip chip--ok' : undefined} style={done ? { marginBottom: 18 } : undefined}>
        {done}
      </p>

      {moving ? (
        <MoveTables
          groups={groups}
          rooms={roomList}
          refresh={refresh}
          onCancel={() => setMode(null)}
          onMoved={(message) => {
            setMode(null)
            setDone(message)
          }}
        />
      ) : (
        <>
          {list.length === 0 && groups.length === 0 && (
            <p style={{ color: 'var(--text-2)' }}>Non ci sono tavoli: aggiungi il primo.</p>
          )}
          {groups.map((group) =>
            group.name === null ? (
              <TableGrid key={group.key} tables={group.tables} animated={animated} />
            ) : (
              <section key={group.key} aria-label={group.name} className="room-section">
                <div className="room-section__head">
                  <h3>{group.name}</h3>
                  <span className="room-section__sub tnum">{summary(group.tables)}</span>
                </div>
                {group.tables.length > 0 ? (
                  <TableGrid tables={group.tables} animated={animated} />
                ) : (
                  <div className="card room-section__empty">
                    Nessun tavolo in questa sala
                    <button
                      type="button"
                      className="btn btn--ghost"
                      style={{ fontSize: 13, padding: '8px 14px' }}
                      aria-label={`Aggiungi tavoli in ${group.name}`}
                      onClick={() => open({ kind: 'new', room: group.key === 'none' ? null : group.key })}
                    >
                      <Icon name="plus" size={15} /> Aggiungi tavoli
                    </button>
                  </div>
                )}
              </section>
            ),
          )}
        </>
      )}

      {mode?.kind === 'new' && (
        <NewTable
          rooms={roomList}
          initialRoom={mode.room}
          onClose={() => setMode(null)}
          onCreated={(count) => {
            setMode(null)
            setDone(count === 1 ? 'Tavolo creato' : `${count} tavoli creati`)
            void refresh()
          }}
        />
      )}
      {mode?.kind === 'rooms' && <RoomsDialog rooms={roomList} refresh={refresh} onClose={() => setMode(null)} />}
    </div>
  )
}

function TableGrid({ tables, animated }: { tables: StaffTable[]; animated: boolean }) {
  return (
    <ul
      className={animated ? 'stagger' : undefined}
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fill, minmax(196px, 1fr))',
        gap: 16,
        listStyle: 'none',
        margin: 0,
        padding: 0,
      }}
    >
      {tables.map((table) => (
        <li key={table.id}>
          <TableCard table={table} />
        </li>
      ))}
    </ul>
  )
}
