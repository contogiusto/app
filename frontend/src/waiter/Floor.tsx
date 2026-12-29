import { useEffect, useState } from 'react'
import { Link, NavLink, useParams } from 'react-router-dom'
import { useStaffBase } from '../staff/paths'
import { groupByRoom } from '../staff/rooms'
import type { OpenSession, StaffTable } from '../api/client'
import { parseMoney } from '../lib/money'
import { Icon } from '../ui/Icon'
import { CenterMessage } from '../ui/layout'
import { OpenSessionPane } from './OpenSessionPane'
import { cashLabel, paidRatio } from './logic'
import { ErrorNote } from './parts'
import { useOpenSessions, useTables } from './queries'
import { loadRoomChoice, saveRoomChoice, validChoice, type RoomChoice } from './roomChoice'
import { RoomFilter } from './RoomFilter'
import { SessionPanel } from './SessionPanel'

/** Elenco dei tavoli a sinistra (diviso per sala, se ce ne sono) e, a destra, il tavolo scelto. */
export function Floor() {
  const base = useStaffBase()
  const tableId = /^table\/(\d+)$/.exec(useParams()['*'] ?? '')?.[1]
  const tables = useTables()
  const open = useOpenSessions()
  const selected = tableId === undefined ? null : Number(tableId)
  const summaries = new Map((open.data ?? []).map((s) => [s.table_id, s]))
  const table = tables.data?.find((t) => t.id === selected)

  const [chosen, setChosen] = useState<RoomChoice>(loadRoomChoice)
  const groups = groupByRoom(tables.data ?? [])
  const hasRooms = groups.some((g) => g.name !== null)
  const choice = validChoice(chosen, groups)
  // Sala sparita o rimasta vuota: si torna a «Tutte» davvero, altrimenti il filtro si
  // riattiverebbe da solo quando la sala riceve di nuovo tavoli.
  const loaded = tables.data !== undefined
  if (loaded && chosen !== choice) setChosen(choice)
  useEffect(() => {
    if (loaded) saveRoomChoice(choice)
  }, [loaded, choice])
  const rows = (list: StaffTable[]) =>
    list.map((t) => <TableRow key={t.id} table={t} summary={summaries.get(t.id)} />)

  return (
    <div className={`waiter ${selected === null ? '' : 'waiter--detail'}`}>
      <nav className="waiter__rail" aria-label="Tavoli">
        {tables.isPending && <p role="status" style={{ padding: 12, color: 'var(--text-3)' }}>Caricamento…</p>}
        {tables.error && !tables.data && <ErrorNote error={tables.error} />}
        {tables.data?.length === 0 && (
          <p style={{ padding: 12, color: 'var(--text-3)', fontSize: 13.5 }}>
            Nessun tavolo: chiedi al ristoratore di crearli.
          </p>
        )}
        {hasRooms ? (
          <>
            <RoomFilter
              choice={choice}
              options={groups.map((g) => ({
                key: g.key,
                name: g.name ?? '',
                tables: g.tables.length,
                cash: g.tables.reduce((sum, t) => sum + (summaries.get(t.id)?.cash_pending ?? 0), 0),
              }))}
              onChoose={setChosen}
            />
            {/* Un solo contenitore: cambiando sala l'animazione d'ingresso non riparte. */}
            <div className="waiter__rooms">
              {groups
                .filter((g) => choice === 'all' || g.key === choice)
                .map((g) => (
                  <section key={g.key} aria-label={g.name ?? undefined} className="waiter__room">
                    {/* Con una sala scelta il nome è già nella tendina. */}
                    <h2 className={choice === 'all' ? 'waiter__room-name' : 'sr-only'}>{g.name}</h2>
                    {rows(g.tables)}
                  </section>
                ))}
            </div>
          </>
        ) : (
          rows(tables.data ?? [])
        )}
      </nav>

      <section className="waiter__detail" aria-label="Dettaglio del tavolo" style={{ minWidth: 0 }}>
        <Link
          to={`${base}/waiter`}
          className="btn btn--ghost waiter__back"
          style={{ padding: '8px 14px', fontSize: 13, marginBottom: 14 }}
        >
          <Icon name="arrow" size={15} style={{ transform: 'rotate(180deg)' }} /> Tavoli
        </Link>
        {tables.error && tables.data && <ErrorNote error={tables.error} />}
        {selected === null ? (
          <p style={{ color: 'var(--text-3)', padding: 24 }}>Scegli un tavolo dall’elenco.</p>
        ) : table ? (
          <TableDetail key={table.id} table={table} />
        ) : (
          tables.data && (
            <CenterMessage icon="table" title="Tavolo non trovato" body="Torna all’elenco e scegline un altro." />
          )
        )}
      </section>
    </div>
  )
}

function TableRow({ table, summary }: { table: StaffTable; summary?: OpenSession }) {
  const base = useStaffBase()
  const isOpen = table.open_session_id !== null
  const total = summary ? parseMoney(summary.total) : 0
  const percent = summary ? Math.round(paidRatio(parseMoney(summary.paid_total), total) * 100) : 0
  const cash = summary?.cash_pending ?? 0
  const detail = !isOpen
    ? 'Libero'
    : summary
      ? `${summary.coperti} coperti · ${percent}% pagamenti`
      : 'Sessione aperta'
  const label = [`Tavolo ${table.number}`, detail, cash > 0 && cashLabel(cash)]
    .filter(Boolean)
    .join(', ')

  return (
    <NavLink to={`${base}/waiter/table/${table.id}`} className="waiter__row" aria-label={label}>
      <div
        className="tnum"
        style={{
          width: 40,
          height: 40,
          borderRadius: '50%',
          flexShrink: 0,
          background: isOpen ? 'var(--accent)' : 'transparent',
          boxShadow: isOpen ? 'none' : 'inset 0 0 0 2px var(--border-strong)',
          color: isOpen ? 'var(--on-accent)' : 'var(--text-3)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontWeight: 700,
          fontSize: 15,
        }}
      >
        {table.number}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 600 }}>Tavolo {table.number}</div>
        <div style={{ fontSize: 11.5, color: isOpen ? 'var(--ok-deep)' : 'var(--text-3)' }}>{detail}</div>
        {cash > 0 && (
          <span className="chip chip--warn" style={{ fontSize: 11, padding: '2px 8px', marginTop: 4 }}>
            <Icon name="cash" size={12} /> {cashLabel(cash)}
          </span>
        )}
      </div>
      {isOpen && summary && (
        <span
          aria-hidden="true"
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            background: total > 0 && percent >= 100 ? 'var(--ok)' : 'var(--warn)',
          }}
        />
      )}
    </NavLink>
  )
}

/**
 * Tavolo libero: si apre una sessione. Occupato: la sessione. Se si chiude mentre la si guarda
 * (da sola, perché tutto è pagato, o per mano di un collega) resta visibile in sola lettura
 * finché non si torna al tavolo.
 */
function TableDetail({ table }: { table: StaffTable }) {
  const openId = table.open_session_id
  const [remembered, setRemembered] = useState(openId)
  // Si regola durante il render (e non in un effetto): niente frame con la sessione sbagliata.
  if (openId !== null && openId !== remembered) setRemembered(openId)

  const sessionId = openId ?? remembered
  if (sessionId === null) return <OpenSessionPane table={table} />
  return (
    <SessionPanel
      key={sessionId}
      sessionId={sessionId}
      table={table}
      onLeave={() => setRemembered(null)}
    />
  )
}
