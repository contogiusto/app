import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, api, type Stats } from '../api/client'
import { formatMoney, parseMoney } from '../lib/money'
import { paymentModeLabel } from '../lib/paymentMode'
import { ErrorNote, SectionHeader } from './parts'
import { BarList, ColumnChart } from './stats/charts'
import './stats/stats.css'
import {
  change,
  dateLabel,
  dayLabel,
  daysIn,
  periodLabel,
  presetOf,
  presetPeriod,
  readPeriod,
  validatePeriod,
  type Period,
  type Preset,
} from './stats/period'

const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Qualcosa è andato storto: riprova'

const count = (n: number) => n.toLocaleString('it-IT')

const PRESETS: { id: Preset; label: string }[] = [
  { id: 'today', label: 'Oggi' },
  { id: 'month', label: 'Questo mese' },
  { id: 'last-month', label: 'Mese scorso' },
]

const METHODS: Record<string, string> = { ONLINE: 'Online', CASH: 'Contanti' }

/** Pagina "Statistiche" del ristoratore (intent 0010): i numeri li calcola il server. */
export function StatsScreen() {
  const [params, setParams] = useSearchParams()
  const period = readPeriod(params)
  const stats = useQuery({
    queryKey: ['admin', 'stats', period.from, period.to],
    queryFn: () => api.staff.stats.get(period.from, period.to),
    placeholderData: keepPreviousData,
  })
  const choose = (next: Period) => setParams({ dal: next.from, al: next.to })

  return (
    <div className="stats" style={{ maxWidth: 1040, margin: '0 auto', padding: '10px 16px 40px' }}>
      <SectionHeader
        title="Statistiche"
        sub={periodLabel(period)}
        action={<DownloadCsv period={period} />}
      />
      <PeriodBar period={period} onChange={choose} />
      {stats.isPending && <Loading />}
      {stats.isError && !stats.data && <ErrorNote>{messageOf(stats.error)}</ErrorNote>}
      {stats.data && (
        <div aria-busy={stats.isFetching} style={{ opacity: stats.isPlaceholderData ? 0.6 : 1 }}>
          {stats.isError && <ErrorNote>{messageOf(stats.error)}</ErrorNote>}
          <Report data={stats.data} period={period} />
        </div>
      )}
    </div>
  )
}

function PeriodBar({ period, onChange }: { period: Period; onChange: (p: Period) => void }) {
  const current = presetOf(period)
  const [draft, setDraft] = useState(period)
  const [error, setError] = useState<string | null>(null)
  const [shownPeriod, setShownPeriod] = useState(period)
  // Quando il periodo cambia da fuori (scorciatoie, indirizzo) i campi lo seguono.
  if (shownPeriod.from !== period.from || shownPeriod.to !== period.to) {
    setShownPeriod(period)
    setDraft(period)
    setError(null)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const problem = validatePeriod(draft)
    setError(problem)
    if (problem === null) onChange(draft)
  }

  return (
    <div className="stats-periodbar">
      <div role="group" aria-label="Periodo" className="stats-presets">
        {PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            className="btn btn--ghost"
            aria-pressed={current === p.id}
            onClick={() => onChange(presetPeriod(p.id))}
          >
            {p.label}
          </button>
        ))}
      </div>
      <form className="stats-range" onSubmit={submit} noValidate>
        <label>
          <span className="field-label">Dal</span>
          <input
            type="date"
            className="field"
            value={draft.from}
            onChange={(e) => setDraft({ ...draft, from: e.target.value })}
          />
        </label>
        <label>
          <span className="field-label">Al</span>
          <input
            type="date"
            className="field"
            value={draft.to}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
          />
        </label>
        <button type="submit" className="btn btn--dark">
          Mostra
        </button>
      </form>
      {error && (
        <div style={{ flexBasis: '100%' }}>
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
    </div>
  )
}

function DownloadCsv({ period }: { period: Period }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function download() {
    setBusy(true)
    setError(null)
    try {
      const blob = await api.staff.stats.csv(period.from, period.to)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `statistiche-${period.from}-${period.to}.csv`
      document.body.append(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{ display: 'grid', gap: 8, justifyItems: 'end' }}>
      <button type="button" className="btn btn--ghost" onClick={download} disabled={busy}>
        {busy ? 'Preparo il file…' : 'Scarica CSV'}
      </button>
      {error && <ErrorNote>{error}</ErrorNote>}
    </div>
  )
}

function Loading() {
  return (
    <div role="status" aria-label="Caricamento delle statistiche" className="stats-tiles">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="skeleton" style={{ height: 104 }} />
      ))}
    </div>
  )
}

