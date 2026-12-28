import { useEffect, useRef } from 'react'
import { ErrorNote } from '../admin/parts'
import { Icon } from '../ui/Icon'
import type { Message } from './useOutcome'

export function Outcome({ message, onClose }: { message: Message | null; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (message) ref.current?.focus({ preventScroll: true })
  }, [message])
  return (
    <div ref={ref} tabIndex={-1} className="res-outcome" data-shown={message !== null}>
      <div role="status">{message?.ok && <p className="res-outcome__ok">{message.text}</p>}</div>
      {message && !message.ok && <ErrorNote>{message.text}</ErrorNote>}
      {message && (
        <button type="button" className="iconbtn" aria-label="Chiudi il messaggio" onClick={onClose}>
          <Icon name="close" size={16} />
        </button>
      )}
    </div>
  )
}
