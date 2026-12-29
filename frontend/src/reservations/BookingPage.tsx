import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAccount } from '../account/account'
import { ErrorNote } from '../account/parts'
import { loginUrl } from '../account/redirect'
import { ApiError, api, type ReservationIn } from '../api/client'
import { CenterMessage } from '../ui/layout'
import { Stepper } from '../ui/primitives'
import { relativeDayLabel } from './dates'
import './reservations.css'

const NOTE_MAX = 500
const noRetryOn4xx = (count: number, error: Error) =>
  !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2

type Errors = Partial<Record<'date' | 'time' | 'name' | 'email' | 'phone' | 'consent', string>>

/** `/ristorante/<slug>/prenota`: richiesta di un tavolo, con o senza account. */
export function BookingPage() {
  const { slug = '' } = useParams()
  const restaurant = useQuery({
    queryKey: ['restaurant', slug],
    queryFn: () => api.restaurant(slug),
    retry: noRetryOn4xx,
  })
  const enabled = restaurant.data?.reservations_enabled === true
  const days = useQuery({
    queryKey: ['booking', slug, 'days'],
    queryFn: () => api.reservations.days(slug),
    enabled,
    retry: noRetryOn4xx,
  })

  const error = restaurant.error ?? days.error
  if (error) {
    const missing = error instanceof ApiError && error.status === 404
    return (
      <CenterMessage
        icon="calendar"
        role="alert"
        title={missing ? 'Prenotazioni non disponibili' : 'Qualcosa non va'}
        body={missing ? 'Il link non è corretto o il locale non accetta prenotazioni dall’app.' : 'Riprova tra poco.'}
      />
    )
  }
  if (restaurant.data && !enabled) {
    return (
      <CenterMessage
        icon="calendar"
        title="Prenotazioni non disponibili"
        body={`${restaurant.data.name} non accetta prenotazioni dall’app: contatta il locale.`}
      />
    )
  }
  if (!restaurant.data || !days.data) return <CenterMessage icon="clock" title="Caricamento…" role="status" />

  return (
    <div className="app-bg res" style={{ height: '100%', overflow: 'auto' }}>
      <main className="res-page">
        <Link to={`/ristorante/${slug}`}>← {restaurant.data.name}</Link>
        <h1 className="display res-title">Prenota un tavolo</h1>
        {days.data.days.length === 0 ? (
          <p style={{ lineHeight: 1.5, color: 'var(--text-2)' }}>
            {days.data.configured
              ? 'Nei prossimi giorni non ci sono orari prenotabili. Riprova più avanti o contatta il locale.'
              : 'Le prenotazioni non sono ancora aperte: il locale deve scegliere gli orari. Riprova più avanti.'}
          </p>
        ) : (
          <BookingForm slug={slug} days={days.data.days} maxPeople={days.data.max_people} />
        )}
      </main>
    </div>
  )
}