function Report({ data, period }: { data: Stats; period: Period }) {
  const revenue = parseMoney(data.period.revenue)
  const previous = parseMoney(data.previous_period.revenue)
  const delta = change(revenue, previous)
  const pending = parseMoney(data.period.pending_cash)
  const empty = data.period.payments === 0 && data.tables.served === 0 && pending === 0

  return (
    <>
      <div className="stats-tiles">
        <Tile label="Oggi" value={formatMoney(parseMoney(data.today.revenue))} note={`${count(data.today.payments)} pagamenti`} />
        <Tile
          label="Questo mese"
          value={formatMoney(parseMoney(data.month_to_date.revenue))}
          note={`dal 1° a oggi · ${count(data.month_to_date.payments)} pagamenti`}
        />
        <Tile
          label="Incassato nel periodo"
          value={formatMoney(revenue)}
          note={
            delta === null
              ? 'Nessun incasso nel periodo precedente'
              : `${delta > 0 ? '+' : delta < 0 ? '−' : ''}${Math.abs(delta)}% sul periodo precedente (${formatMoney(previous)})`
          }
          hero
        />
        <Tile
          label="Contanti da confermare"
          value={formatMoney(pending)}
          note={
            pending > 0
              ? `${count(data.period.pending_cash_payments)} pagamenti, non inclusi nell’incassato`
              : 'Nessuno nel periodo'
          }
          warn={pending > 0}
        />
      </div>

      {empty ? (
        <p className="stats-empty">
          Nessun incasso in questo periodo. Scegli un altro periodo o aspetta il prossimo servizio.
        </p>
      ) : (
        <>
          {daysIn(period) > 1 && (
            <Section title="Andamento" sub="Incassato per giorno, confrontato con il periodo precedente di pari durata">
              <ColumnChart
                summary={`Incassato per giorno dal ${dateLabel(period.from)} al ${dateLabel(period.to)}: in totale ${formatMoney(revenue)}, contro ${formatMoney(previous)} del periodo precedente.`}
                columns={data.daily.map((d) => ({
                  key: d.date,
                  label: dayLabel(d.date),
                  title: dateLabel(d.date),
                  value: parseMoney(d.revenue),
                  compare: parseMoney(d.previous_revenue),
                }))}
                format={formatMoney}
                seriesLabel="Periodo scelto"
                compareLabel="Periodo precedente"
                labelEvery={Math.max(1, Math.ceil(data.daily.length / 6))}
                tableCaption="Incassato per giorno"
                columnHeader="Giorno"
              />
            </Section>
          )}

          <Section title="Orari" sub="Incassato per ora del pagamento">
            <HoursChart data={data} />
          </Section>

          <Section title="Tavoli e coperti" sub="Tavoli chiusi nel periodo">
            <div className="stats-tiles">
              <Tile label="Tavoli serviti" value={count(data.tables.served)} />
              <Tile label="Coperti" value={count(data.tables.coperti)} />
              <Tile label="Scontrino medio per tavolo" value={avg(data.tables.avg_per_table)} />
              <Tile label="Scontrino medio per coperto" value={avg(data.tables.avg_per_coperto)} />
            </div>
          </Section>

          <Dishes data={data} />

          <Section title="Pagamenti" sub="Incassato per modo di dividere il conto e per metodo">
            <div className="stats-two">
              <BarList
                label="Modi di pagamento"
                format={formatMoney}
                bars={data.modes.map((m) => ({
                  key: m.mode,
                  label: paymentModeLabel(m.mode),
                  value: parseMoney(m.revenue),
                  note: `${count(m.payments)} pag.`,
                }))}
              />
              <BarList
                label="Metodi di pagamento"
                format={formatMoney}
                bars={data.methods.map((m) => ({
                  key: m.method,
                  label: METHODS[m.method] ?? m.method,
                  value: parseMoney(m.revenue),
                  note: `${count(m.payments)} pag.`,
                }))}
              />
            </div>
          </Section>

          <Customers data={data} />
        </>
      )}
    </>
  )
}

function avg(value: string | null | undefined) {
  return value == null ? '—' : formatMoney(parseMoney(value))
}

function HoursChart({ data }: { data: Stats }) {
  const used = data.hourly.filter((h) => h.payments > 0).map((h) => h.hour)
  if (used.length === 0) return <p className="stats-note">Nessun pagamento incassato nel periodo.</p>
  // Si mostrano solo le ore dal primo all'ultimo pagamento: la notte vuota non serve.
  const hours = data.hourly.filter((h) => h.hour >= Math.min(...used) && h.hour <= Math.max(...used))
  const peak = hours.reduce((a, b) => (parseMoney(b.revenue) > parseMoney(a.revenue) ? b : a))
  return (
    <ColumnChart
      summary={`Incassato per ora: il picco è tra le ${peak.hour} e le ${peak.hour + 1}, con ${formatMoney(parseMoney(peak.revenue))}.`}
      columns={hours.map((h) => ({
        key: String(h.hour),
        label: String(h.hour),
        title: `dalle ${h.hour} alle ${h.hour + 1}`,
        value: parseMoney(h.revenue),
      }))}
      format={formatMoney}
      seriesLabel="Incassato"
      tableCaption="Incassato per ora"
      columnHeader="Ora"
    />
  )
}

