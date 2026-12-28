import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminApp from '../admin/AdminApp'
import { ApiError, type ReservationSettings, type StaffReservation } from '../api/client'
import { AuthContext } from '../staff/auth'
import WaiterApp from '../waiter/WaiterApp'

const mocks = vi.hoisted(() => ({
  reservations: {
    summary: vi.fn(),
    list: vi.fn(),
    confirm: vi.fn(),
    reject: vi.fn(),
    revoke: vi.fn(),
    settings: vi.fn(),
    saveSettings: vi.fn(),
  },
  tables: { list: vi.fn() },
  sessions: { listOpen: vi.fn() },
}))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return { ...original, api: { ...original.api, staff: { ...original.api.staff, ...mocks } } }
})

const booking = (over: Partial<StaffReservation> = {}): StaffReservation => ({
  id: 1,
  people: 4,
  date: '2027-01-05',
  time: '20:30',
  status: 'PENDING',
  name: 'Anna Russo',
  email: 'anna@example.com',
  phone: '+39 333 1234567',
  note: null,
  note_removed: false,
  reason: null,
  created_at: '2027-01-04T09:00:00Z',
  open: true,
  ...over,
})

const SETTINGS: ReservationSettings = {
  max_people: 20,
  min_notice_hours: 2,
  max_advance_days: 60,
  windows: [{ weekday: 0, first_time: '19:00', last_time: '22:00' }],
}

