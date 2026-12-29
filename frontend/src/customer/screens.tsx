import { useQuery } from '@tanstack/react-query'
import { useState, type CSSProperties, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api, type PaidItem, type PublicSession, type PublicTable } from '../api/client'
import { loginUrl } from '../account/redirect'
import { paidItemsCents, parseMoney } from '../lib/money'
import { Icon, type IconName } from '../ui/Icon'
import { Body, Footer, Head, Screen } from '../ui/layout'
import { PaidItems } from '../ui/PaidItems'
import { CategoryDot, Initial, Money, Progress, Stepper } from '../ui/primitives'
import { extraItems, fullName, initialItems, remaining, tableProgress, type Selection } from './logic'
import type { MyPayment } from './storage'

type PayMethod = 'ONLINE' | 'CASH'

/** Il pagamento di questa persona; senza `mode` e `items` se il browser non ne ha il dettaglio. */
type Mine = Pick<MyPayment, 'amount' | 'method' | 'mode' | 'items'>

function ErrorNote({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p
      role="alert"
      style={{
        margin: '14px 0 0',
        padding: '10px 14px',
        borderRadius: 'var(--r-md)',
        background: 'var(--danger-tint)',
        color: 'var(--danger-deep)',
        fontSize: 13.5,
        fontWeight: 600,
      }}
    >
      {message}
    </p>
  )
}

// ============ SCELTA INIZIALE: ACCEDI, REGISTRATI, OSPITE ============

export function EntryChoice({
  restaurantName,
  tableNumber,
  onLogin,
  onRegister,
  onGuest,
}: {
  restaurantName: string
  tableNumber: number
  onLogin: () => void
  onRegister: () => void
  onGuest: () => void
}) {
  return (
    <Screen>
      <main style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '0 26px' }}>
        <div className="stagger">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 22 }}>
            <Icon name="pin" size={16} style={{ color: 'var(--accent)' }} />
            <span className="eyebrow">
              {restaurantName} · Tavolo {tableNumber}
            </span>
          </div>
          <h1 className="display" style={{ fontSize: 30, lineHeight: 1.15, marginBottom: 14 }}>
            Come vuoi entrare?
          </h1>
          <p style={{ color: 'var(--text-2)', fontSize: 15.5, lineHeight: 1.5, marginBottom: 28 }}>
            Puoi pagare anche da ospite, senza account. Se accedi o ti registri ritrovi i tuoi
            pagamenti nello storico.
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <button type="button" className="btn btn--block btn--lg" onClick={onLogin}>
              Accedi <Icon name="arrow" size={18} />
            </button>
            <button type="button" className="btn btn--block btn--lg btn--ghost" onClick={onRegister}>
              Registrati
            </button>
            <button
              type="button"
              className="btn btn--block btn--lg btn--ghost"
              onClick={onGuest}
            >
              Continua come ospite
            </button>
          </div>
        </div>
      </main>
    </Screen>
  )
}

/** Discreta, sopra il contenuto: chi sta pagando e come cambiare. */
export function AccountNote({ name, onLogout }: { name: string; onLogout: () => void }) {
  return (
    <p
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: '4px 10px',
        margin: '0 0 12px',
        fontSize: 13,
        color: 'var(--text-3)',
      }}
    >
      <span>
        Stai pagando come <b style={{ color: 'var(--text-2)' }}>{name}</b>.
      </span>
      <button
        type="button"
        onClick={onLogout}
        style={{
          border: 'none',
          background: 'transparent',
          padding: 0,
          font: 'inherit',
          fontWeight: 600,
          color: 'var(--accent)',
          textDecoration: 'underline',
          cursor: 'pointer',
        }}
      >
        Non sei tu? Esci
      </button>
    </p>
  )
}

/** Dopo il pagamento: chi è collegato sa dove ritrovarlo, l'ospite riceve un invito discreto. */
export function PostPaymentNote({ signedIn, tone = 'olive' }: { signedIn: boolean; tone?: 'olive' | 'plain' }) {
  const color = tone === 'olive' ? 'var(--ok-deep)' : 'var(--text-2)'
  const link = { color: 'inherit', fontWeight: 700 } as const
  return (
    <p style={{ fontSize: 13, color, marginTop: 10, lineHeight: 1.45 }}>
      {signedIn ? (
        <>
          Il pagamento è nel tuo storico.{' '}
          <Link to="/customer/history" style={link}>
            Vai allo storico
          </Link>
        </>
      ) : (
        <>
          Vuoi ritrovare questo pagamento?{' '}
          <Link to={loginUrl('/customer/home', 'register')} style={link}>
            Crea un account
          </Link>
        </>
      )}
    </p>
  )
}

// ============ BENVENUTO ============

