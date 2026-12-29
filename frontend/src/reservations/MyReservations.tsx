import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useAccount } from '../account/account'
import { ErrorNote } from '../account/parts'
import { api, type Reservation } from '../api/client'
import { Icon } from '../ui/Icon'
import { CustomerReservation } from './CustomerReservation'
import { Outcome } from './Outcome'
import { SLOW_POLL_MS, pollEvery } from './queries'
import { useOutcome } from './useOutcome'
import './reservations.css'

/** /customer/reservations: le prenotazioni fatte con l'account, in tutti i ristoranti. */
export function MyReservations() {
  const { session } = useAccount()
  const client = useQueryClient()
  const { message, report, clear } = useOutcome()
  const queryKey = ['customer', 'reservations', session?.customer.id ?? null]
  const reservations = useQuery({
    queryKey,
    queryFn: api.customer.reservations,
    enabled: session !== null,
    refetchInterval: pollEvery(SLOW_POLL_MS),
  })
  // Ancora aperte: in attesa o confermate, prima dell'orario (lo decide il server).
  const next = reservations.data?.filter((r) => r.can_cancel) ?? []
  const others = reservations.data?.filter((r) => !r.can_cancel).reverse() ?? []

  const cards = (items: Reservation[]) =>
    items.map((r) => (
      <li key={r.id}>
        <CustomerReservation
          reservation={r}
          report={report}
          heading="h3"
          cancel={() => api.customer.cancelReservation(r.id)}
          removeNote={() => api.customer.removeReservationNote(r.id)}
          onChanged={() => client.invalidateQueries({ queryKey })}
        />
      </li>
    ))

  return (
    <div className="res">
      <h1 className="display" style={{ fontSize: 28, lineHeight: 1.15, marginBottom: 6 }}>
        Prenotazioni
      </h1>
      <p style={{ color: 'var(--text-2)', fontSize: 14.5, marginBottom: 20 }}>
        Quelle inviate mentre eri collegato. Restano qui fino a 30 giorni dopo la data.
      </p>
      <Outcome message={message} onClose={clear} />
      {reservations.isPending && <p role="status">Caricamento…</p>}
      {reservations.isError && !reservations.data && (
        <>
          <ErrorNote>{reservations.error.message}</ErrorNote>
          <button type="button" className="btn btn--ghost" style={{ marginTop: 12 }} onClick={() => reservations.refetch()}>
            Riprova
          </button>
        </>
      )}
      {reservations.data?.length === 0 && (
        <div className="card" style={{ padding: 24, textAlign: 'center' }}>
          <span style={{ display: 'inline-block', color: 'var(--text-3)' }}>
            <Icon name="calendar" size={30} />
          </span>
          <p style={{ marginTop: 10, color: 'var(--text-2)', lineHeight: 1.5 }}>
            Nessuna prenotazione. Per chiedere un tavolo apri la pagina di un ristorante che accetta
            prenotazioni.
          </p>
        </div>
      )}
      {next.length > 0 && (
        <section aria-labelledby="next">
          <h2 id="next" className="display res-section">
            Prossime
          </h2>
          <ul className="res-list">{cards(next)}</ul>
        </section>
      )}
      {others.length > 0 && (
        <section aria-labelledby="others">
          <h2 id="others" className="display res-section">
            Passate e annullate
          </h2>
          <ul className="res-list res-list--quiet">{cards(others)}</ul>
        </section>
      )}
    </div>
  )
}