function Dishes({ data }: { data: Stats }) {
  const [by, setBy] = useState<'value' | 'quantity'>('value')
  const [all, setAll] = useState(false)
  if (data.dishes.length === 0) {
    return (
      <Section title="Piatti" sub="Tavoli chiusi nel periodo">
        <p className="stats-note">Nessun piatto ordinato ai tavoli chiusi nel periodo.</p>
      </Section>
    )
  }
  const sorted = [...data.dishes].sort((a, b) =>
    by === 'value' ? parseMoney(b.value) - parseMoney(a.value) : b.quantity - a.quantity,
  )
  const visible = all ? sorted : sorted.slice(0, 10)
  const format = by === 'value' ? formatMoney : (n: number) => `${count(n)} pz`
  const valueOf = (item: { value: string; quantity: number }) => (by === 'value' ? parseMoney(item.value) : item.quantity)
  return (
    <Section
      title="Piatti e categorie"
      sub="Valore ordinato ai tavoli chiusi nel periodo, ai prezzi del momento dell’ordine"
      action={
        <div role="group" aria-label="Ordina per" className="stats-presets">
          <button type="button" className="btn btn--ghost" aria-pressed={by === 'value'} onClick={() => setBy('value')}>
            Per valore
          </button>
          <button
            type="button"
            className="btn btn--ghost"
            aria-pressed={by === 'quantity'}
            onClick={() => setBy('quantity')}
          >
            Per quantità
          </button>
        </div>
      }
    >
      <div className="stats-two">
        <div>
          <BarList
            label="Piatti"
            format={format}
            bars={visible.map((d, i) => ({ key: `${i}-${d.name}`, label: d.name, detail: d.category ?? undefined, value: valueOf(d) }))}
          />
          {sorted.length > 10 && (
            <button type="button" className="btn btn--ghost" onClick={() => setAll(!all)} style={{ marginTop: 10 }}>
              {all ? 'Mostra i primi 10' : `Mostra tutti (${sorted.length})`}
            </button>
          )}
        </div>
        <BarList
          label="Categorie"
          format={format}
          bars={[...data.categories]
            .sort((a, b) => valueOf(b) - valueOf(a))
            .map((c) => ({ key: c.name, label: c.name, value: valueOf(c) }))}
        />
      </div>
    </Section>
  )
}

function Customers({ data }: { data: Stats }) {
  const c = data.customers
  return (
    <Section
      title="Clienti"
      sub="Dati anonimi e aggregati: nessun cliente è mai mostrato per nome"
    >
      <div className="stats-tiles">
        <Tile
          label="Pagamenti da account"
          value={count(c.account_payments)}
          note={c.account_revenue == null ? undefined : formatMoney(parseMoney(c.account_revenue))}
        />
        <Tile
          label="Pagamenti da ospite"
          value={count(c.guest_payments)}
          note={
            c.guest_revenue == null
              ? 'anche quelli alla cassa'
              : `${formatMoney(parseMoney(c.guest_revenue))} · anche quelli alla cassa`
          }
        />
        {c.sufficient && (
          <>
            <Tile
              label="Clienti registrati"
              value={count(c.customers ?? 0)}
              note={
                c.new_customers == null
                  ? 'nuovi e di ritorno: troppo pochi per mostrarli'
                  : `${count(c.new_customers)} nuovi · ${count(c.returning_customers ?? 0)} di ritorno`
              }
            />
            <Tile
              label="Spesa media per cliente"
              value={avg(c.avg_spend)}
              note={`${(Number(c.avg_visits ?? 0)).toLocaleString('it-IT')} visite in media`}
            />
          </>
        )}
      </div>
      {c.sufficient ? (
        c.cities.length > 0 && (
          <div style={{ marginTop: 18, maxWidth: 520 }}>
            <h4 className="stats-subtitle">Da dove vengono</h4>
            <BarList
              label="Città dei clienti registrati"
              format={(n) => `${count(n)} clienti`}
              bars={c.cities.map((g) => ({ key: g.name, label: g.name, value: g.customers }))}
            />
          </div>
        )
      ) : (
        <p className="stats-note" style={{ marginTop: 14 }}>
          Troppo pochi clienti registrati nel periodo per mostrare altri dati senza renderli
          riconoscibili. Prova un periodo più lungo.
        </p>
      )}
      {c.sufficient && (
        <p className="stats-note" style={{ marginTop: 14 }}>
          Le città con meno di 5 clienti sono raccolte in «Altre o non indicate», che si mostra
          solo se arriva almeno a 5.
        </p>
      )}
    </Section>
  )
}

function Section({
  title,
  sub,
  action,
  children,
}: {
  title: string
  sub?: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="card stats-section" aria-label={title}>
      <div className="stats-section-head">
        <div>
          <h3 className="display" style={{ fontSize: 21 }}>
            {title}
          </h3>
          {sub && <p className="stats-note">{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

function Tile({
  label,
  value,
  note,
  hero = false,
  warn = false,
}: {
  label: string
  value: string
  note?: string
  hero?: boolean
  warn?: boolean
}) {
  return (
    <div className={`stats-tile${hero ? ' card card--hero stats-tile--hero' : ''}${warn ? ' stats-tile--warn' : ''}`}>
      <span className="stats-tile-label">{label}</span>
      <span className="display tnum stats-tile-value">{value}</span>
      {note && <span className="stats-tile-note">{note}</span>}
    </div>
  )
}
