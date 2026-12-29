import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useAccount } from '../account/account'
import { loginUrl } from '../account/redirect'
import { ApiError, api, type PaymentIn } from '../api/client'
import { parseMoney } from '../lib/money'
import { CenterMessage } from '../ui/layout'
import './customer.css'
import {
  lastVisit,
  extraItems,
  fullName,
  myExtrasCents,
  ownTotalCents,
  remainingCents,
  splitRange,
  toDecimal,
  toPaymentItems,
  type PayMode,
  type Selection,
} from './logic'
import {
  EntryChoice,
  Hub,
  Method,
  OwnSelect,
  Processing,
  RomanaSelect,
  Settled,
  SplitSelect,
  Welcome,
} from './screens'
import {
  clearIdentity,
  loadGuest,
  loadIdentity,
  loadMyExtras,
  loadMyPayment,
  loadToken,
  saveGuest,
  saveIdentity,
  saveMyExtras,
  saveMyPayment,
  saveToken,
  type MyExtras,
  type MyPayment,
} from './storage'

type Step = 'choice' | 'welcome' | 'table' | 'romana' | 'own' | 'split' | 'extras' | 'method'

const POLL_MS = 3000

/** Con un 4xx il problema non passa da solo (token sbagliato…): inutile continuare a chiedere. */
const isClientError = (error: unknown) =>
  error instanceof ApiError && error.status >= 400 && error.status < 500

