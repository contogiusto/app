import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Modal } from '../admin/Modal'
import type { Reservation } from '../api/client'
import { peopleLabel, relativeDayLabel } from './dates'
import type { Report } from './useOutcome'
import { StatusChip } from './StatusChip'
import './reservations.css'

type Props = {
  reservation: Reservation
  cancel: () => Promise<Reservation>
  removeNote: () => Promise<Reservation>
  /** Dopo un annullo, una nota tolta o un conflitto: chi mostra la scheda rilegge i dati. */
  onChanged: () => unknown
  /** Esito da mostrare fuori dalla scheda, che può spostarsi o cambiare. */
  report: Report
  /** Livello del titolo: dipende dalla pagina che contiene la scheda. */
  heading?: 'h2' | 'h3'
}

/** La prenotazione vista da chi l'ha fatta, con «Annulla» e «Togli la nota». */
export function CustomerReservation({ reservation: r, cancel, removeNote, onChanged, report, heading: Title = 'h2' }: Props) {
  const [asking, setAsking] = useState(false)
  const cancelling = useMutation({
    mutationFn: cancel,
    onSuccess: () => {
      setAsking(false)
      report({ ok: true, text: 'Prenotazione annullata.' })
    },
    onError: (error) => {
      setAsking(false)
      report({ ok: false, text: error.message })
    },
    // Anche in caso di errore: di solito il ristorante ha appena cambiato lo stato.
    onSettled: () => onChanged(),
  })
  const removing = useMutation({
    mutationFn: removeNote,
    onSuccess: () => report({ ok: true, text: 'Nota tolta: il ristorante non la vede più.' }),
    onError: (error) => report({ ok: false, text: error.message }),
    onSettled: () => onChanged(),
  })

  return (
    <article className="card res-card">
      <div className="res-card__top">
        <StatusChip status={r.status} view="customer" />
      </div>
      <Title className="display res-card__when">
        {relativeDayLabel(r.date)} <span className="tnum">alle {r.time}</span>
      </Title>
      <p className="res-card__line">
        {peopleLabel(r.people)} da{' '}
        <Link to={`/ristorante/${r.restaurant_slug}`} style={{ fontWeight: 600 }}>
          {r.restaurant_name}
        </Link>
      </p>
      {r.status === 'PENDING' && (
        <p className="res-card__line">Il tavolo non è ancora confermato: aspetta la risposta del ristorante.</p>
      )}
      {r.reason && (
        <p className="res-quote">
          <strong>Dal ristorante:</strong> {r.reason}
        </p>
      )}
      {r.name && (
        <p className="res-card__meta">
          A nome di {r.name} · {r.phone} · {r.email}
        </p>
      )}
      {r.note && (
        <div className="res-quote">
          <strong>La tua nota:</strong> {r.note}
          <div style={{ marginTop: 8 }}>
            <button
              type="button"
              className="res-textbtn"
              disabled={removing.isPending}
              onClick={() => removing.mutate()}
            >
              {removing.isPending ? 'Un momento…' : 'Togli la nota'}
            </button>
          </div>
        </div>
      )}
      {r.can_cancel && (
        <button type="button" className="btn btn--ghost" style={{ marginTop: 14 }} onClick={() => setAsking(true)}>
          Annulla la prenotazione
        </button>
      )}
      {asking && (
        <Modal title="Annullare la prenotazione?" role="alertdialog" onClose={() => setAsking(false)}>
          <p style={{ lineHeight: 1.5, color: 'var(--text-2)' }}>
            {r.restaurant_name}, {relativeDayLabel(r.date).toLowerCase()} alle {r.time}. Il ristorante la vedrà
            annullata. Se cambi idea dovrai inviare una nuova richiesta.
          </p>
          <div className="res-actions" style={{ justifyContent: 'flex-end', marginTop: 20 }}>
            <button type="button" className="btn btn--ghost" onClick={() => setAsking(false)}>
              Non annullare
            </button>
            <button
              type="button"
              className="btn btn--danger"
              disabled={cancelling.isPending}
              onClick={() => cancelling.mutate()}
            >
              {cancelling.isPending ? 'Un momento…' : 'Sì, annulla'}
            </button>
          </div>
        </Modal>
      )}
    </article>
  )
}
