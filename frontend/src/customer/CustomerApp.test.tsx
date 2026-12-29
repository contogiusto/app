import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AccountProvider } from '../account/AccountProvider'
import { ApiError, type PublicSession, type PublicTable } from '../api/client'
import { CustomerApp } from './CustomerApp'

const mocks = vi.hoisted(() => ({
  view: vi.fn(),
  quote: vi.fn(),
  pay: vi.fn(),
}))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return { ...original, api: { ...original.api, table: mocks } }
})

const session = (over: Partial<PublicSession> = {}): PublicSession => ({
  id: 7,
  status: 'OPEN',
  coperti: 4,
  payment_mode: null,
  parts: 4,
  people_paid: 0,
  people_left: 4,
  romana_locked: false,
  initial_total: '40.00',
  extras_total: '0.00',
  extras_remaining: '0.00',
  total: '40.00',
  paid_total: '0.00',
  remaining: '40.00',
  next_share: '10.00',
  items: [
    {
      id: 1,
      name: 'Margherita',
      category: 'Pizze',
      quantity: 2,
      unit_price: '8.00',
      line_total: '16.00',
      paid_quantity: 1,
      extra: false,
    },
    {
      id: 2,
      name: 'Birra',
      category: 'Bevande',
      quantity: 3,
      unit_price: '8.00',
      line_total: '24.00',
      paid_quantity: 0,
      extra: false,
    },
  ],
  payments: [],
  ...over,
})

const view = (s: PublicSession | null): PublicTable => ({
  restaurant_name: 'Trattoria del Borgo',
  table_number: 5,
  session: s,
})

/** Mostra dove porta il link di accesso (la home vera la costruisce un'altra parte dell'app). */
function Home() {
  const { pathname, search } = useLocation()
  return <p data-testid="home">{pathname + search}</p>
}

/** L'indirizzo corrente, per verificare i reindirizzamenti. */
function Where() {
  const { pathname, search } = useLocation()
  return <output data-testid="where">{pathname + search}</output>
}

function renderAt(path = '/table/5?token=tok') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <AccountProvider>
        <MemoryRouter initialEntries={[path]}>
          <Where />
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/customer/history" element={<p>Pagina storico</p>} />
            <Route path="/table/:tableId" element={<CustomerApp />} />
            <Route path="/ristorante/:slug/tavolo/:tableId" element={<CustomerApp />} />
          </Routes>
        </MemoryRouter>
      </AccountProvider>
    </QueryClientProvider>,
  )
}

async function asGuest(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Continua come ospite' }))
}

async function enterAs(user: ReturnType<typeof userEvent.setup>, first = 'Anna', last = 'Russo') {
  if (!screen.queryByLabelText('Nome')) await asGuest(user)
  await user.type(await screen.findByLabelText('Nome'), first)
  await user.type(screen.getByLabelText('Cognome'), last)
  await user.click(screen.getByRole('button', { name: /Entra al tavolo/ }))
}

/** Alla romana: conferma l'avviso (se c'è) e prosegue con la quota calcolata dal server. */
async function confirmRomana(user: ReturnType<typeof userEvent.setup>) {
  const check = await screen.findByRole('checkbox', { name: /Ho capito/ })
  await user.click(check)
  const next = screen.getByRole('button', { name: /Continua/ })
  await waitFor(() => expect(next).toBeEnabled())
  await user.click(next)
}

/** Il testo dell'avviso della romana (il numero di parti è in grassetto, in un elemento a parte). */
const warningText = () => screen.getByText(/Da ora tutto il tavolo paga in/).closest('p')?.textContent ?? ''

/** Quote dal "server": 10,00 a quota, salvo indicazioni diverse. */
const quoteMock = async (_t: number, _k: string, _m: string, parts?: number, shares = 1) => ({
  amount: (10 * shares).toFixed(2),
  parts: parts ?? 4,
  people_left: parts ?? 4,
  shares,
})

beforeEach(() => {
  localStorage.clear()
  Object.values(mocks).forEach((m) => m.mockReset())
  mocks.quote.mockImplementation(quoteMock)
})