function BookingForm({ slug, days, maxPeople }: { slug: string; days: string[]; maxPeople: number }) {
  const { session } = useAccount()
  const customer = session?.customer
  const navigate = useNavigate()
  const client = useQueryClient()
  const [people, setPeople] = useState(Math.min(2, maxPeople))
  const [chosenDate, setDate] = useState('')
  const [chosenTime, setTime] = useState('')
  const [name, setName] = useState(customer ? `${customer.first_name} ${customer.last_name}` : '')
  const [email, setEmail] = useState(customer?.email ?? '')
  const [phone, setPhone] = useState('')
  const [note, setNote] = useState('')
  const [consent, setConsent] = useState(false)
  const [errors, setErrors] = useState<Errors>({})

  // Le scelte si rileggono dopo un rifiuto: ciò che non c'è più non vale come scelto.
  const date = days.includes(chosenDate) ? chosenDate : ''
  const times = useQuery({
    queryKey: ['booking', slug, 'times', date],
    queryFn: () => api.reservations.times(slug, date),
    enabled: date !== '',
    retry: noRetryOn4xx,
  })
  const time = times.data?.times.includes(chosenTime) ? chosenTime : ''
  const hasNote = note.trim() !== ''

  const send = useMutation({
    mutationFn: (data: ReservationIn) => api.reservations.create(slug, data),
    onSuccess: (created) => {
      void client.invalidateQueries({ queryKey: ['customer', 'reservations'] })
      navigate(`/prenotazione#token=${created.token}`, { replace: true, state: { sent: true } })
    },
    // L'orario può non essere più valido (regole cambiate, preavviso): si rileggono le scelte.
    onError: () => client.invalidateQueries({ queryKey: ['booking', slug] }),
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (send.isPending) return
    const found: Errors = {}
    if (!date) found.date = 'Scegli un giorno'
    if (!time) found.time = date ? 'Scegli un orario' : 'Scegli prima il giorno, poi l’orario'
    if (!name.trim()) found.name = 'Scrivi il nome della prenotazione'
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = 'Scrivi un’email valida, es. nome@esempio.it'
    if (!/^\+?[0-9][0-9 ./()-]{5,28}$/.test(phone.trim())) found.phone = 'Scrivi un numero di telefono valido'
    if (hasNote && !consent) found.consent = 'Per inviare la nota serve il tuo consenso. In alternativa cancella la nota.'
    setErrors(found)
    const first = Object.keys(found)[0]
    if (first) {
      document.getElementById(`book-${first}`)?.focus()
      return
    }
    send.mutate({
      people,
      date,
      time,
      name: name.trim(),
      email: email.trim(),
      phone: phone.trim(),
      note: hasNote ? note.trim() : null,
      note_consent: hasNote && consent,
    })
  }

  const describe = (field: keyof Errors) => ({
    'aria-invalid': errors[field] ? true : undefined,
    'aria-describedby': errors[field] ? `book-${field}-error` : undefined,
  })
  const problem = (field: keyof Errors) =>
    errors[field] && (
      <p id={`book-${field}-error`} className="res-error">
        {errors[field]}
      </p>
    )

  return (
    <form onSubmit={submit} noValidate className="res-form">
      <div className="res-people">
        <div>
          <span className="field-label" style={{ marginBottom: 0 }}>
            Persone
          </span>
          <span className="res-hint">Al massimo {maxPeople}</span>
        </div>
        <Stepper value={people} onChange={setPeople} min={1} max={maxPeople} label="una persona" />
      </div>

      <div>
        <label className="field-label" htmlFor="book-date">
          Giorno
        </label>
        <select
          id="book-date"
          className="field"
          value={date}
          onChange={(event) => {
            setDate(event.target.value)
            setTime('')
          }}
          {...describe('date')}
        >
          <option value="">Scegli il giorno</option>
          {days.map((day) => (
            <option key={day} value={day}>
              {relativeDayLabel(day)}
            </option>
          ))}
        </select>
        {problem('date')}
      </div>

      <fieldset className="res-times" id="book-time" tabIndex={-1} {...describe('time')}>
        <legend className="field-label">Orario</legend>
        {!date && <p className="res-hint">Scegli il giorno per vedere gli orari.</p>}
        {date && times.isPending && <p role="status">Caricamento degli orari…</p>}
        {times.isError && <ErrorNote>{times.error.message}</ErrorNote>}
        {times.data?.times.length === 0 && (
          <p className="res-hint">In questo giorno non ci sono più orari: scegline un altro.</p>
        )}
        {times.data && times.data.times.length > 0 && (
          <div className="res-times__grid">
            {times.data.times.map((t) => (
              <label key={t} className="res-time tnum">
                <input type="radio" name="time" value={t} checked={time === t} onChange={() => setTime(t)} />
                <span>{t}</span>
              </label>
            ))}
          </div>
        )}
        {problem('time')}
      </fieldset>

      <div>
        <label className="field-label" htmlFor="book-name">
          Nome e cognome
        </label>
        <input
          id="book-name"
          className="field"
          autoComplete="name"
          maxLength={100}
          value={name}
          onChange={(e) => setName(e.target.value)}
          {...describe('name')}
        />
        {problem('name')}
      </div>
      <div>
        <label className="field-label" htmlFor="book-email">
          Email
        </label>
        <input
          id="book-email"
          className="field"
          type="email"
          autoComplete="email"
          maxLength={254}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          {...describe('email')}
        />
        {problem('email')}
      </div>
      <div>
        <label className="field-label" htmlFor="book-phone">
          Telefono
        </label>
        <input
          id="book-phone"
          className="field"
          type="tel"
          autoComplete="tel"
          maxLength={30}
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          {...describe('phone')}
        />
        {problem('phone')}
      </div>

      <div>
        <label className="field-label" htmlFor="book-note">
          Note (facoltative)
        </label>
        <textarea
          id="book-note"
          className="field"
          rows={3}
          maxLength={NOTE_MAX}
          value={note}
          onChange={(e) => {
            setNote(e.target.value)
            // Il consenso vale per una nota: se si svuota, la prossima volta si chiede di nuovo.
            if (e.target.value.trim() === '') setConsent(false)
          }}
          aria-describedby="book-note-hint"
        />
        <p id="book-note-hint" className="res-hint">
          Allergie, intolleranze o esigenze particolari, per esempio un seggiolone.
        </p>
        {hasNote && (
          <>
            <label className="res-consent">
              <input
                id="book-consent"
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                {...describe('consent')}
              />
              <span>
                Acconsento a che il ristorante legga questa nota per gestire la prenotazione, anche se
                contiene dati sulla salute come le allergie. Posso toglierla quando voglio.
              </span>
            </label>
            {problem('consent')}
          </>
        )}
      </div>

      {send.isError && <ErrorNote>{send.error.message}</ErrorNote>}
      <button type="submit" className="btn btn--lg btn--block" disabled={send.isPending}>
        {send.isPending ? 'Invio…' : 'Invia la richiesta'}
      </button>
      <p className="res-hint">
        Il tavolo è tuo solo dopo la conferma del ristorante. Usiamo i tuoi dati per gestire la
        prenotazione e li cancelliamo 30 giorni dopo la data: leggi l’<Link to="/privacy">informativa</Link>.
      </p>
      {!session && (
        <p className="res-hint">
          Hai un account?{' '}
          <Link to={loginUrl(`/ristorante/${slug}/prenota`, 'login')}>Accedi</Link> per ritrovare la
          prenotazione nella tua area.
        </p>
      )}
    </form>
  )
}