export function Welcome({
  restaurantName,
  tableNumber,
  onJoin,
}: {
  restaurantName: string
  tableNumber: number
  onJoin: (name: string) => void
}) {
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  return (
    <Screen>
      <main style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '0 26px' }}>
        <div className="stagger">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 22 }}>
            <Icon name="pin" size={16} style={{ color: 'var(--accent)' }} />
            <span className="eyebrow">{restaurantName}</span>
          </div>
          <h1 className="display" style={{ fontSize: 32, lineHeight: 1.15, marginBottom: 14 }}>
            Benvenuto
            <br />
            al Tavolo {tableNumber}.
          </h1>
          <p style={{ color: 'var(--text-2)', fontSize: 16, lineHeight: 1.45, marginBottom: 30 }}>
            Hai scansionato il QR del tavolo. Inserisci il tuo nome per vedere gli ordini e pagare
            la tua parte.
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <label className="field-label" htmlFor="first">
                Nome
              </label>
              <input
                id="first"
                className="field"
                autoComplete="given-name"
                placeholder="Es. Anna"
                value={first}
                onChange={(e) => setFirst(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="last">
                Cognome
              </label>
              <input
                id="last"
                className="field"
                autoComplete="family-name"
                placeholder="Es. Russo"
                value={last}
                onChange={(e) => setLast(e.target.value)}
              />
            </div>
          </div>
        </div>
      </main>
      <Footer>
        <button
          type="button"
          className="btn btn--block btn--lg"
          disabled={!first.trim() || !last.trim()}
          onClick={() => onJoin(fullName(first, last))}
        >
          Entra al tavolo <Icon name="arrow" size={18} />
        </button>
      </Footer>
    </Screen>
  )
}

// ============ TAVOLO (schermata principale) ============