describe('indirizzo del ristorante', () => {
  it('un QR vecchio porta al tavolo dentro il suo ristorante', async () => {
    mocks.view.mockResolvedValue({ ...view(session()), restaurant_slug: 'da-gino' })
    renderAt('/table/5?token=tok')
    await waitFor(() =>
      expect(screen.getByTestId('where')).toHaveTextContent('/ristorante/da-gino/tavolo/5?token=tok'),
    )
    expect(await screen.findByRole('button', { name: 'Continua come ospite' })).toBeInTheDocument()
  })

  it('uno slug sbagliato nell’indirizzo non mostra i dati di un altro locale: si va a quello giusto', async () => {
    mocks.view.mockResolvedValue({ ...view(session()), restaurant_slug: 'da-gino' })
    renderAt('/ristorante/da-lia/tavolo/5?token=tok')
    await waitFor(() =>
      expect(screen.getByTestId('where')).toHaveTextContent('/ristorante/da-gino/tavolo/5?token=tok'),
    )
    expect(await screen.findByRole('button', { name: 'Continua come ospite' })).toBeInTheDocument()
  })

  it('con lo slug giusto resta dov’è', async () => {
    mocks.view.mockResolvedValue({ ...view(session()), restaurant_slug: 'da-gino' })
    renderAt('/ristorante/da-gino/tavolo/5?token=tok')
    expect(await screen.findByRole('button', { name: 'Continua come ospite' })).toBeInTheDocument()
    expect(screen.getByTestId('where')).toHaveTextContent('/ristorante/da-gino/tavolo/5?token=tok')
  })
})

describe('accesso al tavolo', () => {
  it('senza token chiede di scansionare di nuovo il QR', async () => {
    renderAt('/table/5')
    expect(await screen.findByText('QR non valido')).toBeInTheDocument()
    expect(mocks.view).not.toHaveBeenCalled()
  })

  it('con token sbagliato dice che il tavolo non è stato trovato', async () => {
    mocks.view.mockRejectedValue(new ApiError(404, 'Tavolo non trovato'))
    renderAt()
    expect(await screen.findByText('Tavolo non trovato')).toBeInTheDocument()
  })

  it('senza sessione aperta invita a chiamare il cameriere', async () => {
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    expect(await screen.findByText('Tavolo libero')).toBeInTheDocument()
  })

  it('un errore di rete lo segnala senza perdere la pagina', async () => {
    mocks.view.mockRejectedValue(new ApiError(0, 'Connessione assente: riprova tra poco'))
    renderAt()
    expect(await screen.findByText('Connessione assente: riprova tra poco')).toBeInTheDocument()
  })

  it('il token del QR viene passato all’API e ricordato', async () => {
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    await screen.findByText('Tavolo libero')
    expect(mocks.view).toHaveBeenCalledWith(5, 'tok', expect.anything())
    expect(localStorage.length).toBeGreaterThan(0)
  })
})

describe('primo cliente', () => {
  it('inserisce il nome e vede subito la sua quota, senza scegliere una modalità', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    renderAt()

    await asGuest(user)
    expect(await screen.findByText(/Benvenuto/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Entra al tavolo/ })).toBeDisabled()
    await enterAs(user)

    expect(await screen.findByText('La tua quota')).toBeInTheDocument()
    expect(screen.queryByText('Come dividiamo?')).not.toBeInTheDocument()
    expect(screen.getByText(/10,00/)).toBeInTheDocument()
    expect(screen.getByText(/diviso in 4 parti/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Paga la tua quota/ })).toBeEnabled()
    expect(screen.getByRole('button', { name: /Dividi per un altro numero/ })).toBeEnabled()
    expect(screen.getByRole('button', { name: /Scegli i tuoi piatti/ })).toBeEnabled()
  })

  it('ricorda il nome al ricaricamento', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    const first = renderAt()
    await enterAs(user)
    await screen.findByText('La tua quota')
    first.unmount()

    renderAt()
    expect(await screen.findByText('La tua quota')).toBeInTheDocument()
    expect(screen.queryByLabelText('Nome')).not.toBeInTheDocument()
  })
})

