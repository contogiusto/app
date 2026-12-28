import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorNote, SectionHeader } from '../admin/parts'
import { api, type ReservationSettings } from '../api/client'
import { Icon } from '../ui/Icon'
import { useRefreshReservations, useReservationSettings } from './queries'
import './reservations.css'

const DAYS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato', 'Domenica']
/** Ogni quarto d'ora della giornata, come li propone il server. */
const TIMES = Array.from({ length: 96 }, (_, i) =>
  [Math.floor(i / 4), (i % 4) * 15].map((n) => String(n).padStart(2, '0')).join(':'),
)

type Window = ReservationSettings['windows'][number]
type Row = Window & { key: number }

let nextKey = 0
const withKey = (w: Window): Row => ({ ...w, key: nextKey++ })

/** Orari prenotabili e limiti del locale (solo ristoratore). */
export function SettingsScreen({ backTo }: { backTo: string }) {
  const settings = useReservationSettings()
  // Il modulo copia i valori quando si apre: con quelli in cache (dall'elenco, magari vecchi) un
  // salvataggio cancellerebbe le modifiche fatte intanto da un altro. Si aspetta la rilettura.
  const [openedAt] = useState(() => Date.now())
  const fresh = settings.data && settings.dataUpdatedAt >= openedAt ? settings.data : null
  return (
    <div className="res res-staff">
      <Link to={backTo}>← Prenotazioni</Link>
      <div style={{ marginTop: 14 }}>
        <SectionHeader title="Orari e limiti" sub="Le modifiche non toccano le prenotazioni già inviate." />
      </div>
      {!fresh && !settings.isError && <p role="status">Caricamento…</p>}
      {settings.isError && !fresh && <ErrorNote>{settings.error.message}</ErrorNote>}
      {fresh && <SettingsForm initial={fresh} />}
    </div>
  )
}

function SettingsForm({ initial }: { initial: ReservationSettings }) {
  const refresh = useRefreshReservations()
  const [rows, setRows] = useState<Row[]>(() => initial.windows.map(withKey))
  const [limits, setLimits] = useState({
    max_people: String(initial.max_people),
    min_notice_hours: String(initial.min_notice_hours),
    max_advance_days: String(initial.max_advance_days),
  })
  const save = useMutation({ mutationFn: api.staff.reservations.saveSettings, onSuccess: refresh })

  const edit = (change: () => void) => {
    save.reset() // il messaggio «Salvato» non vale più
    change()
  }
  const update = (key: number, data: Partial<Window>) =>
    edit(() => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...data } : r))))
  const add = (weekday: number) =>
    edit(() =>
      setRows((all) => {
        const noDinner = all.every((r) => r.weekday !== weekday || r.last_time < '19:00')
        const [first_time, last_time] = noDinner ? ['19:00', '22:00'] : ['12:00', '14:00']
        return [...all, withKey({ weekday, first_time, last_time })].sort((a, b) =>
          a.first_time.localeCompare(b.first_time),
        )
      }),
    )
  const copyToAll = (weekday: number) =>
    edit(() =>
      setRows((all) => {
        const source = all.filter((r) => r.weekday === weekday)
        return DAYS.flatMap((_, day) => source.map((r) => withKey({ ...r, weekday: day })))
      }),
    )

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (save.isPending) return
    save.mutate({
      max_people: Number(limits.max_people),
      min_notice_hours: Number(limits.min_notice_hours),
      max_advance_days: Number(limits.max_advance_days),
      windows: rows.map(({ weekday, first_time, last_time }) => ({ weekday, first_time, last_time })),
    })
  }

  const limit = (field: keyof typeof limits, label: string, min: number, max: number) => (
    <div>
      <label className="field-label" htmlFor={`limit-${field}`}>
        {label}
      </label>
      <input
        id={`limit-${field}`}
        className="field tnum"
        type="number"
        inputMode="numeric"
        required
        min={min}
        max={max}
        step={1}
        value={limits[field]}
        onChange={(event) => edit(() => setLimits((all) => ({ ...all, [field]: event.target.value })))}
      />
      <span className="res-hint">
        Da {min} a {max}
      </span>
    </div>
  )

  return (
    <form onSubmit={submit}>
      <section aria-labelledby="hours">
        <h3 id="hours" className="display res-section">
          Quando si può prenotare
        </h3>
        <p className="res-hint" style={{ marginBottom: 12 }}>
          Un orario ogni 15 minuti. Il secondo è l’ultimo prenotabile, non la chiusura.
        </p>
        <ul className="card res-days">
          {DAYS.map((day, weekday) => {
            const mine = rows.filter((r) => r.weekday === weekday)
            return (
              <li key={day} className="res-day" role="group" aria-label={day}>
                <strong className="res-day__name">{day}</strong>
                <div className="res-day__rows">
                  {mine.length === 0 && <span className="res-day__none">Non si prenota</span>}
                  {mine.map((r, i) => (
                    <div key={r.key} className="res-window">
                      <TimeSelect
                        label={`${day}, fascia ${i + 1}: primo orario`}
                        value={r.first_time}
                        onChange={(first_time) => update(r.key, { first_time })}
                      />
                      <span aria-hidden="true">–</span>
                      <TimeSelect
                        label={`${day}, fascia ${i + 1}: ultimo orario`}
                        value={r.last_time}
                        onChange={(last_time) => update(r.key, { last_time })}
                      />
                      <button
                        type="button"
                        className="iconbtn"
                        aria-label={`Togli la fascia ${i + 1} di ${day.toLowerCase()}`}
                        onClick={() => edit(() => setRows((all) => all.filter((x) => x.key !== r.key)))}
                      >
                        <Icon name="close" size={16} />
                      </button>
                    </div>
                  ))}
                  <div className="res-actions">
                    <button type="button" className="res-textbtn" onClick={() => add(weekday)}>
                      Aggiungi fascia<span className="sr-only"> a {day.toLowerCase()}</span>
                    </button>
                    {mine.length > 0 && (
                      <button type="button" className="res-textbtn" onClick={() => copyToAll(weekday)}>
                        Copia su tutti i giorni<span className="sr-only"> da {day.toLowerCase()}</span>
                      </button>
                    )}
                  </div>
                </div>
              </li>
            )
          })}
        </ul>
      </section>

      <section aria-labelledby="limits">
        <h3 id="limits" className="display res-section">
          Limiti
        </h3>
        <div className="card res-limits">
          {limit('max_people', 'Persone al massimo', 1, 100)}
          {limit('min_notice_hours', 'Ore di preavviso', 0, 168)}
          {limit('max_advance_days', 'Giorni di anticipo', 1, 180)}
        </div>
      </section>

      {save.isError && (
        <div style={{ marginTop: 16 }}>
          <ErrorNote>{save.error.message}</ErrorNote>
        </div>
      )}
      <div className="res-actions" style={{ marginTop: 20, alignItems: 'center' }}>
        <button type="submit" className="btn" disabled={save.isPending}>
          {save.isPending ? 'Salvataggio…' : 'Salva'}
        </button>
        <span role="status" style={{ color: 'var(--ok-deep)', fontWeight: 600 }}>
          {save.isSuccess && 'Salvato'}
        </span>
      </div>
    </form>
  )
}

function TimeSelect({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <select className="field tnum" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {TIMES.map((t) => (
        <option key={t}>{t}</option>
      ))}
    </select>
  )
}
