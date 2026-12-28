import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Modal } from '../admin/Modal'
import { ErrorNote, SectionHeader } from '../admin/parts'
import { api, type StaffReservation } from '../api/client'
import { Icon } from '../ui/Icon'
import { Outcome } from './Outcome'
import { byDay, peopleLabel, relativeDayLabel } from './dates'
import {
  useRefreshReservations,
  useReservationSettings,
  useReservationSummary,
  useStaffReservations,
} from './queries'
import { StatusChip } from './StatusChip'
import { type Report, useOutcome } from './useOutcome'
import './reservations.css'

const REASON_MAX = 300

/** Prenotazioni del locale, uguali per ristoratore e cameriere; solo il primo cambia le regole. */
export function StaffReservations({ settingsPath }: { settingsPath?: string }) {
  const [scope, setScope] = useState<'upcoming' | 'past'>('upcoming')
  const list = useStaffReservations(scope)
  const summary = useReservationSummary()
  const settings = useReservationSettings()
  const { message, report, clear } = useOutcome()
  // La finestra sta qui e non nella riga: se nel frattempo un collega risponde, la riga si
  // sposta ma chi sta scrivendo il messaggio non lo perde.
  const [dialog, setDialog] = useState<Dialog | null>(null)

  const pending = list.data?.filter((r) => r.status === 'PENDING') ?? []
  const rest = list.data?.filter((r) => r.status !== 'PENDING') ?? []
  const notConfigured = settings.data?.windows.length === 0

  return (
    <div className="res res-staff">
      <SectionHeader
        title="Prenotazioni"
        action={
          settingsPath &&
          summary.data?.enabled && (
            <Link to={settingsPath} className="btn btn--ghost" style={{ textDecoration: 'none' }}>
              <Icon name="clock" size={17} /> Orari e limiti
            </Link>
          )
        }
      />
      {summary.data?.enabled === false && (
        <p className="res-notice">
          Il modulo è spento: non arrivano nuove richieste. Qui restano quelle già inviate.
        </p>
      )}
      {summary.data?.enabled && notConfigured && (
        <p className="res-notice">
          I clienti non possono ancora prenotare: mancano gli orari.{' '}
          {settingsPath ? <Link to={settingsPath}>Imposta gli orari</Link> : 'Li imposta il ristoratore.'}
        </p>
      )}
      <Outcome message={message} onClose={clear} />
      <div className="res-tabs" role="group" aria-label="Periodo">
        <button type="button" aria-pressed={scope === 'upcoming'} onClick={() => setScope('upcoming')}>
          Da oggi
        </button>
        <button type="button" aria-pressed={scope === 'past'} onClick={() => setScope('past')}>
          Passate
        </button>
      </div>

      {list.isPending && <p role="status">Caricamento…</p>}
      {list.isError && <ErrorNote>{list.error.message}</ErrorNote>}
      {list.data?.length === 0 && (
        <p style={{ color: 'var(--text-2)', padding: '18px 0' }}>
          {scope === 'upcoming'
            ? 'Nessuna prenotazione da oggi in avanti.'
            : 'Nessuna prenotazione negli ultimi 30 giorni.'}
        </p>
      )}

      {pending.length > 0 && (
        <section aria-labelledby="res-pending">
          <h3 id="res-pending" className="display res-section">
            Da confermare <span className="tnum">({pending.length})</span>
          </h3>
          <ul className="res-list">
            {pending.map((r) => (
              <Row key={r.id} reservation={r} showDay report={report} ask={setDialog} />
            ))}
          </ul>
        </section>
      )}
      {byDay(rest).map((group) => {
        const confirmed = group.items.filter((r) => r.status === 'CONFIRMED')
        const guests = confirmed.reduce((sum, r) => sum + r.people, 0)
        return (
          <section key={group.date} aria-labelledby={`res-${group.date}`}>
            <h3 id={`res-${group.date}`} className="display res-section">
              {relativeDayLabel(group.date)}{' '}
              {confirmed.length > 0 && (
                <span className="res-section__sub">
                  {confirmed.length} {confirmed.length === 1 ? 'confermata' : 'confermate'}, {peopleLabel(guests)}
                </span>
              )}
            </h3>
            <ul className="res-list">
              {group.items.map((r) => (
                <Row key={r.id} reservation={r} report={report} ask={setDialog} />
              ))}
            </ul>
          </section>
        )
      })}
      {dialog && <ReasonDialog {...dialog} report={report} onClose={() => setDialog(null)} />}
    </div>
  )
}

type Dialog = { reservation: StaffReservation; action: 'reject' | 'revoke' }
const nameOf = (r: StaffReservation) => r.name ?? 'Cliente eliminato'