export function Hub({
  table,
  session,
  me,
  mine,
  account,
  notice,
  canSplit = true,
  myExtrasCents = 0,
  myExtras = [],
  onLogout,
  onPay,
  onChooseSplit,
  onChooseOwn,
  onPayExtras,
}: {
  table: PublicTable
  session: PublicSession
  me: string
  mine: Mine | null
  /** C'è un account collegato (il nome è quello dell'account). */
  account: boolean
  /** Avviso da mostrare sopra la quota (es. il tavolo è appena passato alla romana). */
  notice?: string | null
  /** Esiste un numero valido per «dividi per» (più di chi ha pagato, al massimo i coperti). */
  canSplit?: boolean
  /** Extra già pagati da questa persona (pagamenti a parte, ADR 0005). */
  myExtrasCents?: number
  /** Il loro dettaglio, se questo browser li ha pagati. */
  myExtras?: PaidItem[]
  onLogout: () => void
  onPay: () => void
  onChooseSplit: () => void
  onChooseOwn: () => void
  /** Pagare solo gli extra, piatto per piatto. */
  onPayExtras?: () => void
}) {
  const progress = tableProgress(session)
  const total = parseMoney(session.total)
  const initialTotal = parseMoney(session.initial_total)
  const extrasLeft = parseMoney(session.extras_remaining)
  const share = session.next_share === null ? null : parseMoney(session.next_share)
  const hasFreeItems = session.items.some((item) => remaining(item) > 0)
  const ordered = initialItems(session.items)
  const extras = extraItems(session.items)
  const dishes = ordered.reduce((sum, item) => sum + item.quantity, 0)
  // Chi ha pagato una quota: i pagamenti di soli extra (0 persone) hanno la loro sezione.
  const payers = session.payments.filter((payment) => payment.people > 0)
  const payExtras = extrasLeft > 0 && onPayExtras && (
    <button type="button" className="btn btn--ghost btn--block" onClick={onPayExtras}>
      <Icon name="receipt" size={18} /> Paga i tuoi extra
    </button>
  )

  // Il totale viene dal server; il dettaglio c'è solo se questo browser ha pagato tutti gli extra.
  const extrasPaid = myExtrasCents > 0 && (
    <div style={{ color: 'var(--ok-deep)', marginTop: 8 }}>
      <p style={{ fontSize: 13.5 }}>
        Extra pagati: <Money cents={myExtrasCents} />
      </p>
      {paidItemsCents(myExtras) === myExtrasCents && (
        <PaidItems items={myExtras} label="Extra pagati" tagExtras={false} />
      )}
    </div>
  )

  const paidLabel = (
    <>
      <Money cents={parseMoney(session.paid_total)} /> di <Money cents={total} />
    </>
  )
  const left = session.people_left

  return (
    <Screen>
      <Head
        title={`Tavolo ${table.table_number}`}
        sub={
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
            <span className="live-dot" /> Aggiornamenti automatici
          </span>
        }
        right={<Initial name={me} size={38} />}
      />
      <Body>
        {account && <AccountNote name={me} onLogout={onLogout} />}
        {notice && <WarnNote role="status">{notice}</WarnNote>}
        <section className="card pop" style={{ padding: 18, marginBottom: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 10 }}>
            <span className="eyebrow">Pagamento del tavolo</span>
            <span className="chip chip--ok" style={{ fontSize: 11 }}>
              {Math.round(progress * 100)}%
            </span>
          </div>
          <Progress value={progress} label="Avanzamento del pagamento del tavolo" />
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 10, fontSize: 13 }}>
            <span style={{ color: 'var(--text-2)' }}>{paidLabel}</span>
            <span style={{ color: 'var(--text-3)' }}>
              {left === 1 ? 'Manca 1 persona' : `Mancano ${left} persone`}
            </span>
          </div>
          {payers.length > 0 && (
            <ul style={{ display: 'flex', gap: 8, marginTop: 16, flexWrap: 'wrap', listStyle: 'none', padding: 0, marginBottom: 0 }}>
              {payers.map((payment, index) => (
                <li
                  key={`${payment.customer_nickname}-${index}`}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 7,
                    padding: '5px 11px 5px 5px',
                    background: 'var(--surface-2)',
                    border: '1px solid var(--border)',
                    borderRadius: 99,
                  }}
                >
                  <Initial name={payment.customer_nickname} size={24} />
                  <span style={{ fontSize: 12.5, fontWeight: 600 }}>{payment.customer_nickname.split(' ')[0]}</span>
                  <Icon
                    name={payment.status === 'COMPLETED' ? 'check' : 'clock'}
                    size={13}
                    style={{ color: payment.status === 'COMPLETED' ? 'var(--ok)' : 'var(--warn)' }}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>

        {mine ? (
          <section
            className="card pop"
            style={{ padding: 20, marginBottom: 16, background: 'var(--ok-tint)', border: '1.5px solid var(--ok-border)' }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
              <div
                style={{
                  width: 30,
                  height: 30,
                  borderRadius: '50%',
                  background: 'var(--ok)',
                  color: 'var(--on-accent)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Icon name="check" size={18} stroke={2.4} />
              </div>
              <h3 style={{ fontSize: 17, color: 'var(--ok-deep)' }}>
                {mine.method === 'CASH'
                  ? 'Pagherai alla cassa'
                  : mine.mode === 'OWN'
                    ? 'Hai pagato i tuoi piatti'
                    : 'Quota saldata online'}
              </h3>
            </div>
            <p style={{ fontSize: 13.5, color: 'var(--ok-deep)' }}>
              {mine.method === 'ONLINE' ? (
                <>
                  {mine.mode === 'OWN' ? 'Totale' : 'Hai pagato'} <Money cents={parseMoney(mine.amount)} />.
                  Grazie!
                </>
              ) : (
                <>
                  <Money cents={parseMoney(mine.amount)} /> da saldare alla cassa. Il cameriere
                  confermerà l’incasso.
                </>
              )}
            </p>
            {mine.items && mine.items.length > 0 && (
              <div style={{ color: 'var(--ok-deep)', marginTop: 8 }}>
                <PaidItems items={mine.items} payment={mine} label={mine.method === 'CASH' ? 'Piatti da saldare' : undefined} />
              </div>
            )}
            {extrasPaid}
            {payExtras && <div style={{ marginTop: 12 }}>{payExtras}</div>}
            <PostPaymentNote signedIn={account} />
          </section>
        ) : (
          <section
            className="card card--hero pop"
            style={{ padding: 22, marginBottom: 16 }}
          >
            <span className="eyebrow">La tua quota</span>
            <div className="display tnum" style={{ fontSize: 48, lineHeight: 1.1, margin: '8px 0 6px' }}>
              {share !== null ? <Money cents={share} animate /> : <span style={{ fontSize: 18 }}>—</span>}
            </div>
            <QuotaAction
              total={initialTotal}
              extras={payExtras || null}
              parts={session.parts}
              locked={session.romana_locked}
              canSplit={canSplit}
              canPayShare={share !== null}
              hasFreeItems={hasFreeItems}
              onPay={onPay}
              onChooseSplit={onChooseSplit}
              onChooseOwn={onChooseOwn}
            />
            {extrasPaid}
          </section>
        )}

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '4px 2px 10px' }}>
          <h2 className="eyebrow">Ordini al tavolo</h2>
          <span style={{ fontSize: 12.5, color: 'var(--text-3)' }} className="tnum">
            {dishes} piatti · <Money cents={initialTotal} />
          </span>
        </div>
        <ul aria-label="Ordini al tavolo" className="card" style={{ overflow: 'hidden', listStyle: 'none', padding: 0, margin: 0 }}>
          {ordered.map((item, index) => (
            <li
              key={item.id}
              className="pop"
              style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 16px', borderTop: index ? '1px solid var(--border)' : 'none' }}
            >
              <span className="tnum" style={{ fontWeight: 700, fontSize: 14, color: 'var(--accent)', minWidth: 22 }}>
                {item.quantity}×
              </span>
              <CategoryDot category={item.category} />
              <span style={{ flex: 1, fontSize: 14.5 }}>{item.name}</span>
              <Money cents={parseMoney(item.line_total)} style={{ fontSize: 13.5, color: 'var(--text-2)' }} />
            </li>
          ))}
        </ul>
        {extras.length > 0 && <ExtrasCard items={extras} leftCents={extrasLeft} />}
        <div style={{ height: 8 }} />
      </Body>
    </Screen>
  )
}

function QuotaAction({
  total,
  extras,
  parts,
  locked,
  canSplit,
  canPayShare,
  hasFreeItems,
  onPay,
  onChooseSplit,
  onChooseOwn,
}: {
  total: number
  /** Pulsante «Paga i tuoi extra», se ci sono extra da pagare. */
  extras: ReactNode
  parts: number
  /** Qualcuno ha già pagato alla romana: si paga solo così (lo impone anche il server). */
  locked: boolean
  canSplit: boolean
  canPayShare: boolean
  hasFreeItems: boolean
  onPay: () => void
  onChooseSplit: () => void
  onChooseOwn: () => void
}): ReactNode {
  const note = (text: ReactNode) => (
    <p style={{ fontSize: 13, color: 'var(--text-2)', marginBottom: 18 }}>{text}</p>
  )

  if (total === 0) {
    return note('Ancora nessun ordine: il conto comparirà quando il cameriere inserirà i piatti.')
  }
  if (!canPayShare) {
    if (!extras) return note('Il conto è già coperto.')
    return (
      <>
        {note('Il conto iniziale è pagato: restano gli extra, da pagare per piatto.')}
        {extras}
      </>
    )
  }
  return (
    <>
      {note(
        locked ? (
          <>
            Al tavolo si paga alla romana: totale <Money cents={total} /> diviso in {parts} parti
          </>
        ) : (
          <>
            Totale <Money cents={total} /> diviso in {parts} parti
          </>
        ),
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <button type="button" className="btn btn--block btn--lg" onClick={onPay}>
          Paga la tua quota <Icon name="arrow" size={18} />
        </button>
        {!locked && canSplit && (
          <button type="button" className="btn btn--ghost btn--block" onClick={onChooseSplit}>
            <Icon name="split" size={18} /> Dividi per un altro numero
          </button>
        )}
        {!locked && hasFreeItems && (
          <button type="button" className="btn btn--ghost btn--block" onClick={onChooseOwn}>
            <Icon name="receipt" size={18} /> Scegli i tuoi piatti
          </button>
        )}
      </div>
    </>
  )
}

// ============ ALLA ROMANA: AVVISO E PIÙ QUOTE ============

/** Riquadro di avviso (tinta "warn" del tema). */
function WarnNote({ children, role }: { children: ReactNode; role?: 'status' }) {
  return (
    <div
      role={role}
      className="pop"
      style={{
        padding: '12px 14px',
        marginBottom: 14,
        borderRadius: 'var(--r-md)',
        background: 'var(--warn-tint)',
        color: 'var(--warn-deep)',
        fontSize: 13.5,
        lineHeight: 1.45,
      }}
    >
      {children}
    </div>
  )
}

/**
 * Prima del primo pagamento alla romana: la scelta vale per tutto il tavolo e non si cambia.
 * Con `parts` (dividi per) dice anche il numero di parti, che resta quello.
 */
function RomanaWarning({
  parts,
  confirmed,
  onChange,
}: {
  parts?: number
  confirmed: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <WarnNote>
      <p style={{ fontWeight: 700, marginBottom: 4 }}>Scelta definitiva</p>
      <p style={{ marginBottom: 10 }}>
        {parts === undefined ? (
          'Da ora tutto il tavolo paga in parti uguali.'
        ) : (
          <>
            Da ora tutto il tavolo paga in <strong className="tnum">{parts} parti</strong> uguali e il
            numero non si cambia più.
          </>
        )}{' '}
        Chi vuole pagare solo i suoi piatti lo faccia prima di te.
      </p>
      <label style={{ display: 'flex', gap: 10, alignItems: 'center', fontWeight: 600, minHeight: 44, cursor: 'pointer' }}>
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => onChange(e.target.checked)}
          style={{ width: 20, height: 20, accentColor: 'var(--accent)', flexShrink: 0 }}
        />
        Ho capito
      </label>
    </WarnNote>
  )
}

/** Quante quote paga questa persona (per sé e per altri), da 1 alle persone che mancano. */
function SharesRow({ shares, max, onChange }: { shares: number; max: number; onChange: (value: number) => void }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 14 }}>
      <span className="eyebrow">Quote</span>
      <Stepper label="quote" value={shares} min={1} max={max} onChange={onChange} />
    </div>
  )
}

