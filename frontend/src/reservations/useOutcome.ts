import { useCallback, useState } from 'react'

export type Message = { ok: boolean; text: string }
export type Report = (message: Message) => void

/**
 * Esito dell'ultima azione, mostrato sopra l'elenco e non dentro la riga: dopo l'azione la riga
 * cambia gruppo e si smonta, e con lei sparirebbero il messaggio e il focus di chi usa la tastiera.
 */
export function useOutcome() {
  const [message, setMessage] = useState<Message | null>(null)
  const report = useCallback<Report>((next) => setMessage(next), [])
  const clear = useCallback(() => setMessage(null), [])
  return { message, report, clear }
}