describe('pagamento alla romana', () => {
  const romana = () => session()

  it('alla cassa: invia il nome completo e mostra la conferma', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(romana()))
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '10.00', method: 'CASH', status: 'CASH' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await confirmRomana(user)
    expect(await screen.findByText('Come paghi?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Pago alla cassa/ }))

    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'CASH',
      customer_nickname: 'Anna Russo',
      mode: 'ROMANA',
      shares: 1,
      expected_amount: '10.00',
    })
    expect(await screen.findByText('Pagherai alla cassa')).toBeInTheDocument()
  })

  it('online: nessun campo carta, avviso di pagamento simulato', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(romana()))
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '10.00', method: 'ONLINE', status: 'COMPLETED' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await confirmRomana(user)
    expect(screen.getByText(/Pagamento simulato/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Paga online/ }))

    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'ONLINE',
      customer_nickname: 'Anna Russo',
      mode: 'ROMANA',
      shares: 1,
      expected_amount: '10.00',
    })
    expect(screen.queryByLabelText(/Numero carta/)).not.toBeInTheDocument()
    expect(await screen.findByText('Quota saldata online')).toBeInTheDocument()
  })

  it('senza ordini non si può ancora pagare', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(session({ next_share: null, total: '0.00', initial_total: '0.00', items: [] })),
    )
    renderAt()
    await enterAs(user)
    expect(await screen.findByText(/Ancora nessun ordine/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Paga la tua quota/ })).not.toBeInTheDocument()
  })

  it('se la cifra è cambiata il server rifiuta e il messaggio lo dice', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(romana()))
    mocks.pay.mockRejectedValue(new ApiError(409, 'Il conto è cambiato: ora paghi 12.50'))
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await confirmRomana(user)
    await user.click(screen.getByRole('button', { name: /Pago alla cassa/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('ora paghi 12.50')
  })

  it('un errore del pagamento viene mostrato e si può riprovare', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(romana()))
    mocks.pay.mockRejectedValue(new ApiError(409, 'Tutte le quote sono già state pagate'))
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await confirmRomana(user)
    await user.click(screen.getByRole('button', { name: /Pago alla cassa/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Tutte le quote sono già state pagate')
    expect(screen.getByRole('button', { name: /Pago alla cassa/ })).toBeEnabled()
  })
})

describe('pagamento del proprio conto', () => {
  const own = () => session()

  it('mostra solo le quantità ancora libere e calcola il totale', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(own()))
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    // Margherita: 2 ordinate, 1 già pagata da altri → ne resta 1.
    expect(screen.getByText(/1 disp\./)).toBeInTheDocument()
    expect(screen.getByText(/3 disp\./)).toBeInTheDocument()

    const continua = screen.getByRole('button', { name: /Continua/ })
    expect(continua).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Aggiungi Margherita' }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    expect(screen.getByText(/24,00/)).toBeInTheDocument() // 3 × 8,00
    expect(continua).toBeEnabled()
  })

  it('invia le voci scelte con le quantità', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(own()))
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '16.00', method: 'CASH', status: 'CASH' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Margherita' }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Pago alla cassa/ }))

    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'CASH',
      customer_nickname: 'Anna Russo',
      mode: 'OWN',
      expected_amount: '16.00',
      items: [
        { order_item_id: 1, quantity: 1 },
        { order_item_id: 2, quantity: 1 },
      ],
    })
  })
})

