import { NavLink } from 'react-router-dom'
import { Icon } from '../ui/Icon'
import { useReservationSummary } from './queries'
import './reservations.css'

/** Voce «Prenotazioni» della barra dello staff, con quante ne restano da confermare. */
export function ReservationsLink({ to }: { to: string }) {
  const { data } = useReservationSummary()
  if (!data?.visible) return null
  return (
    <NavLink to={to} aria-label={data.pending > 0 ? `Prenotazioni, ${data.pending} da confermare` : undefined}>
      <Icon name="calendar" size={18} /> Prenotazioni
      {data.pending > 0 && <span className="res-badge tnum">{data.pending}</span>}
    </NavLink>
  )
}