const sharesText = (shares: number) =>
  shares === 1
    ? 'Paghi la tua quota.'
    : `Paghi ${shares} quote: per te e per ${shares === 2 ? 'un’altra persona' : `altre ${shares - 1} persone`}.`

/** Gli extra che chi paga la quota può aggiungere (ADR 0005). */
export type ExtrasAddOn = {
  /** Extra con qualcosa ancora da pagare. */
  items: PublicSession['items']
  selection: Selection
  /** Totale degli extra scelti, in centesimi. */
  cents: number
  onChange: (itemId: number, quantity: number) => void
}

const NO_EXTRAS: ExtrasAddOn = { items: [], selection: {}, cents: 0, onChange: () => {} }

/**
 * Sotto la quota: con l'ultima quota la nota sugli extra rimasti (compresi nella cifra del
 * server), altrimenti la scelta dei propri extra. Dice quanto aggiungere alla quota.
 */
function extrasAddOn(addOn: ExtrasAddOn, quoteExtras: string | undefined) {
  const included = quoteExtras ? parseMoney(quoteExtras) : 0
  const added = included > 0 ? 0 : addOn.cents
  const node =
    included > 0 ? (
      <p className="pop" style={{ fontSize: 13.5, color: 'var(--text-2)', margin: '14px 2px 0' }}>
        Comprende gli extra non pagati: <Money cents={included} />
      </p>
    ) : addOn.items.length > 0 ? (
      <section style={{ marginTop: 18 }}>
        <h2 className="eyebrow" style={{ margin: '0 2px 10px' }}>
          Aggiungi i tuoi extra
        </h2>
        <ItemPicker items={addOn.items} selection={addOn.selection} onChange={addOn.onChange} />
      </section>
    ) : null
  return { added, node }
}