describe('dividi per X', () => {
  it('chiede la quota al server, la mostra e paga con le parti scelte', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session({ coperti: 10, parts: 10, people_left: 10 })))
    mocks.quote.mockImplementation(
      async (_t: number, _k: string, _m: string, parts: number, shares: number) => ({
        amount: parts === 2 ? '20.00' : '8.00',
        parts,
        people_left: parts,
        shares,
      }),
    )
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '20.00', method: 'CASH', status: 'CASH' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Dividi per un altro numero/ }))
    expect(await screen.findByText('Dividi per…')).toBeInTheDocument()
    // si parte dalle parti attuali del conto (10) e si scende a 2
    for (let i = 0; i < 8; i++) {
      await user.click(screen.getByRole('button', { name: 'Togli parti' }))
    }
    await waitFor(() => expect(screen.getByText(/20,00/)).toBeInTheDocument())
    expect(mocks.quote).toHaveBeenLastCalledWith(5, 'tok', 'SPLIT', 2, 1, expect.anything())

    // dividi per X paga alla romana: senza conferma dell'avviso non si prosegue
    expect(screen.getByRole('button', { name: /Continua/ })).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /Ho capito/ }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Pago alla cassa/ }))
    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'CASH',
      customer_nickname: 'Anna Russo',
      mode: 'SPLIT',
      shares: 1,
      expected_amount: '20.00',
      split_count: 2,
    })
  })

  it('non si scende sotto le persone che hanno già pagato', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session({ parts: 4, people_paid: 3, people_left: 1 })))
    mocks.quote.mockResolvedValue({ amount: '10.00', parts: 4, people_left: 1 })
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Dividi per un altro numero/ }))
    expect(await screen.findByText(/Hanno già pagato 3 persone/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Togli parti' })).toBeDisabled()
  })

  it('l’avviso dice che le parti sono definitive e non si va oltre i coperti (0008)', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session({ coperti: 4, parts: 4 })))
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Dividi per un altro numero/ }))

    expect(await screen.findByText('Scelta definitiva')).toBeInTheDocument()
    expect(warningText()).toMatch(/paga in 4 parti uguali e il numero non si cambia più/)
    expect(screen.queryByText(/userà le stesse parti/)).not.toBeInTheDocument()
    // si parte dai coperti: «+» è fermo, si può solo scendere
    expect(screen.getByRole('button', { name: 'Aggiungi parti' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Togli parti' }))
    expect(warningText()).toMatch(/paga in 3 parti uguali/)
    expect(screen.getByRole('button', { name: 'Aggiungi parti' })).toBeEnabled()
  })

  it('niente «Dividi per» se hanno già pagato tante persone quanti i coperti (0008)', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(session({ coperti: 2, parts: 4, people_paid: 2, people_left: 2, paid_total: '20.00', remaining: '20.00' })),
    )
    renderAt()
    await enterAs(user)
    expect(await screen.findByRole('button', { name: /Paga la tua quota/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Dividi per un altro numero/ })).not.toBeInTheDocument()
  })
})

describe('proprio conto oltre il residuo', () => {
  it('avvisa e blocca il pagamento se i piatti superano quanto resta', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session({ remaining: '10.00', paid_total: '30.00' })))
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    expect(screen.getByRole('alert')).toHaveTextContent(/ha ancora .*10,00.* da pagare/)
    expect(screen.getByRole('button', { name: /Continua/ })).toBeDisabled()
  })
})

describe('tavolo saldato', () => {
  it('dopo il mio pagamento, se la sessione si chiude, mostra il saluto finale', async () => {
    const user = userEvent.setup()
    const aperta = view(session())
    mocks.view.mockResolvedValue(aperta)
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '10.00', method: 'ONLINE', status: 'COMPLETED' })
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))

    await confirmRomana(user)

    // Dal pagamento in poi il server risponde che non c'è più una sessione aperta (conto chiuso).
    mocks.view.mockResolvedValue(view(null))
    await user.click(screen.getByRole('button', { name: /Paga online/ }))

    await waitFor(() => expect(screen.getByText('Tavolo saldato')).toBeInTheDocument())
    expect(screen.getByText(/Online/)).toBeInTheDocument()
  })
})

