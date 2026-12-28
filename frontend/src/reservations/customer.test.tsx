import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { loginAsAnna, renderApp } from '../account/testing'
import { ApiError, api, type Reservation } from '../api/client'

const reservation = (over: Partial<Reservation> = {}): Reservation => ({
  id: 1,
  restaurant_name: 'Da Gino',
  restaurant_slug: 'da-gino',
  people: 4,
  date: '2027-01-05',
  time: '20:30',
  status: 'PENDING',
  name: 'Anna Russo',
  email: 'anna@example.com',
  phone: '333 1234567',
  note: null,
  reason: null,
  can_cancel: true,
  ...over,
})

beforeEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  vi.spyOn(api, 'restaurant').mockResolvedValue({ slug: 'da-gino', name: 'Da Gino', reservations_enabled: true })
  vi.spyOn(api.reservations, 'days').mockResolvedValue({
    max_people: 6,
    configured: true,
    days: ['2027-01-05', '2027-01-06'],
  })
  vi.spyOn(api.reservations, 'times').mockResolvedValue({ times: ['20:00', '20:30'] })
  vi.spyOn(api.reservations, 'create').mockResolvedValue({ ...reservation(), token: 'tok-1' })
  vi.spyOn(api.reservations, 'get').mockResolvedValue(reservation())
})

const URL_PRENOTA = '/ristorante/da-gino/prenota'

async function chooseSlot() {
  await userEvent.selectOptions(await screen.findByLabelText('Giorno'), '2027-01-05')
  await userEvent.click(await screen.findByRole('radio', { name: '20:30' }))
}

describe('richiesta di prenotazione', () => {
  it('un ospite prenota e arriva alla pagina del link, ancora in attesa', async () => {
    renderApp(URL_PRENOTA)
    await chooseSlot()
    await userEvent.click(screen.getByRole('button', { name: 'Aggiungi una persona' }))
    await userEvent.type(screen.getByLabelText('Nome e cognome'), 'Anna Russo')
    await userEvent.type(screen.getByLabelText('Email'), 'anna@example.com')
    await userEvent.type(screen.getByLabelText('Telefono'), '333 1234567')
    expect(screen.queryByRole('checkbox')).toBeNull() // senza nota nessun consenso
    expect(screen.getByRole('link', { name: 'informativa' })).toHaveAttribute('href', '/privacy')
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))

    expect(api.reservations.create).toHaveBeenCalledWith('da-gino', {
      people: 3,
      date: '2027-01-05',
      time: '20:30',
      name: 'Anna Russo',
      email: 'anna@example.com',
      phone: '333 1234567',
      note: null,
      note_consent: false,
    })
    expect(await screen.findByRole('heading', { name: 'Richiesta inviata' })).toBeInTheDocument()
    expect(api.reservations.get).toHaveBeenCalledWith('tok-1')
    expect(screen.getByText(/non è ancora confermato/)).toBeInTheDocument()
    expect(screen.getByText(/Senza account è l’unico modo/)).toBeInTheDocument()
  })

  it('chi è collegato trova nome ed email già scritti', async () => {
    loginAsAnna()
    renderApp(URL_PRENOTA)
    expect(await screen.findByLabelText('Nome e cognome')).toHaveValue('Anna Russo')
    expect(screen.getByLabelText('Email')).toHaveValue('anna@example.com')
  })

  it('una nota chiede il consenso, mai già dato, e senza non parte', async () => {
    loginAsAnna()
    renderApp(URL_PRENOTA)
    await chooseSlot()
    await userEvent.type(screen.getByLabelText('Telefono'), '333 1234567')
    await userEvent.type(screen.getByLabelText('Note (facoltative)'), 'Celiachia')
    const consent = screen.getByRole('checkbox')
    expect(consent).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))
    expect(api.reservations.create).not.toHaveBeenCalled()
    expect(consent).toHaveFocus()
    expect(consent).toHaveAccessibleDescription(/serve il tuo consenso/)

    await userEvent.click(consent)
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))
    expect(vi.mocked(api.reservations.create).mock.calls[0][1]).toMatchObject({
      note: 'Celiachia',
      note_consent: true,
    })
  })

  it('i campi mancanti sono segnalati e il primo prende il focus', async () => {
    renderApp(URL_PRENOTA)
    const day = await screen.findByLabelText('Giorno')
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))
    expect(day).toHaveFocus()
    expect(day).toHaveAccessibleDescription('Scegli un giorno')
    expect(screen.getByLabelText('Telefono')).toBeInvalid()
    expect(api.reservations.create).not.toHaveBeenCalled()
  })

  it('un orario non più valido: mostra il motivo e rilegge le scelte', async () => {
    vi.mocked(api.reservations.create).mockRejectedValue(
      new ApiError(422, 'Questo orario non è più disponibile: scegline un altro'),
    )
    loginAsAnna()
    renderApp(URL_PRENOTA)
    await chooseSlot()
    await userEvent.type(screen.getByLabelText('Telefono'), '333 1234567')
    vi.mocked(api.reservations.times).mockResolvedValue({ times: ['21:00'] })
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('non è più disponibile')
    await waitFor(() => expect(screen.queryByRole('radio', { name: '20:30' })).toBeNull())
    // L'orario sparito non resta scelto di nascosto.
    await userEvent.click(screen.getByRole('button', { name: 'Invia la richiesta' }))
    expect(api.reservations.create).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Scegli un orario')).toBeInTheDocument()
  })

  it('modulo spento e orari non impostati si spiegano, senza modulo da compilare', async () => {
    vi.mocked(api.restaurant).mockResolvedValue({ slug: 'da-gino', name: 'Da Gino', reservations_enabled: false })
    const { unmount } = renderApp(URL_PRENOTA)
    expect(await screen.findByText(/non accetta prenotazioni dall’app/)).toBeInTheDocument()
    unmount()

    vi.mocked(api.restaurant).mockResolvedValue({ slug: 'da-gino', name: 'Da Gino', reservations_enabled: true })
    vi.mocked(api.reservations.days).mockResolvedValue({ max_people: 6, configured: false, days: [] })
    renderApp(URL_PRENOTA)
    expect(await screen.findByText(/non sono ancora aperte/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Invia la richiesta' })).toBeNull()
  })
})