function Row({
  reservation: r,
  showDay = false,
  report,
  ask,
}: {
  reservation: StaffReservation
  showDay?: boolean
  report: Report
  ask: (dialog: Dialog) => void
}) {
  const refresh = useRefreshReservations()
  const name = nameOf(r)
  const confirm = useMutation({
    mutationFn: () => api.staff.reservations.confirm(r.id),
    onSuccess: () => report({ ok: true, text: `Prenotazione di ${name} confermata.` }),
    onError: (error) => report({ ok: false, text: `${name}: ${error.message}` }),
    // Anche in caso di errore si rilegge: di solito qualcun altro ha appena cambiato lo stato.
    onSettled: refresh,
  })

  return (
    <li className="card res-row" aria-label={`${name}, ${relativeDayLabel(r.date)} alle ${r.time}`}>
      <div className="res-row__time display tnum">{r.time}</div>
      <div className="res-row__body">
        <div className="res-row__head">
          <strong>{name}</strong>
          <StatusChip status={r.status} view="staff" />
          {r.note && (
            <span className="chip chip--accent">
              <span className="dot" aria-hidden="true" /> Con nota
            </span>
          )}
        </div>
        <p className="res-card__line">
          {peopleLabel(r.people)}
          {showDay && ` · ${relativeDayLabel(r.date)}`}
        </p>
        {r.phone && (
          <p className="res-row__contacts">
            <a href={`tel:${r.phone.replace(/[^+\d]/g, '')}`}>{r.phone}</a>
            <a href={`mailto:${r.email}`}>{r.email}</a>
          </p>
        )}
        {r.note && (
          <p className="res-quote">
            <strong>Nota:</strong> {r.note}
          </p>
        )}
        {r.note_removed && <p className="res-hint">Nota rimossa dal cliente.</p>}
        {r.reason && (
          <p className="res-quote">
            <strong>Il vostro messaggio:</strong> {r.reason}
          </p>
        )}
        {r.open && r.status === 'PENDING' && (
          <div className="res-actions" style={{ marginTop: 12 }}>
            <button type="button" className="btn" disabled={confirm.isPending} onClick={() => confirm.mutate()}>
              <Icon name="check" size={17} /> {confirm.isPending ? 'Un momento…' : 'Conferma'}
            </button>
            <button type="button" className="btn btn--ghost" onClick={() => ask({ reservation: r, action: 'reject' })}>
              Rifiuta
            </button>
          </div>
        )}
        {r.open && r.status === 'CONFIRMED' && (
          <div className="res-actions" style={{ marginTop: 12 }}>
            <button type="button" className="btn btn--ghost" onClick={() => ask({ reservation: r, action: 'revoke' })}>
              Disdici
            </button>
          </div>
        )}
      </div>
    </li>
  )
}

const DIALOG = {
  reject: { title: 'Rifiutare la richiesta?', submit: 'Rifiuta', done: 'rifiutata', run: api.staff.reservations.reject },
  revoke: { title: 'Disdire la prenotazione?', submit: 'Disdici', done: 'disdetta', run: api.staff.reservations.revoke },
}

function ReasonDialog({
  reservation: r,
  action,
  report,
  onClose,
}: Dialog & { report: Report; onClose: () => void }) {
  const { title, submit, done, run } = DIALOG[action]
  const refresh = useRefreshReservations()
  const [reason, setReason] = useState('')
  const mutation = useMutation({
    mutationFn: () => run(r.id, reason.trim()),
    onSuccess: () => {
      onClose()
      report({ ok: true, text: `Prenotazione di ${nameOf(r)} ${done}.` })
      return refresh()
    },
    // Senza attendere la rilettura: l'errore si mostra subito, nella finestra ancora aperta.
    onError: () => void refresh(),
  })
  return (
    <Modal title={title} role="alertdialog" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!mutation.isPending) mutation.mutate()
        }}
      >
        <p style={{ color: 'var(--text-2)', lineHeight: 1.5, marginBottom: 16 }}>
          {nameOf(r)}, {peopleLabel(r.people)}, {relativeDayLabel(r.date).toLowerCase()} alle{' '}
          {r.time}. Non si può tornare indietro.
        </p>
        <label className="field-label" htmlFor="res-reason">
          Messaggio per il cliente (facoltativo)
        </label>
        <textarea
          id="res-reason"
          className="field"
          rows={3}
          maxLength={REASON_MAX}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        {mutation.isError && (
          <div style={{ marginTop: 14 }}>
            <ErrorNote>{mutation.error.message}</ErrorNote>
          </div>
        )}
        <div className="res-actions" style={{ justifyContent: 'flex-end', marginTop: 20 }}>
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Torna indietro
          </button>
          <button type="submit" className="btn btn--danger" disabled={mutation.isPending}>
            {mutation.isPending ? 'Un momento…' : submit}
          </button>
        </div>
      </form>
    </Modal>
  )
}