describe('romana vincolante (intent 0007)', () => {
  it('prima della prima romana: avviso, e senza conferma non si prosegue', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    expect(await screen.findByText('Scelta definitiva')).toBeInTheDocument()
    expect(screen.getByText(/Da ora tutto il tavolo paga in parti uguali/)).toBeInTheDocument()
    expect(screen.getByText(/Chi vuole pagare solo i suoi piatti lo faccia prima di te/)).toBeInTheDocument()
    await screen.findByText(/10,00/)
    const next = screen.getByRole('button', { name: /Continua/ })
    expect(next).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /Ho capito/ }))
    expect(next).toBeEnabled()
    await user.click(next)
    expect(await screen.findByText('Come paghi?')).toBeInTheDocument()
  })

  it('tavolo già alla romana: niente piatti né altre parti, niente avviso', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(session({ romana_locked: true, people_paid: 1, people_left: 3, paid_total: '10.00', remaining: '30.00' })),
    )
    renderAt()
    await enterAs(user)

    expect(await screen.findByText(/Al tavolo si paga alla romana/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Scegli i tuoi piatti/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Dividi per un altro numero/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Paga la tua quota/ }))
    expect(await screen.findByText('Alla romana')).toBeInTheDocument()
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: /Continua/ })).toBeEnabled())
  })

  it('più quote: l’importo viene dal server e il pagamento manda le quote', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session({ romana_locked: true })))
    mocks.quote.mockImplementation(async (_t: number, _k: string, _m: string, _p: unknown, shares: number) => ({
      amount: shares === 2 ? '20.00' : '10.00',
      parts: 4,
      people_left: 4,
      shares,
    }))
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '20.00', method: 'CASH', status: 'CASH' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await user.click(await screen.findByRole('button', { name: 'Aggiungi quote' }))
    expect(await screen.findByText(/20,00/)).toBeInTheDocument()
    expect(screen.getByText(/per te e per un’altra persona/)).toBeInTheDocument()
    expect(mocks.quote).toHaveBeenLastCalledWith(5, 'tok', 'ROMANA', undefined, 2, expect.anything())
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Pago alla cassa/ }))
    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'CASH',
      customer_nickname: 'Anna Russo',
      mode: 'ROMANA',
      shares: 2,
      expected_amount: '20.00',
    })
  })

  it('non si pagano più quote delle persone che mancano', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(session({ romana_locked: true, people_paid: 2, people_left: 2, remaining: '20.00' })),
    )
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await user.click(await screen.findByRole('button', { name: 'Aggiungi quote' }))
    expect(screen.getByRole('button', { name: 'Aggiungi quote' })).toBeDisabled()
  })

  it('tavolo alla romana con una sola persona mancante: si va dritti al pagamento', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(session({ romana_locked: true, people_paid: 3, people_left: 1, next_share: '10.00' })),
    )
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    expect(await screen.findByText('Come paghi?')).toBeInTheDocument()
  })

  it('se intanto qualcuno paga alla romana, la scelta dei piatti si chiude con un avviso', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    expect(await screen.findByRole('button', { name: 'Aggiungi Birra' })).toBeInTheDocument()

    mocks.view.mockResolvedValue(view(session({ romana_locked: true, people_paid: 1, people_left: 3 })))
    expect(
      await screen.findByText(/Qualcuno ha appena pagato alla romana/, {}, { timeout: 5000 }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Scegli i tuoi piatti/ })).not.toBeInTheDocument()
  }, 10000)

  it('il rifiuto del server per i piatti dopo la romana viene mostrato', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    mocks.pay.mockRejectedValue(
      new ApiError(409, 'Al tavolo si paga alla romana: non si possono più pagare solo i propri piatti'),
    )
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    await user.click(screen.getByRole('button', { name: 'Aggiungi Birra' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Pago alla cassa/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Al tavolo si paga alla romana')
  })
})