function renderAt(path: string, role: 'ADMIN' | 'WAITER') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const auth = {
    session: { token: 't', role, username: 'gino' },
    notice: null,
    login: vi.fn(),
    changePassword: vi.fn(),
    logout: vi.fn(),
  }
  return render(
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/ristorante/:slug/admin/*" element={<AdminApp />} />
            <Route path="/ristorante/:slug/waiter/*" element={<WaiterApp />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}
const ADMIN = '/ristorante/da-gino/admin/reservations'
const WAITER = '/ristorante/da-gino/waiter/reservations'

beforeEach(() => {
  vi.clearAllMocks()
  mocks.reservations.summary.mockResolvedValue({ enabled: true, visible: true, pending: 1 })
  mocks.reservations.list.mockResolvedValue([booking()])
  mocks.reservations.settings.mockResolvedValue(SETTINGS)
  mocks.tables.list.mockResolvedValue([])
  mocks.sessions.listOpen.mockResolvedValue([])
})

describe('navigazione', () => {
  it.each([
    ['ADMIN', '/ristorante/da-gino/admin/tables', ADMIN],
    ['WAITER', '/ristorante/da-gino/waiter', WAITER],
  ] as const)('%s vede quante ne restano da confermare', async (role, path, target) => {
    renderAt(path, role)
    const link = await screen.findByRole('link', { name: 'Prenotazioni, 1 da confermare' })
    expect(link).toHaveAttribute('href', target)
  })

  it('senza modulo la voce non c’è e la sala resta com’era', async () => {
    mocks.reservations.summary.mockResolvedValue({ enabled: false, visible: false, pending: 0 })
    renderAt('/ristorante/da-gino/waiter', 'WAITER')
    expect(await screen.findByText(/Nessun tavolo/)).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Sezioni' })).toBeNull()
  })
})

describe('elenco', () => {
  it('separa quelle da confermare e somma le persone confermate del giorno', async () => {
    mocks.reservations.list.mockResolvedValue([
      booking({ id: 1, note: 'Allergia alle noci' }),
      booking({ id: 2, status: 'CONFIRMED', name: 'Bruno', people: 2 }),
      booking({ id: 3, status: 'CONFIRMED', name: 'Carla', people: 3 }),
      booking({ id: 4, status: 'CANCELLED', name: null, email: null, phone: null }),
    ])
    renderAt(WAITER, 'WAITER')
    const pending = await screen.findByRole('region', { name: /Da confermare/ })
    expect(within(pending).getByText('Con nota')).toBeInTheDocument()
    expect(within(pending).getByText('Allergia alle noci')).toBeInTheDocument()
    expect(within(pending).getByRole('link', { name: '+39 333 1234567' })).toHaveAttribute('href', 'tel:+393331234567')
    expect(screen.getByText('2 confermate, 5 persone')).toBeInTheDocument()
    expect(screen.getByText('Cliente eliminato')).toBeInTheDocument()
    expect(screen.getByText('Annullata dal cliente')).toBeInTheDocument()
  })

  it('il cameriere conferma con un tocco', async () => {
    mocks.reservations.confirm.mockResolvedValue(booking({ status: 'CONFIRMED' }))
    renderAt(WAITER, 'WAITER')
    const button = await screen.findByRole('button', { name: 'Conferma' })
    mocks.reservations.list.mockResolvedValue([booking({ status: 'CONFIRMED' })])
    await userEvent.click(button)
    expect(mocks.reservations.confirm).toHaveBeenCalledWith(1)
    expect(await screen.findByRole('button', { name: 'Disdici' })).toBeInTheDocument()
    const status = screen.getByText('Prenotazione di Anna Russo confermata.')
    expect(status.closest('[role=status]')).not.toBeNull()
    expect(document.activeElement).toContainElement(status) // il focus non torna a inizio pagina
  })

  it('il rifiuto chiede conferma e manda il messaggio', async () => {
    mocks.reservations.reject.mockResolvedValue(booking({ status: 'REJECTED' }))
    renderAt(ADMIN, 'ADMIN')
    await userEvent.click(await screen.findByRole('button', { name: 'Rifiuta' }))
    const dialog = screen.getByRole('alertdialog')
    const message = within(dialog).getByLabelText(/Messaggio per il cliente/)
    expect(message).toHaveFocus()
    await userEvent.type(message, 'Siamo al completo')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Rifiuta' }))
    expect(mocks.reservations.reject).toHaveBeenCalledWith(1, 'Siamo al completo')
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  })

  it('se il cliente ha annullato nel frattempo lo dice, anche se la riga si sposta', async () => {
    mocks.reservations.confirm.mockRejectedValue(new ApiError(409, 'Il cliente ha annullato questa prenotazione'))
    renderAt(WAITER, 'WAITER')
    const button = await screen.findByRole('button', { name: 'Conferma' })
    mocks.reservations.list.mockResolvedValue([booking({ status: 'CANCELLED' })])
    await userEvent.click(button)
    expect(await screen.findByText('Annullata dal cliente')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Anna Russo: Il cliente ha annullato')
  })

  it('un rifiuto arrivato tardi resta spiegato nella finestra', async () => {
    mocks.reservations.reject.mockRejectedValue(new ApiError(409, 'Questa prenotazione è già confermata'))
    renderAt(WAITER, 'WAITER')
    await userEvent.click(await screen.findByRole('button', { name: 'Rifiuta' }))
    mocks.reservations.list.mockResolvedValue([booking({ status: 'CONFIRMED' })])
    const dialog = screen.getByRole('alertdialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Rifiuta' }))
    expect(await screen.findByText('Confermata')).toBeInTheDocument()
    expect(within(screen.getByRole('alertdialog')).getByRole('alert')).toHaveTextContent('già confermata')
  })

  it('scadute e nota rimossa: nessuna azione', async () => {
    mocks.reservations.list.mockResolvedValue([booking({ status: 'EXPIRED', open: false, note_removed: true })])
    renderAt(WAITER, 'WAITER')
    expect(await screen.findByText('Scaduta')).toBeInTheDocument()
    expect(screen.getByText('Nota rimossa dal cliente.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Conferma|Rifiuta|Disdici/ })).toBeNull()
  })

  it('le regole le apre solo il ristoratore; a modulo spento si spiega', async () => {
    const { unmount } = renderAt(ADMIN, 'ADMIN')
    expect(await screen.findByRole('link', { name: 'Orari e limiti' })).toHaveAttribute('href', `${ADMIN}/settings`)
    unmount()
    mocks.reservations.settings.mockResolvedValue({ ...SETTINGS, windows: [] })
    const waiter = renderAt(WAITER, 'WAITER')
    expect(await screen.findByText(/Li imposta il ristoratore/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Orari e limiti' })).toBeNull()
    waiter.unmount()
    mocks.reservations.summary.mockResolvedValue({ enabled: false, visible: true, pending: 1 })
    renderAt(ADMIN, 'ADMIN')
    expect(await screen.findByText(/Il modulo è spento/)).toBeInTheDocument()
  })
})

describe('orari e limiti', () => {
  it('copia una fascia su tutti i giorni e salva', async () => {
    mocks.reservations.saveSettings.mockImplementation(async (data: ReservationSettings) => data)
    renderAt(`${ADMIN}/settings`, 'ADMIN')
    const monday = await screen.findByRole('group', { name: 'Lunedì' })
    await userEvent.selectOptions(within(monday).getByLabelText('Lunedì, fascia 1: ultimo orario'), '22:30')
    await userEvent.click(within(monday).getByRole('button', { name: /Copia su tutti i giorni/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Togli la fascia 1 di domenica' }))
    const people = screen.getByLabelText('Persone al massimo')
    await userEvent.clear(people)
    await userEvent.type(people, '8')
    await userEvent.click(screen.getByRole('button', { name: 'Salva' }))
    expect(await screen.findByText('Salvato')).toBeInTheDocument()
    expect(mocks.reservations.saveSettings.mock.calls[0][0]).toEqual({
      max_people: 8,
      min_notice_hours: 2,
      max_advance_days: 60,
      windows: [0, 1, 2, 3, 4, 5].map((weekday) => ({ weekday, first_time: '19:00', last_time: '22:30' })),
    })
  })

  it('non parte dai valori in cache: aspetta quelli attuali', async () => {
    renderAt(ADMIN, 'ADMIN')
    const link = await screen.findByRole('link', { name: 'Orari e limiti' })
    mocks.reservations.settings.mockResolvedValue({ ...SETTINGS, max_people: 12 })
    await userEvent.click(link)
    expect(await screen.findByLabelText('Persone al massimo')).toHaveValue(12)
  })

  it('mostra l’errore del server', async () => {
    mocks.reservations.saveSettings.mockRejectedValue(
      new ApiError(422, 'Due fasce dello stesso giorno si sovrappongono'),
    )
    renderAt(`${ADMIN}/settings`, 'ADMIN')
    await userEvent.click(await screen.findByRole('button', { name: 'Salva' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('si sovrappongono')
  })
})