function TotalRow({ cents }: { cents: number }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12, fontSize: 15 }}>
      <span style={{ color: 'var(--text-2)' }}>Totale da pagare</span>
      <Money cents={cents} style={{ fontWeight: 700, fontSize: 18 }} />
    </div>
  )
}

export function RomanaSelect({
  tableId,
  token,
  peopleLeft,
  locked,
  extras = NO_EXTRAS,
  onBack,
  onContinue,
}: {
  tableId: number
  token: string
  /** Persone che mancano: il massimo di quote pagabili insieme. */
  peopleLeft: number
  /** Il tavolo è già alla romana: niente avviso. */
  locked: boolean
  extras?: ExtrasAddOn
  onBack: () => void
  /** `withExtras`: il totale comprende gli extra scelti (da mandare come voci). */
  onContinue: (shares: number, cents: number, withExtras: boolean) => void
}) {
  const [shares, setShares] = useState(1)
  const [confirmed, setConfirmed] = useState(locked)
  const wanted = Math.min(shares, peopleLeft)
  const quote = useQuery({
    queryKey: ['quote', tableId, 'ROMANA', wanted],
    queryFn: ({ signal }) => api.table.quote(tableId, token, 'ROMANA', undefined, wanted, signal),
    placeholderData: (previous) => previous,
    retry: false,
  })
  const amount = quote.data?.shares === wanted ? parseMoney(quote.data.amount) : null
  const addOn = extrasAddOn(extras, quote.data?.extras_amount)
  const ready = amount !== null && (locked || confirmed)
  return (
    <Screen>
      <Head title="Alla romana" sub="Il conto diviso in parti uguali." onBack={onBack} />
      <Body>
        {!locked && <RomanaWarning confirmed={confirmed} onChange={setConfirmed} />}
        <section className="card card--hero pop" style={{ padding: 22, overflow: 'clip' }}>
          <span className="eyebrow">{wanted === 1 ? 'La tua quota' : `${wanted} quote`}</span>
          <div className="display tnum" style={{ fontSize: 48, lineHeight: 1.1, margin: '8px 0 6px' }}>
            {amount === null ? <span style={{ fontSize: 18 }}>—</span> : <Money cents={amount} />}
          </div>
          <p style={{ fontSize: 13, color: 'var(--text-2)' }}>{sharesText(wanted)}</p>
          {peopleLeft > 1 && <SharesRow shares={wanted} max={peopleLeft} onChange={setShares} />}
          <ErrorNote message={quote.error ? quote.error.message : null} />
        </section>
        {addOn.node}
      </Body>
      <Footer>
        {amount !== null && addOn.added > 0 && <TotalRow cents={amount + addOn.added} />}
        <button
          type="button"
          className="btn btn--block btn--lg"
          disabled={!ready}
          onClick={() => ready && amount !== null && onContinue(wanted, amount + addOn.added, addOn.added > 0)}
        >
          Continua <Icon name="arrow" size={18} />
        </button>
      </Footer>
    </Screen>
  )
}

