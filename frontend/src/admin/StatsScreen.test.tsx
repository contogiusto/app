import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, type Stats } from '../api/client'
import { AuthContext } from '../staff/auth'
import AdminApp from './AdminApp'

const mocks = vi.hoisted(() => ({ stats: { get: vi.fn(), csv: vi.fn() } }))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return { ...original, api: { ...original.api, staff: { ...original.api.staff, ...mocks } } }
})

const periodo = (from: string, to: string, revenue = '0', payments = 0) => ({
  from_date: from,
  to_date: to,
  revenue,
  payments,
  pending_cash: '0',
  pending_cash_payments: 0,
})

function stats(over: Partial<Stats> = {}): Stats {
  return {
    period: periodo('2026-03-01', '2026-03-03', '150.00', 6),
    previous_period: periodo('2026-02-26', '2026-02-28', '100.00', 4),
    today: periodo('2026-03-15', '2026-03-15', '20.00', 1),
    month_to_date: periodo('2026-03-01', '2026-03-15', '300.00', 12),
    daily: [
      { date: '2026-03-01', revenue: '50.00', payments: 2, previous_revenue: '40.00' },
      { date: '2026-03-02', revenue: '0', payments: 0, previous_revenue: '60.00' },
      { date: '2026-03-03', revenue: '100.00', payments: 4, previous_revenue: '0' },
    ],
    hourly: Array.from({ length: 24 }, (_, hour) => ({
      hour,
      revenue: hour === 13 ? '60.00' : hour === 21 ? '90.00' : '0',
      payments: hour === 13 ? 2 : hour === 21 ? 4 : 0,
    })),
    tables: { served: 3, coperti: 8, revenue: '150.00', avg_per_table: '50.00', avg_per_coperto: '18.75' },
    dishes: [
      { name: 'Carbonara', category: 'Primi', quantity: 4, value: '44.00' },
      { name: 'Acqua', category: 'Bevande', quantity: 9, value: '18.00' },
    ],
    categories: [
      { name: 'Primi', category: null, quantity: 4, value: '44.00' },
      { name: 'Bevande', category: null, quantity: 9, value: '18.00' },
    ],
    modes: [{ mode: 'ROMANA', revenue: '150.00', payments: 6 }],
    methods: [{ method: 'ONLINE', revenue: '150.00', payments: 6 }],
    customers: {
      sufficient: true,
      account_payments: 5,
      account_revenue: '120.00',
      guest_payments: 1,
      guest_revenue: '30.00',
      customers: 5,
      new_customers: 3,
      returning_customers: 2,
      avg_visits: '1.4',
      avg_spend: '24.00',
      cities: [
        { name: 'Milano', customers: 5 },
      ],
    },
    ...over,
  }
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const auth = {
    session: { token: 't', role: 'ADMIN' as const, username: 'admin' },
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
            <Route path="/admin/*" element={<AdminApp />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.stats.get.mockResolvedValue(stats())
  URL.createObjectURL = vi.fn(() => 'blob:csv')
  URL.revokeObjectURL = vi.fn()
})

describe('statistiche', () => {
  it('si raggiunge dalla navigazione della gestione', async () => {
    const user = userEvent.setup()
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    expect(screen.getByRole('link', { name: /Statistiche/ })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { name: 'Statistiche', level: 2 })).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: /Menù/ }))
    expect(screen.getByRole('link', { name: /Statistiche/ })).not.toHaveAttribute('aria-current')
  })

  it('mostra le schede e chiede al server il periodo dell’indirizzo', async () => {
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    expect(await screen.findByText('Incassato nel periodo')).toBeInTheDocument()
    expect(mocks.stats.get).toHaveBeenCalledWith('2026-03-01', '2026-03-03')
    expect(screen.getByText('1 – 3 marzo 2026')).toBeInTheDocument()
    expect(screen.getByText('150,00 €', { selector: '.stats-tile-value' })).toBeInTheDocument()
    expect(screen.getByText(/\+50% sul periodo precedente/)).toBeInTheDocument()
    expect(screen.getByText('300,00 €')).toBeInTheDocument() // questo mese
  })

  it('le scorciatoie cambiano il periodo', async () => {
    const user = userEvent.setup()
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    await screen.findByText('Incassato nel periodo')
    await user.click(screen.getByRole('button', { name: 'Oggi' }))
    const [from, to] = mocks.stats.get.mock.lastCall as [string, string]
    expect(from).toBe(to)
    expect(screen.getByRole('button', { name: 'Oggi' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('l’intervallo a mano si valida prima di chiedere', async () => {
    const user = userEvent.setup()
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    await screen.findByText('Incassato nel periodo')
    const dal = screen.getByLabelText('Dal')
    await user.clear(dal)
    await user.type(dal, '2026-03-10')
    await user.click(screen.getByRole('button', { name: 'Mostra' }))
    expect(screen.getByRole('alert')).toHaveTextContent('La data finale viene prima di quella iniziale')
    expect(mocks.stats.get).toHaveBeenCalledTimes(1)
  })

  it('i grafici hanno un riassunto e la tabella dei valori', async () => {
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const andamento = await screen.findByRole('region', { name: 'Andamento' })
    expect(within(andamento).getByRole('img')).toHaveAccessibleName(/in totale 150,00\s€, contro 100,00\s€/)
    const tabella = within(andamento).getByRole('table', { name: 'Incassato per giorno' })
    expect(within(tabella).getAllByRole('row')).toHaveLength(4)
    expect(within(screen.getByRole('region', { name: 'Orari' })).getByRole('img')).toHaveAccessibleName(
      /picco è tra le 21 e le 22/,
    )
  })

  it('piatti per valore o per quantità', async () => {
    const user = userEvent.setup()
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const piatti = await screen.findByRole('list', { name: 'Piatti' })
    const nomi = () => within(piatti).getAllByRole('listitem').map((li) => li.textContent)
    expect(nomi()[0]).toMatch(/^Carbonara/)
    await user.click(screen.getByRole('button', { name: 'Per quantità' }))
    expect(nomi()[0]).toMatch(/^Acqua.*9 pz/)
  })

  it('clienti: aggregati e, sotto la soglia, solo i conteggi', async () => {
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const clienti = await screen.findByRole('region', { name: 'Clienti' })
    expect(within(clienti).getByText('3 nuovi · 2 di ritorno')).toBeInTheDocument()
    expect(within(clienti).getByRole('list', { name: 'Città dei clienti registrati' })).toHaveTextContent(
      'Milano',
    )
  })

  it('clienti sotto la soglia', async () => {
    mocks.stats.get.mockResolvedValue(
      stats({
        customers: {
          sufficient: false,
          account_payments: 2,
          account_revenue: '40.00',
          guest_payments: 4,
          guest_revenue: '110.00',
          cities: [],
        },
      }),
    )
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const clienti = await screen.findByRole('region', { name: 'Clienti' })
    expect(within(clienti).getByText(/Troppo pochi clienti registrati/)).toBeInTheDocument()
    expect(within(clienti).queryByText('Clienti registrati')).not.toBeInTheDocument()
  })

  it('periodo senza incassi', async () => {
    mocks.stats.get.mockResolvedValue(
      stats({
        period: periodo('2026-03-01', '2026-03-03'),
        tables: { served: 0, coperti: 0, revenue: '0', avg_per_table: null, avg_per_coperto: null },
      }),
    )
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    expect(await screen.findByText(/Nessun incasso in questo periodo/)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Andamento' })).not.toBeInTheDocument()
  })

  it('errore del server', async () => {
    mocks.stats.get.mockRejectedValue(new ApiError(500, 'Errore del server (500)'))
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    expect(await screen.findByRole('alert')).toHaveTextContent('Errore del server (500)')
  })

  it('scarica il CSV del periodo', async () => {
    const user = userEvent.setup()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    mocks.stats.csv.mockResolvedValue(new Blob(['a;b'], { type: 'text/csv' }))
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    await user.click(await screen.findByRole('button', { name: 'Scarica CSV' }))
    expect(mocks.stats.csv).toHaveBeenCalledWith('2026-03-01', '2026-03-03')
    expect(click).toHaveBeenCalled()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:csv')
    click.mockRestore()
  })
})

describe('statistiche: soglia dei clienti', () => {
  it('senza nuovi e di ritorno non mostra i numeri', async () => {
    const base = stats()
    mocks.stats.get.mockResolvedValue(
      stats({ customers: { ...base.customers, new_customers: null, returning_customers: null } }),
    )
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const clienti = await screen.findByRole('region', { name: 'Clienti' })
    expect(within(clienti).getByText('nuovi e di ritorno: troppo pochi per mostrarli')).toBeInTheDocument()
  })

  it('sotto la soglia nessun importo da account o da ospite', async () => {
    mocks.stats.get.mockResolvedValue(
      stats({ customers: { sufficient: false, account_payments: 1, guest_payments: 3, cities: [] } }),
    )
    renderAt('/admin/stats?dal=2026-03-01&al=2026-03-03')
    const clienti = await screen.findByRole('region', { name: 'Clienti' })
    expect(within(clienti).queryByText(/€/)).not.toBeInTheDocument()
  })
})