describe('extra dopo il primo pagamento (0009)', () => {
  const caffe = {
    id: 3,
    name: 'Caffè',
    category: 'Caffetteria',
    quantity: 2,
    unit_price: '1.50',
    line_total: '3.00',
    paid_quantity: 0,
    extra: true,
  }
  const pagata = {
    customer_nickname: 'Luca Bianchi',
    amount: '10.00',
    method: 'ONLINE' as const,
    status: 'COMPLETED' as const,
    people: 1,
  }
  const conExtra = (over: Partial<PublicSession> = {}) =>
    session({
      romana_locked: true,
      people_paid: 1,
      people_left: 3,
      total: '43.00',
      paid_total: '10.00',
      remaining: '33.00',
      extras_total: '3.00',
      extras_remaining: '3.00',
      items: [...session().items, caffe],
      payments: [pagata],
      ...over,
    })

  it('gli extra stanno in una sezione a parte e la quota resta sul conto iniziale', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(conExtra()))
    renderAt()
    await enterAs(user)

    const extra = await screen.findByRole('list', { name: 'Extra' })
    expect(within(extra).getByText('Caffè')).toBeInTheDocument()
    const ordini = screen.getByRole('list', { name: 'Ordini al tavolo' })
    expect(within(ordini).queryByText('Caffè')).not.toBeInTheDocument()
    expect(screen.getByText(/Extra da pagare/).parentElement).toHaveTextContent('3,00')
    expect(screen.getByText(/diviso in 4 parti/).closest('p')).toHaveTextContent(/40,00/)
  })

  it('con la quota si aggiungono i propri extra e il totale li somma', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(conExtra()))
    mocks.pay.mockResolvedValue({ id: 1, session_id: 7, amount: '11.50', method: 'ONLINE', status: 'COMPLETED', people: 1 })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    await screen.findByText(/Aggiungi i tuoi extra/)
    await user.click(screen.getByRole('button', { name: 'Aggiungi Caffè' }))
    expect(screen.getByText(/Totale da pagare/).parentElement).toHaveTextContent('11,50')
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Paga online/ }))
    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'ONLINE',
      customer_nickname: 'Anna Russo',
      mode: 'ROMANA',
      shares: 1,
      expected_amount: '11.50',
      items: [{ order_item_id: 3, quantity: 1 }],
    })
  })

  it('l’ultima quota comprende gli extra rimasti: niente scelta', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(conExtra({ people_paid: 3, people_left: 1, next_share: '13.00' })))
    mocks.quote.mockResolvedValue({ amount: '13.00', parts: 4, people_left: 1, shares: 1, extras_amount: '3.00' })
    renderAt()
    await enterAs(user)

    await user.click(await screen.findByRole('button', { name: /Paga la tua quota/ }))
    expect(await screen.findByText(/Comprende gli extra non pagati/)).toHaveTextContent('3,00')
    expect(screen.queryByText(/Aggiungi i tuoi extra/)).not.toBeInTheDocument()
  })

  it('chi ha già pagato la quota paga i suoi extra a parte', async () => {
    const user = userEvent.setup()
    const mia = { ...pagata, customer_nickname: 'Anna Russo' }
    mocks.view.mockResolvedValue(view(conExtra({ payments: [pagata, mia], people_paid: 2, people_left: 2 })))
    mocks.pay.mockResolvedValue({ id: 2, session_id: 7, amount: '1.50', method: 'ONLINE', status: 'COMPLETED', people: 0 })
    renderAt()
    await enterAs(user)

    expect(await screen.findByText('Quota saldata online')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Paga i tuoi extra/ }))
    expect(await screen.findByText('I tuoi extra')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Aggiungi Caffè' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Paga online/ }))
    expect(mocks.pay).toHaveBeenCalledWith(5, 'tok', {
      method: 'ONLINE',
      customer_nickname: 'Anna Russo',
      mode: 'OWN',
      expected_amount: '1.50',
      items: [{ order_item_id: 3, quantity: 1 }],
    })
    // la quota resta quella pagata: gli extra non la sostituiscono
    expect((await screen.findByText(/Hai pagato/)).closest('p')).toHaveTextContent(/Hai pagato 10,00/)
  })

  it('chi paga anche gli extra compare una volta sola tra chi ha pagato', async () => {
    const user = userEvent.setup()
    const mia = { ...pagata, customer_nickname: 'Anna Russo' }
    const extraMiei = { ...mia, amount: '1.50', people: 0 }
    mocks.view.mockResolvedValue(
      view(conExtra({ payments: [pagata, mia, extraMiei], people_paid: 2, people_left: 2 })),
    )
    renderAt()
    await enterAs(user)
    expect(await screen.findByText(/Extra pagati/)).toBeInTheDocument()
    expect(screen.getAllByText('Anna', { exact: true })).toHaveLength(1)
  })

  it('conto iniziale pagato: restano gli extra, si pagano per piatto', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(
      view(conExtra({ romana_locked: false, next_share: null, paid_total: '40.00', remaining: '3.00' })),
    )
    renderAt()
    await enterAs(user)
    expect(await screen.findByText(/restano gli extra/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Paga i tuoi extra/ }))
    expect(await screen.findByText('I tuoi extra')).toBeInTheDocument()
  })
})