// ============ DIVIDI PER X ============

export function SplitSelect({
  tableId,
  token,
  peoplePaid,
  initialParts,
  maxParts,
  extras = NO_EXTRAS,
  onBack,
  onContinue,
}: {
  tableId: number
  token: string
  /** Persone che hanno già pagato: le parti devono essere di più. */
  peoplePaid: number
  initialParts: number
  /** I coperti: non si divide per un numero più alto (lo impone il server). */
  maxParts: number
  extras?: ExtrasAddOn
  onBack: () => void
  /** `withExtras`: il totale comprende gli extra scelti (da mandare come voci). */
  onContinue: (parts: number, shares: number, cents: number, withExtras: boolean) => void
}) {
  const [parts, setParts] = useState(initialParts)
  const [shares, setShares] = useState(1)
  const [confirmed, setConfirmed] = useState(false)
  // Con meno parti si possono pagare meno quote: il valore mostrato resta sempre valido.
  const maxShares = parts - peoplePaid
  const wanted = Math.min(shares, maxShares)
  // La quota la calcola il server: qui si chiede soltanto.
  const quote = useQuery({
    queryKey: ['quote', tableId, 'SPLIT', parts, wanted],
    queryFn: ({ signal }) => api.table.quote(tableId, token, 'SPLIT', parts, wanted, signal),
    placeholderData: (previous) => previous,
    retry: false,
  })
  const amount =
    quote.data?.parts === parts && quote.data.shares === wanted ? parseMoney(quote.data.amount) : null
  const addOn = extrasAddOn(extras, quote.data?.extras_amount)
  const ready = amount !== null && confirmed
  return (
    <Screen>
      <Head
        title="Dividi per…"
        sub="In quante parti dividere il conto? Anche se siete di più al tavolo."
        onBack={onBack}
      />
      <Body>
        <RomanaWarning parts={parts} confirmed={confirmed} onChange={setConfirmed} />
        {/* overflow: clip — con "hidden" il focus dei pulsanti può far scorrere la scheda di lato */}
        <section className="card card--hero pop" style={{ padding: 22, overflow: 'clip' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span className="eyebrow">Parti</span>
            <Stepper label="parti" value={parts} min={peoplePaid + 1} max={maxParts} onChange={setParts} />
          </div>
          <div className="display tnum" style={{ fontSize: 48, lineHeight: 1.1, margin: '18px 0 6px' }}>
            {amount === null ? <span style={{ fontSize: 18 }}>—</span> : <Money cents={amount} />}
          </div>
          <p style={{ fontSize: 13, color: 'var(--text-2)' }}>
            {peoplePaid > 0
              ? `Hanno già pagato ${peoplePaid} ${peoplePaid === 1 ? 'persona' : 'persone'}: questa è la tua parte del residuo.`
              : 'Questa è la tua parte del conto.'}{' '}
            {wanted > 1 && sharesText(wanted)}
          </p>
          {maxShares > 1 && <SharesRow shares={wanted} max={maxShares} onChange={setShares} />}
          <ErrorNote message={quote.error ? quote.error.message : null} />
        </section>
        {addOn.node}
      </Body>
      <Footer>
        {amount !== null && addOn.added > 0 && <TotalRow cents={amount + addOn.added} />}
        <button
          type="button"
          className="btn btn--block btn--lg"
          disabled={!ready}
          onClick={() =>
            ready && amount !== null && onContinue(parts, wanted, amount + addOn.added, addOn.added > 0)
          }
        >
          Continua <Icon name="arrow" size={18} />
        </button>
      </Footer>
    </Screen>
  )
}

// ============ PROPRIO CONTO: SCELTA DEI PIATTI ============

/** Le voci con qualcosa ancora da pagare, con la quantità scelta da questa persona. */
function ItemPicker({
  items,
  selection,
  onChange,
}: {
  items: PublicSession['items']
  selection: Selection
  onChange: (itemId: number, quantity: number) => void
}) {
  const free = items.filter((item) => remaining(item) > 0)
  return (
    <ul className="card" style={{ overflow: 'hidden', listStyle: 'none', padding: 0, margin: 0 }}>
      {free.map((item, index) => (
        <li
          key={item.id}
          style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 16px', borderTop: index ? '1px solid var(--border)' : 'none' }}
        >
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 14.5, fontWeight: 600 }}>{item.name}</div>
            <div style={{ fontSize: 12.5, color: 'var(--text-3)' }} className="tnum">
              <Money cents={parseMoney(item.unit_price)} /> · {remaining(item)} disp.
            </div>
          </div>
          <Stepper
            label={item.name}
            value={selection[item.id] ?? 0}
            min={0}
            max={remaining(item)}
            onChange={(value) => onChange(item.id, value)}
          />
        </li>
      ))}
    </ul>
  )
}