describe('link personale', () => {
  it('mostra il rifiuto con il messaggio del ristorante, senza annullo', async () => {
    vi.mocked(api.reservations.get).mockResolvedValue(
      reservation({ status: 'REJECTED', reason: 'Siamo al completo', can_cancel: false }),
    )
    renderApp('/prenotazione#token=tok-1')
    expect(await screen.findByText('Rifiutata dal ristorante')).toBeInTheDocument()
    expect(screen.getByText('Siamo al completo')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Annulla/ })).toBeNull()
  })

  it('annulla solo dopo la conferma', async () => {
    vi.spyOn(api.reservations, 'cancel').mockResolvedValue(reservation({ status: 'CANCELLED', can_cancel: false }))
    renderApp('/prenotazione#token=tok-1')
    await userEvent.click(await screen.findByRole('button', { name: 'Annulla la prenotazione' }))
    expect(api.reservations.cancel).not.toHaveBeenCalled()
    vi.mocked(api.reservations.get).mockResolvedValue(reservation({ status: 'CANCELLED', can_cancel: false }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Sì, annulla' }))
    expect(api.reservations.cancel).toHaveBeenCalledWith('tok-1')
    expect(await screen.findByText('Annullata da te')).toBeInTheDocument()
  })

  it('toglie la nota senza annullare', async () => {
    vi.mocked(api.reservations.get).mockResolvedValue(reservation({ note: 'Celiachia' }))
    vi.spyOn(api.reservations, 'removeNote').mockResolvedValue(reservation())
    renderApp('/prenotazione#token=tok-1')
    const button = await screen.findByRole('button', { name: 'Togli la nota' })
    vi.mocked(api.reservations.get).mockResolvedValue(reservation())
    await userEvent.click(button)
    await waitFor(() => expect(screen.queryByText('Celiachia')).toBeNull())
    expect(screen.getByText('In attesa di conferma')).toBeInTheDocument()
  })

  it('senza token o con un link sbagliato dice la stessa cosa', async () => {
    const { unmount } = renderApp('/prenotazione')
    expect(await screen.findByRole('alert')).toHaveTextContent('Prenotazione non trovata')
    unmount()
    vi.mocked(api.reservations.get).mockRejectedValue(new ApiError(404, 'Prenotazione non trovata'))
    renderApp('/prenotazione#token=sbagliato')
    expect(await screen.findByRole('alert')).toHaveTextContent('Prenotazione non trovata')
  })
})

describe('area del cliente', () => {
  it('mette le prossime davanti e distingue le altre', async () => {
    loginAsAnna()
    vi.spyOn(api.customer, 'reservations').mockResolvedValue([
      reservation({ id: 1, status: 'EXPIRED', can_cancel: false, restaurant_name: 'Vecchio' }),
      reservation({ id: 2, status: 'CONFIRMED', restaurant_name: 'Da Gino' }),
    ])
    vi.spyOn(api.customer, 'cancelReservation').mockResolvedValue(reservation({ id: 2 }))
    renderApp('/customer/reservations')
    const next = await screen.findByRole('region', { name: 'Prossime' })
    expect(within(next).getByText('Confermata')).toBeInTheDocument()
    const others = screen.getByRole('region', { name: 'Passate e annullate' })
    expect(within(others).getByText('Scaduta senza risposta')).toBeInTheDocument()
    await userEvent.click(within(next).getByRole('button', { name: 'Annulla la prenotazione' }))
    await userEvent.click(screen.getByRole('button', { name: 'Sì, annulla' }))
    expect(api.customer.cancelReservation).toHaveBeenCalledWith(2)
  })

  it('annullo arrivato tardi: il motivo resta anche se la scheda si sposta', async () => {
    loginAsAnna()
    vi.spyOn(api.customer, 'reservations').mockResolvedValue([reservation()])
    vi.spyOn(api.customer, 'cancelReservation').mockRejectedValue(
      new ApiError(409, 'Questa prenotazione è già stata rifiutata'),
    )
    renderApp('/customer/reservations')
    await userEvent.click(await screen.findByRole('button', { name: 'Annulla la prenotazione' }))
    vi.mocked(api.customer.reservations).mockResolvedValue([reservation({ status: 'REJECTED', can_cancel: false })])
    await userEvent.click(screen.getByRole('button', { name: 'Sì, annulla' }))
    expect(await screen.findByText('Rifiutata dal ristorante')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('già stata rifiutata')
  })

  it('stato vuoto', async () => {
    loginAsAnna()
    vi.spyOn(api.customer, 'reservations').mockResolvedValue([])
    renderApp('/customer/reservations')
    expect(await screen.findByText(/Nessuna prenotazione/)).toBeInTheDocument()
  })
})