describe('cosa ho pagato (0012)', () => {
  const pizza = { name: 'Margherita', quantity: 1, unit_price: '8.00', extra: false }
  const caffe = { name: 'Caffè', quantity: 1, unit_price: '1.50', extra: true }
  const own = { id: 1, session_id: 7, amount: '8.00', mode: 'OWN', people: 1, items: [pizza] }
  const quota = { id: 1, session_id: 7, amount: '11.50', mode: 'ROMANA', people: 1, items: [caffe] }
  const righe = async (name: string) =>
    within(await screen.findByRole('list', { name })).getAllByRole('listitem').map((li) => li.textContent)

  /** Sceglie una Margherita e paga. */
  async function payOwn(user: ReturnType<typeof userEvent.setup>, method: RegExp) {
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Scegli i tuoi piatti/ }))
    await user.click(await screen.findByRole('button', { name: 'Aggiungi Margherita' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: method }))
  }
  const remember = (name: string, value: object) =>
    localStorage.setItem(`cg:5:${name}`, JSON.stringify({ sessionId: 7, paidAt: Date.now(), ...value }))

  it('i propri piatti: elenco dopo il pagamento e anche dopo un ricaricamento', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    mocks.pay.mockResolvedValue({ ...own, method: 'ONLINE', status: 'COMPLETED' })
    const { unmount } = renderAt()
    await payOwn(user, /Paga online/)
    expect(await screen.findByText('Hai pagato i tuoi piatti')).toBeInTheDocument()
    expect(screen.queryByText(/Quota saldata/)).not.toBeInTheDocument()
    expect(await righe('Piatti pagati')).toEqual([expect.stringMatching(/1× Margherita.*8,00/)])

    unmount()
    renderAt()
    expect(await righe('Piatti pagati')).toHaveLength(1)
  })

  it('alla cassa i piatti sono da saldare', async () => {
    const user = userEvent.setup()
    mocks.view.mockResolvedValue(view(session()))
    mocks.pay.mockResolvedValue({ ...own, method: 'CASH', status: 'CASH' })
    renderAt()
    await payOwn(user, /Pago alla cassa/)
    expect(await screen.findByText('Pagherai alla cassa')).toBeInTheDocument()
    expect(await righe('Piatti da saldare')).toHaveLength(1)
  })

  it('tavolo saldato: piatti ed extra pagati a parte', async () => {
    remember('payment', { ...own, method: 'ONLINE' })
    remember('extras', { items: [caffe] })
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    expect(await screen.findByText('Tavolo saldato')).toBeInTheDocument()
    expect(screen.queryByText(/La tua quota/)).not.toBeInTheDocument()
    expect(await righe('Piatti pagati')).toEqual([expect.stringMatching(/Margherita/)])
    expect(await righe('Extra pagati')).toEqual([expect.stringMatching(/Caffè.*1,50/)])
  })

  it('quota con extra: righe distinte', async () => {
    remember('payment', { ...quota, method: 'ONLINE' })
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    expect(await righe('Piatti pagati')).toEqual([
      expect.stringMatching(/Quota.*10,00/),
      expect.stringMatching(/1× Caffè \(extra\).*1,50/),
    ])
  })

  it('solo extra: li accumula e a tavolo chiuso c’è il riepilogo', async () => {
    const user = userEvent.setup()
    const voce = { ...session().items[0], id: 3, name: 'Caffè', quantity: 2, unit_price: '1.50', line_total: '3.00', paid_quantity: 0, extra: true }
    const aperta = session({ next_share: null, extras_total: '3.00', extras_remaining: '3.00', remaining: '3.00', items: [voce] })
    remember('extras', { items: [{ ...caffe, name: 'Amaro' }] })
    mocks.view.mockResolvedValue(view(aperta))
    mocks.pay.mockResolvedValue({ id: 2, session_id: 7, amount: '1.50', mode: 'OWN', method: 'ONLINE', status: 'COMPLETED', people: 0, items: [caffe] })
    renderAt()
    await enterAs(user)
    await user.click(await screen.findByRole('button', { name: /Paga i tuoi extra/ }))
    await user.click(await screen.findByRole('button', { name: 'Aggiungi Caffè' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    mocks.view.mockResolvedValue(view(null))
    await user.click(await screen.findByRole('button', { name: /Paga online/ }))
    expect(await screen.findByText('Tavolo saldato')).toBeInTheDocument()
    expect(await righe('Extra pagati')).toEqual([
      expect.stringMatching(/Amaro/),
      expect.stringMatching(/Caffè/),
    ])
  })

  it('il tavolo si chiude prima della risposta al pagamento: il riepilogo resta intero', async () => {
    const user = userEvent.setup()
    const voce = { ...session().items[0], id: 3, name: 'Caffè', quantity: 1, unit_price: '1.50', line_total: '1.50', paid_quantity: 0, extra: true }
    remember('payment', { ...own, method: 'ONLINE' })
    remember('identity', { name: 'Anna Russo' })
    remember('guest', {})
    mocks.view.mockResolvedValue(
      view(session({ next_share: null, extras_total: '1.50', extras_remaining: '1.50', remaining: '1.50', items: [voce] })),
    )
    let answer: (payment: object) => void = () => {}
    mocks.pay.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    renderAt()
    await user.click(await screen.findByRole('button', { name: /Paga i tuoi extra/ }))
    await user.click(await screen.findByRole('button', { name: 'Aggiungi Caffè' }))
    await user.click(screen.getByRole('button', { name: /Continua/ }))
    await user.click(await screen.findByRole('button', { name: /Paga online/ }))
    // L'aggiornamento automatico (3 s) vede il tavolo chiuso mentre il pagamento è in volo.
    mocks.view.mockResolvedValue(view(null))
    expect(await screen.findByText('Tavolo saldato', {}, { timeout: 6000 })).toBeInTheDocument()
    answer({ id: 2, session_id: 7, amount: '1.50', mode: 'OWN', method: 'ONLINE', status: 'COMPLETED', people: 0, items: [caffe] })
    expect(await righe('Extra pagati')).toEqual([expect.stringMatching(/Caffè/)])
    expect(await righe('Piatti pagati')).toEqual([expect.stringMatching(/Margherita/)])
  })

  it('al tavolo: quota ed extra insieme, extra a parte in un elenco proprio', async () => {
    remember('payment', { ...quota, method: 'ONLINE' })
    remember('extras', { items: [{ ...caffe, name: 'Amaro' }] })
    remember('identity', { name: 'Anna Russo' })
    const mio = { customer_nickname: 'Anna Russo', method: 'ONLINE' as const, status: 'COMPLETED' as const }
    mocks.view.mockResolvedValue(
      view(session({ payments: [{ ...mio, amount: '11.50', people: 1 }, { ...mio, amount: '1.50', people: 0 }] })),
    )
    renderAt()
    expect(await screen.findByText('Quota saldata online')).toBeInTheDocument()
    expect(await righe('Piatti pagati')).toEqual([
      expect.stringMatching(/Quota.*10,00/),
      expect.stringMatching(/1× Caffè \(extra\)/),
    ])
    expect(await righe('Extra pagati')).toEqual([expect.stringMatching(/1× Amaro.*1,50/)])
  })

  it('gli extra di una visita precedente non si mescolano', async () => {
    remember('payment', { ...own, method: 'ONLINE' })
    remember('extras', { items: [caffe], sessionId: 6, paidAt: Date.now() - 60_000 })
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    expect(await screen.findByText('Tavolo saldato')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Extra pagati' })).not.toBeInTheDocument()
  })

  it('un pagamento salvato prima di questa versione si mostra come prima', async () => {
    remember('payment', { amount: '10.00', method: 'ONLINE' })
    mocks.view.mockResolvedValue(view(null))
    renderAt()
    expect(await screen.findByText(/La tua quota/)).toHaveTextContent('10,00')
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })
})
