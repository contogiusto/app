import { Link, Route, Routes, useLocation } from 'react-router-dom'
import '../admin/admin.css'
import { useReservationSummary } from '../reservations/queries'
import { ReservationsLink } from '../reservations/ReservationsLink'
import { StaffReservations } from '../reservations/StaffReservations'
import { useStaffBase } from '../staff/paths'
import { StaffLayout } from '../staff/StaffLayout'
import { Icon } from '../ui/Icon'
import { Floor } from './Floor'
import './waiter.css'

/**
 * Entrata del cameriere: `/waiter` è l'elenco dei tavoli, `/waiter/table/:tableId` un tavolo e
 * `/waiter/reservations` le prenotazioni (la navigazione c'è solo se il locale ha il modulo).
 */
export default function WaiterApp() {
  const base = `${useStaffBase()}/waiter`
  const { pathname } = useLocation()
  const visible = useReservationSummary().data?.visible ?? false
  const inReservations = pathname.startsWith(`${base}/reservations`)
  return (
    <StaffLayout
      title="Servizio"
      actions={
        visible && (
          <nav aria-label="Sezioni" className="admin-nav">
            {/* Non è un NavLink: resta "corrente" anche sui tavoli, ma non sulle prenotazioni. */}
            <Link to={base} aria-current={inReservations ? undefined : 'page'}>
              <Icon name="table" size={18} /> Tavoli
            </Link>
            <ReservationsLink to={`${base}/reservations`} />
          </nav>
        )
      }
    >
      <Routes>
        <Route path="reservations" element={<StaffReservations />} />
        {/* Una sola rotta, così passando da un tavolo all'altro l'elenco non si smonta. */}
        <Route path="*" element={<Floor />} />
      </Routes>
    </StaffLayout>
  )
}