export function CustomerApp() {
  const { tableId: tableParam, slug: urlSlug } = useParams()
  const tableId = Number(tableParam)
  const [search] = useSearchParams()
  const urlToken = search.get('token')
  const token = urlToken ?? loadToken(tableId)
  const valid = Number.isInteger(tableId) && tableId > 0 && Boolean(token)

  useEffect(() => {
    if (urlToken && Number.isInteger(tableId)) saveToken(tableId, urlToken)
  }, [tableId, urlToken])

  const queryClient = useQueryClient()
  const queryKey = ['table', tableId, token]
  const view = useQuery({
    queryKey,
    queryFn: ({ signal }) => api.table.view(tableId, token as string, signal),
    enabled: valid,
    refetchInterval: (query) => (isClientError(query.state.error) ? false : POLL_MS),
  })

  const navigate = useNavigate()
  const { session: account, logout } = useAccount()
  // Il backend vuole un nome per il pagamento: per chi è collegato è quello dell'account.
  const accountName = account ? fullName(account.customer.first_name, account.customer.last_name) : null

  const [identity, setIdentity] = useState(() => loadIdentity(tableId))
  const [guest, setGuest] = useState(() => loadGuest(tableId))
  const [myPayment, setMyPayment] = useState<MyPayment | null>(() => loadMyPayment(tableId))
  const [myExtras, setMyExtras] = useState<MyExtras | null>(() => loadMyExtras(tableId))
  const [step, setStep] = useState<Step | null>(null)
  const [selection, setSelection] = useState<Selection>({})
  const [paying, setPaying] = useState<PaymentIn['method'] | null>(null)
  // Come sta pagando questa persona (default: la quota alla romana) e, alla romana o "dividi per",
  // le quote scelte con l'importo calcolato dal server.
  const [payMode, setPayMode] = useState<PayMode>('ROMANA')
  // `withExtras`: la cifra comprende gli extra scelti insieme alla quota (vanno mandati come voci).
  const [quota, setQuota] = useState<{
    parts?: number
    shares: number
    cents: number
    withExtras?: boolean
  } | null>(null)
  // Sta pagando solo degli extra (ADR 0005): permesso anche a tavolo alla romana.
  const [extrasOnly, setExtrasOnly] = useState(false)

  // Ricorda l'identità dell'account come si fa con "join": al ricaricamento è già a posto.
  const sessionId = view.data?.session?.id
  useEffect(() => {
    if (!accountName || sessionId === undefined) return
    saveIdentity(tableId, { sessionId, name: accountName, account: true })
  }, [tableId, sessionId, accountName])

  const pay = useMutation({
    mutationFn: (payment: PaymentIn) => api.table.pay(tableId, token as string, payment),
    onSuccess: (payment, request) => {
      // Dalla risposta, non dalla vista: il polling può aver già visto il tavolo chiuso.
      const sessionId = payment.session_id
      const items = payment.items ?? []
      // Un pagamento di soli extra (0 persone) non è la quota: il "mio pagamento" resta quello.
      if (payment.people === 0) {
        const before = myExtras?.sessionId === sessionId ? myExtras.items : []
        const record: MyExtras = { sessionId, items: [...before, ...items], paidAt: Date.now() }
        saveMyExtras(tableId, record)
        setMyExtras(record)
      } else {
        const record: MyPayment = {
          sessionId,
          amount: payment.amount,
          method: request.method,
          paidAt: Date.now(),
          mode: payment.mode,
          items,
        }
        saveMyPayment(tableId, record)
        setMyPayment(record)
      }
      setExtrasOnly(false)
      setSelection({})
      setPayMode('ROMANA')
      setQuota(null)
      setStep('table')
    },
    onSettled: () => {
      setPaying(null)
      void queryClient.invalidateQueries({ queryKey })
    },
  })

  if (!valid) {
    return (
      <Shell>
        <CenterMessage
          icon="qr"
          title="QR non valido"
          body="Scansiona di nuovo il QR del tavolo per entrare."
        />
      </Shell>
    )
  }
  if (view.isPending) {
    return (
      <Shell>
        <CenterMessage icon="clock" title="Caricamento…" role="status" />
      </Shell>
    )
  }
  if (!view.data) {
    const notFound = view.error instanceof ApiError && view.error.status === 404
    return (
      <Shell>
        <CenterMessage
          role="alert"
          icon="lock"
          title={notFound ? 'Tavolo non trovato' : 'Qualcosa non va'}
          body={
            notFound
              ? 'Il codice non è valido o è stato sostituito. Scansiona di nuovo il QR del tavolo.'
              : (view.error?.message ?? 'Riprova tra poco.')
          }
        />
      </Shell>
    )
  }

  const table = view.data
  const session = table.session

  // L'indirizzo giusto del tavolo è quello del suo ristorante: con un QR vecchio o uno slug
  // sbagliato si va lì, mai ai dati di un altro locale.
  const slug = table.restaurant_slug
  if (slug && slug !== urlSlug) {
    const query = `?token=${encodeURIComponent(token as string)}`
    return <Navigate to={`/ristorante/${slug}/tavolo/${tableId}${query}`} replace />
  }

  if (!session) {
    const visit = lastVisit(myPayment, myExtras)
    return (
      <Shell>
        {visit ? (
          <Settled
            restaurantName={table.restaurant_name}
            mine={visit.payment}
            extras={visit.extras}
            signedIn={account !== null}
          />
        ) : (
          <CenterMessage
            icon="table"
            title="Tavolo libero"
            body={`Il tavolo ${table.table_number} non ha una sessione aperta. Chiedi al cameriere di aprirne una.`}
          />
        )}
      </Shell>
    )
  }

  // L'identità vale solo per la sessione in cui è stata data: al tavolo successivo si riparte.
  // Un nome preso da un account vale solo finché l'account è collegato.
  const typedMe = identity?.sessionId === session.id && !identity.account ? identity.name : null
  const me = accountName ?? typedMe
  const chosenGuest = guest?.sessionId === session.id
  const mine =
    myPayment?.sessionId === session.id
      ? myPayment
      : (() => {
          const found = session.payments.find((p) => p.customer_nickname === me && p.people > 0)
          return found ? { amount: found.amount, method: found.method } : null
        })()

  // Se qualcuno paga alla romana mentre questa persona sceglie i piatti o le parti, quelle strade
  // si chiudono (il server le rifiuterebbe): si torna al tavolo con un avviso.
  const overtaken =
    session.romana_locked &&
    !pay.isPending &&
    (step === 'own' ||
      step === 'split' ||
      (step === 'method' && payMode !== 'ROMANA' && !extrasOnly))
  const notice = overtaken
    ? 'Qualcuno ha appena pagato alla romana: ora al tavolo si paga solo alla romana.'
    : null
  // «Dividi per» senza un numero valido (es. la cassa ha registrato tutti i coperti): si torna al tavolo.
  const split = splitRange(session)
  const current: Step = overtaken || (step === 'split' && split === null)
    ? 'table'
    : (step ?? (me ? 'table' : chosenGuest ? 'welcome' : 'choice'))
  const ownCents = ownTotalCents(session.items, selection)
  const amountCents =
    payMode === 'OWN'
      ? ownCents
      : quota
        ? quota.cents
        : session.next_share === null
          ? 0
          : parseMoney(session.next_share)

  const join = (name: string) => {
    const next = { sessionId: session.id, name }
    saveIdentity(tableId, next)
    setIdentity(next)
    setStep('table')
  }

  // Il percorso di ritorno è sempre quello completo del tavolo, token compreso.
  const tableQuery = `?token=${encodeURIComponent(token as string)}`
  const tablePath = slug
    ? `/ristorante/${slug}/tavolo/${tableId}${tableQuery}`
    : `/table/${tableId}${tableQuery}`
  const continueAsGuest = () => {
    const choice = { sessionId: session.id }
    saveGuest(tableId, choice)
    setGuest(choice)
  }
  const leaveAccount = () => {
    clearIdentity(tableId)
    setIdentity(null)
    setStep(null)
    logout()
  }

  const extrasLeft = parseMoney(session.extras_remaining) > 0
  const openExtras = extraItems(session.items, true)
  const pick = (id: number, quantity: number) => setSelection((prev) => ({ ...prev, [id]: quantity }))
  const extrasAddOn = { items: openExtras, selection, cents: ownCents, onChange: pick }
  /** Si comincia un pagamento: scelte precedenti azzerate. */
  const start = (mode: PayMode, onlyExtras = false) => {
    setPayMode(mode)
    setExtrasOnly(onlyExtras)
    setQuota(null)
    setSelection({})
    pay.reset()
  }

  const submit = (method: PaymentIn['method']) => {
    if (!me) return
    setPaying(method)
    // `expected_amount`: la cifra che la persona sta vedendo; se nel frattempo è cambiata il server rifiuta.
    pay.mutate({
      method,
      customer_nickname: me,
      mode: payMode,
      expected_amount: toDecimal(amountCents),
      ...(payMode === 'OWN' || quota?.withExtras ? { items: toPaymentItems(selection) } : {}),
      ...(payMode === 'OWN' ? {} : { shares: quota?.shares ?? 1 }),
      ...(payMode === 'SPLIT' && quota?.parts ? { split_count: quota.parts } : {}),
    })
  }

  const error = (mutation: { error: Error | null }) => mutation.error?.message ?? null

  return (
    <Shell>
      <div key={current} className="step">
      {current === 'choice' && (
        <EntryChoice
          restaurantName={table.restaurant_name}
          tableNumber={table.table_number}
          onLogin={() => navigate(loginUrl(tablePath, 'login'))}
          onRegister={() => navigate(loginUrl(tablePath, 'register'))}
          onGuest={continueAsGuest}
        />
      )}
      {current === 'welcome' && (
        <Welcome restaurantName={table.restaurant_name} tableNumber={table.table_number} onJoin={join} />
      )}
      {current === 'table' && me && (
        <Hub
          table={table}
          session={session}
          me={me}
          mine={mine}
          account={accountName !== null}
          notice={notice}
          canSplit={split !== null}
          onLogout={leaveAccount}
          myExtrasCents={myExtrasCents(session, me)}
          myExtras={myExtras?.sessionId === session.id ? myExtras.items : []}
          onPay={() => {
            start('ROMANA')
            // Tavolo già alla romana, una sola persona mancante e nessun extra da mostrare: niente
            // da scegliere né da confermare.
            const nothingToShow = session.romana_locked && session.people_left <= 1 && !extrasLeft
            setStep(nothingToShow ? 'method' : 'romana')
          }}
          onChooseSplit={() => {
            start('SPLIT')
            setStep('split')
          }}
          onChooseOwn={() => {
            start('OWN')
            setStep('own')
          }}
          onPayExtras={() => {
            start('OWN', true)
            setStep('extras')
          }}
        />
      )}
      {current === 'romana' && (
        <RomanaSelect
          tableId={tableId}
          token={token as string}
          peopleLeft={session.people_left}
          locked={session.romana_locked}
          extras={extrasAddOn}
          onBack={() => setStep('table')}
          onContinue={(shares, cents, withExtras) => {
            setQuota({ shares, cents, withExtras })
            setStep('method')
          }}
        />
      )}
      {current === 'own' && (
        <OwnSelect
          items={session.items}
          selection={selection}
          totalCents={ownCents}
          limitCents={remainingCents(session)}
          onChange={pick}
          onBack={() => setStep('table')}
          onContinue={() => setStep('method')}
        />
      )}
      {current === 'extras' && (
        <OwnSelect
          items={openExtras}
          selection={selection}
          totalCents={ownCents}
          limitCents={parseMoney(session.extras_remaining)}
          title="I tuoi extra"
          sub="Scegli gli extra che hai preso. Quelli già pagati da altri sono esclusi."
          onChange={pick}
          onBack={() => setStep('table')}
          onContinue={() => setStep('method')}
        />
      )}
      {current === 'split' && split && (
        <SplitSelect
          tableId={tableId}
          token={token as string}
          peoplePaid={session.people_paid}
          initialParts={split.initial}
          maxParts={split.max}
          extras={extrasAddOn}
          onBack={() => setStep('table')}
          onContinue={(parts, shares, cents, withExtras) => {
            setQuota({ parts, shares, cents, withExtras })
            setStep('method')
          }}
        />
      )}
      {current === 'method' &&
        (paying === 'ONLINE' && pay.isPending ? (
          <Processing />
        ) : (
          <Method
            amountCents={amountCents}
            what={extrasOnly ? 'Da pagare' : quota?.withExtras ? 'Quota ed extra:' : undefined}
            pending={pay.isPending}
            error={error(pay)}
            onBack={() => {
              pay.reset()
              setStep(
                extrasOnly
                  ? 'extras'
                  : payMode === 'OWN'
                    ? 'own'
                    : payMode === 'SPLIT'
                      ? 'split'
                      : quota
                        ? 'romana'
                        : 'table',
              )
            }}
            onPay={submit}
          />
        ))}
      </div>
    </Shell>
  )
}

/** Su telefono occupa tutto lo schermo; su schermi grandi diventa una colonna centrata. */
function Shell({ children }: { children: React.ReactNode }) {
  return <div className="customer-shell">{children}</div>
}
