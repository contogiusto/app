import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { tokenFromHash } from '../account/resetToken'
import { useAccount } from '../account/account'
import { ApiError, api } from '../api/client'
import { Icon } from '../ui/Icon'
import { CenterMessage } from '../ui/layout'
import { Logo } from '../ui/Logo'
import { CustomerReservation } from './CustomerReservation'
import { Outcome } from './Outcome'
import { SLOW_POLL_MS, pollEvery } from './queries'
import { useOutcome } from './useOutcome'

/**
 * `/prenotazione#token=…`: la prenotazione dal link personale (dopo l'invio o dall'email). A
 * differenza del recupero password il token resta nell'indirizzo: l'ospite deve poter ricaricare
 * la pagina o salvarla.
 */
export function ReservationPage() {
  const { hash, state } = useLocation()
  const token = tokenFromHash(hash)
  const justSent = (state as { sent?: boolean } | null)?.sent === true
  const { session } = useAccount()
  const client = useQueryClient()
  const [copied, setCopied] = useState<'ok' | 'failed' | null>(null)
  const { message, report, clear } = useOutcome()
  const queryKey = ['reservation', token]
  const reservation = useQuery({
    queryKey,
    queryFn: () => api.reservations.get(token!),
    enabled: token !== null,
    refetchInterval: pollEvery(SLOW_POLL_MS),
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
  })

  if (token === null || (reservation.error instanceof ApiError && reservation.error.status === 404)) {
    return (
      <CenterMessage
        icon="calendar"
        role="alert"
        title="Prenotazione non trovata"
        body="Il link non è completo oppure la prenotazione è di più di 30 giorni fa. Riaprilo dall’email che hai ricevuto."
      />
    )
  }
  if (reservation.isPending) return <CenterMessage icon="clock" title="Caricamento…" role="status" />
  if (!reservation.data) {
    return <CenterMessage icon="calendar" role="alert" title="Qualcosa non va" body={reservation.error?.message} />
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied('ok')
    } catch {
      setCopied('failed')
    }
  }

  return (
    <div className="app-bg res" style={{ height: '100%', overflow: 'auto' }}>
      <main className="res-page">
        <Logo size={40} />
        <h1 className="display res-title">{justSent ? 'Richiesta inviata' : 'La tua prenotazione'}</h1>
        <Outcome message={message} onClose={clear} />
        <CustomerReservation
          report={report}
          reservation={reservation.data}
          cancel={() => api.reservations.cancel(token)}
          removeNote={() => api.reservations.removeNote(token)}
          onChanged={() => client.invalidateQueries({ queryKey })}
        />
        <section className="res-keep" aria-labelledby="keep">
          <h2 id="keep">Conserva questo link</h2>
          <p>
            {session
              ? 'Se l’hai inviata mentre eri collegato, la ritrovi anche nella tua area. '
              : 'Senza account è l’unico modo per rivedere la prenotazione. '}
            Chi ha il link può vederla e annullarla: tienilo per te.
          </p>
          <div className="res-actions">
            <button type="button" className="btn btn--ghost" onClick={copy}>
              Copia il link
            </button>
            {session && (
              <Link to="/customer/reservations" className="btn btn--ghost" style={{ textDecoration: 'none' }}>
                <Icon name="calendar" size={17} /> Le mie prenotazioni
              </Link>
            )}
          </div>
          <p role="status" style={{ minHeight: 22, marginTop: 8 }}>
            {copied === 'ok' && 'Link copiato.'}
            {copied === 'failed' && 'Non riesco a copiarlo: copialo dalla barra degli indirizzi.'}
          </p>
        </section>
      </main>
    </div>
  )
}