/** Gli extra del tavolo (ordinati dopo il primo pagamento): cosa c'è e quanto resta da pagare. */
function ExtrasCard({ items, leftCents }: { items: PublicSession['items']; leftCents: number }) {
  return (
    <section style={{ marginTop: 18 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '0 2px 10px' }}>
        <h2 className="eyebrow">Extra</h2>
        <span style={{ fontSize: 12.5, color: 'var(--text-3)' }}>Si pagano per piatto</span>
      </div>
      <div className="card" style={{ overflow: 'hidden' }}>
        <ul aria-label="Extra" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {items.map((item, index) => {
            const paid = item.paid_quantity
            return (
              <li
                key={item.id}
                className="pop"
                style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 16px', borderTop: index ? '1px solid var(--border)' : 'none' }}
              >
                <span className="tnum" style={{ fontWeight: 700, fontSize: 14, color: 'var(--accent)', minWidth: 22 }}>
                  {item.quantity}×
                </span>
                <CategoryDot category={item.category} />
                <span style={{ flex: 1, fontSize: 14.5 }}>
                  {item.name}
                  {paid > 0 && (
                    <span className="tnum" style={{ display: 'block', fontSize: 12, color: 'var(--ok-deep)' }}>
                      {paid === item.quantity ? 'Pagato' : `Pagati ${paid} di ${item.quantity}`}
                    </span>
                  )}
                </span>
                <Money cents={parseMoney(item.line_total)} style={{ fontSize: 13.5, color: 'var(--text-2)' }} />
              </li>
            )
          })}
        </ul>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            padding: '12px 16px',
            borderTop: '1px solid var(--border)',
            background: 'var(--surface-2)',
            fontSize: 14,
            fontWeight: 600,
          }}
        >
          <span>Extra da pagare</span>
          <Money cents={leftCents} />
        </div>
      </div>
    </section>
  )
}

export function OwnSelect({
  items,
  selection,
  totalCents,
  limitCents,
  title = 'I tuoi piatti',
  sub = 'Seleziona cosa hai consumato. Le quantità già coperte da altri sono escluse.',
  onChange,
  onBack,
  onContinue,
}: {
  items: PublicSession['items']
  selection: Selection
  totalCents: number
  /** Quanto resta da pagare al tavolo: oltre non si può selezionare. */
  limitCents: number
  title?: string
  sub?: string
  onChange: (itemId: number, quantity: number) => void
  onBack: () => void
  onContinue: () => void
}) {
  const over = totalCents > limitCents
  return (
    <Screen>
      <Head title={title} sub={sub} onBack={onBack} />
      <Body>
        <ItemPicker items={items} selection={selection} onChange={onChange} />
      </Body>
      <Footer>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12, fontSize: 15 }}>
          <span style={{ color: 'var(--text-2)' }}>Il tuo totale</span>
          <Money cents={totalCents} style={{ fontWeight: 700, fontSize: 18 }} />
        </div>
        {over && (
          <p role="alert" style={{ fontSize: 13, color: 'var(--danger-deep)', fontWeight: 600, marginBottom: 10 }}>
            Il conto ha ancora <Money cents={limitCents} /> da pagare: scegli meno piatti.
          </p>
        )}
        <button
          type="button"
          className="btn btn--block btn--lg"
          disabled={totalCents <= 0 || over}
          onClick={onContinue}
        >
          Continua <Icon name="arrow" size={18} />
        </button>
      </Footer>
    </Screen>
  )
}

// ============ METODO DI PAGAMENTO ============

