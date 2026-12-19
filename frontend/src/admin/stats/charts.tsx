import { useId, useState, type ReactNode } from 'react'
import { showLabel } from './axis'

/**
 * Grafici delle statistiche, in HTML/CSS con i token del tema (nessuna libreria).
 * Regole (skill dataviz): una sola scala, segni sottili con estremità arrotondata ancorata alla
 * base, testo nei colori del testo e mai nel colore della serie, legenda solo con due serie,
 * suggerimento al passaggio del mouse e la tabella dei valori sempre disponibile.
 */

export type Column = {
  key: string
  /** Etichetta breve dell'asse (es. "5 mar", "13"). */
  label: string
  /** Descrizione completa per il suggerimento e la tabella (es. "5 marzo 2026"). */
  title: string
  value: number
  /** Valore di confronto (periodo precedente), se c'è. */
  compare?: number
}

type ColumnChartProps = {
  /** Riassunto per lo screen reader (il grafico è un'immagine). */
  summary: string
  columns: Column[]
  format: (value: number) => string
  /** Nomi delle due serie quando c'è il confronto. */
  seriesLabel?: string
  compareLabel?: string
  /** Ogni quante colonne mostrare l'etichetta dell'asse. */
  labelEvery?: number
  tableCaption: string
  columnHeader: string
}

export function ColumnChart({
  summary,
  columns,
  format,
  seriesLabel = 'Valore',
  compareLabel,
  labelEvery = 1,
  tableCaption,
  columnHeader,
}: ColumnChartProps) {
  const [active, setActive] = useState<number | null>(null)
  const hasCompare = compareLabel !== undefined
  const max = Math.max(1, ...columns.map((c) => Math.max(c.value, hasCompare ? (c.compare ?? 0) : 0)))
  const shown = active === null ? null : columns[active]

  return (
    <figure className="chart">
      {hasCompare && (
        <ul className="chart-legend" aria-hidden="true">
          <li>
            <span className="chart-swatch chart-swatch--bar" /> {seriesLabel}
          </li>
          <li>
            <span className="chart-swatch chart-swatch--tick" /> {compareLabel}
          </li>
        </ul>
      )}
      <p className="chart-readout tnum" aria-live="polite">
        {shown ? (
          <>
            <strong>{shown.title}</strong> · {format(shown.value)}
            {hasCompare && (
              <span style={{ color: 'var(--text-3)' }}>
                {' '}
                · {compareLabel?.toLowerCase()} {format(shown.compare ?? 0)}
              </span>
            )}
          </>
        ) : (
          <span style={{ color: 'var(--text-3)' }}>Massimo {format(max === 1 ? 0 : max)}</span>
        )}
      </p>
      <div
        className="chart-columns"
        role="img"
        aria-label={summary}
        onMouseLeave={() => setActive(null)}
        style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
      >
        {columns.map((c, i) => (
          <div
            key={c.key}
            className="chart-col"
            data-active={active === i || undefined}
            onMouseEnter={() => setActive(i)}
          >
            <div className="chart-track">
              {c.value > 0 && <span className="chart-bar" style={{ height: `${(c.value / max) * 100}%` }} />}
              {hasCompare && (c.compare ?? 0) > 0 && (
                <span className="chart-tick" style={{ bottom: `${((c.compare ?? 0) / max) * 100}%` }} />
              )}
            </div>
            <span className="chart-axis" aria-hidden="true">
              {showLabel(i, columns.length, labelEvery) ? c.label : ''}
            </span>
          </div>
        ))}
      </div>
      <ValuesTable caption={tableCaption}>
        <thead>
          <tr>
            <th scope="col">{columnHeader}</th>
            <th scope="col">{seriesLabel}</th>
            {hasCompare && <th scope="col">{compareLabel}</th>}
          </tr>
        </thead>
        <tbody>
          {columns.map((c) => (
            <tr key={c.key}>
              <th scope="row">{c.title}</th>
              <td className="tnum">{format(c.value)}</td>
              {hasCompare && <td className="tnum">{format(c.compare ?? 0)}</td>}
            </tr>
          ))}
        </tbody>
      </ValuesTable>
    </figure>
  )
}

export type Bar = { key: string; label: string; detail?: string; value: number; note?: string }

/** Barre orizzontali con etichetta e valore scritti: si leggono anche senza il grafico. */
export function BarList({
  bars,
  format,
  label,
}: {
  bars: Bar[]
  format: (value: number) => string
  /** Nome dell'elenco per lo screen reader. */
  label: string
}) {
  const max = Math.max(1, ...bars.map((b) => b.value))
  return (
    <ol className="barlist" aria-label={label}>
      {bars.map((b) => (
        <li key={b.key}>
          <span className="barlist-label">
            {b.label}
            {b.detail && <span className="barlist-detail"> · {b.detail}</span>}
          </span>
          <span className="barlist-value tnum">
            {format(b.value)}
            {b.note && <span className="barlist-detail"> · {b.note}</span>}
          </span>
          <span className="barlist-track" aria-hidden="true">
            <span className="barlist-bar" style={{ width: `${(b.value / max) * 100}%` }} />
          </span>
        </li>
      ))}
    </ol>
  )
}

/** La tabella dei valori di un grafico, chiusa di default. */
export function ValuesTable({ caption, children }: { caption: string; children: ReactNode }) {
  const id = useId()
  return (
    <details className="chart-table">
      <summary aria-describedby={id}>Vedi i numeri</summary>
      <table>
        <caption id={id}>{caption}</caption>
        {children}
      </table>
    </details>
  )
}