function MethodCard({
  method,
  title,
  sub,
  icon,
  disabled,
  onClick,
}: {
  method: PayMethod
  title: string
  sub: string
  icon: IconName
  disabled: boolean
  onClick: () => void
}) {
  const online = method === 'ONLINE'
  return (
    <button
      type="button"
      className="card pressable"
      disabled={disabled}
      onClick={onClick}
      style={{ textAlign: 'left', padding: 18, display: 'flex', alignItems: 'center', gap: 14, cursor: 'pointer', background: 'var(--surface-2)' }}
    >
      <div
        style={{
          width: 48,
          height: 48,
          borderRadius: 14,
          background: online ? 'var(--accent-tint)' : 'var(--warn-tint)',
          color: online ? 'var(--accent-deep)' : 'var(--warn-deep)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Icon name={icon} size={24} />
      </div>
      <div style={{ flex: 1 }}>
        <h3 style={{ fontSize: 16.5 }}>{title}</h3>
        <p style={{ fontSize: 13, color: 'var(--text-3)' }}>{sub}</p>
      </div>
      <Icon name="arrow" size={18} style={{ color: 'var(--text-3)' }} />
    </button>
  )
}

export function Method({
  amountCents,
  what = 'La tua quota è',
  pending,
  error,
  onBack,
  onPay,
}: {
  amountCents: number
  /** Cosa si sta pagando, prima della cifra ("La tua quota è", "Da pagare"). */
  what?: string
  pending: boolean
  error: string | null
  onBack: () => void
  onPay: (method: PayMethod) => void
}) {
  return (
    <Screen>
      <Head title="Come paghi?" sub={<>{what} <Money cents={amountCents} /></>} onBack={onBack} />
      <Body>
        <div className="stagger" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <MethodCard method="ONLINE" title="Paga online" sub="Pagamento immediato" icon="card" disabled={pending} onClick={() => onPay('ONLINE')} />
          <MethodCard method="CASH" title="Pago alla cassa" sub="Lo confermerà il cameriere" icon="cash" disabled={pending} onClick={() => onPay('CASH')} />
        </div>
        <ErrorNote message={error} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'center', marginTop: 22, color: 'var(--text-3)', fontSize: 12 }}>
          <Icon name="lock" size={13} /> Pagamento simulato · nessun addebito reale
        </div>
      </Body>
    </Screen>
  )
}

// ============ ELABORAZIONE E TAVOLO SALDATO ============

export function Processing() {
  return (
    <Screen>
      <main
        role="status"
        style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 24 }}
      >
        <div
          style={{
            width: 64,
            height: 64,
            borderRadius: '50%',
            border: '3px solid var(--accent-tint)',
            borderTopColor: 'var(--accent)',
            animation: 'coin-spin .9s linear infinite',
          }}
        />
        <div style={{ textAlign: 'center' }}>
          <h2 className="display" style={{ fontSize: 20 }}>
            Elaborazione…
          </h2>
          <p style={{ color: 'var(--text-3)', fontSize: 14, marginTop: 4 }}>Stiamo confermando il pagamento</p>
        </div>
      </main>
    </Screen>
  )
}

const CONFETTI: [number, string][] = [
  [0, 'var(--accent)'], [40, 'var(--warn)'], [80, 'var(--ok)'], [120, 'var(--cat-3)'], [160, 'var(--cat-5)'],
  [200, 'var(--accent)'], [240, 'var(--warn)'], [280, 'var(--ok)'], [320, 'var(--cat-2)'],
]

export function Settled({
  restaurantName,
  mine,
  extras = [],
  signedIn,
}: {
  restaurantName: string
  /** Assente se questa persona ha pagato solo degli extra. */
  mine: Mine | null
  /** Extra pagati a parte. */
  extras?: PaidItem[]
  signedIn: boolean
}) {
  const mineItems = mine?.items ?? []
  const hasItems = mineItems.length > 0
  return (
    <Screen>
      <main
        // Con molti piatti l'elenco supera lo schermo: scorre qui (`safe`: senza tagliare la cima).
        style={{ flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'safe center', gap: 18, padding: '32px 30px', textAlign: 'center' }}
      >
        <div className="success-badge" aria-hidden="true">
          <span className="success-badge__ring" />
          {CONFETTI.map(([angle, color]) => (
            <span
              key={angle}
              className="success-badge__dot"
              style={{ '--a': `${angle}deg`, '--confetti': color } as CSSProperties}
            />
          ))}
          <div className="success-badge__disc">
            <svg className="success-badge__check" width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12.5l4.5 4.5L19 7.5" />
            </svg>
          </div>
        </div>
        <h1 className="display" style={{ fontSize: 28, lineHeight: 1.15 }}>
          Tavolo saldato
        </h1>
        <p style={{ color: 'var(--text-2)', fontSize: 15.5, lineHeight: 1.5 }}>
          Il conto è chiuso. Grazie per aver cenato da {restaurantName}!
        </p>
        {mine && (
          <div className="chip chip--ok" style={{ marginTop: 4 }}>
            {hasItems ? 'Hai pagato' : 'La tua quota'}: <Money cents={parseMoney(mine.amount)} /> ·{' '}
            {mine.method === 'ONLINE' ? 'Online' : 'Cassa'}
          </div>
        )}
        {mine && hasItems && (
          <div className="card" style={{ alignSelf: 'stretch', padding: '10px 16px' }}>
            <PaidItems items={mineItems} payment={mine} />
          </div>
        )}
        {extras.length > 0 && (
          <>
            <div className="chip chip--ok">
              Extra pagati: <Money cents={paidItemsCents(extras)} />
            </div>
            <div className="card" style={{ alignSelf: 'stretch', padding: '10px 16px' }}>
              <PaidItems items={extras} label="Extra pagati" tagExtras={false} />
            </div>
          </>
        )}
        <PostPaymentNote signedIn={signedIn} tone="plain" />
      </main>
    </Screen>
  )
}

