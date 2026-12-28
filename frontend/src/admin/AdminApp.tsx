import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { useStaffBase } from '../staff/paths'
import { ReservationsLink } from '../reservations/ReservationsLink'
import { SettingsScreen } from '../reservations/SettingsScreen'
import { StaffReservations } from '../reservations/StaffReservations'
import { Icon } from '../ui/Icon'
import { StaffLayout } from '../staff/StaffLayout'
import './admin.css'
import { AdminIcon } from './icons'
import { MenuScreen } from './MenuScreen'
import { StatsScreen } from './StatsScreen'
import { TablesScreen } from './TablesScreen'
import { UsersScreen } from './UsersScreen'

/** Pannello del ristoratore: menù, tavoli/QR, utenti e statistiche, montato su `/admin/*` (solo ADMIN). */
export default function AdminApp() {
  const base = `${useStaffBase()}/admin`
  return (
    <StaffLayout
      title="Gestione"
      actions={
        <nav aria-label="Sezioni" className="admin-nav">
          <NavLink to={`${base}/menu`}>
            <AdminIcon name="book" /> Menù
          </NavLink>
          <NavLink to={`${base}/tables`}>
            <Icon name="qr" size={18} /> Tavoli &amp; QR
          </NavLink>
          <ReservationsLink to={`${base}/reservations`} />
          <NavLink to={`${base}/users`}>
            <Icon name="users" size={18} /> Utenti
          </NavLink>
          <NavLink to={`${base}/stats`}>
            <AdminIcon name="chart" /> Statistiche
          </NavLink>
        </nav>
      }
    >
      <Routes>
        <Route path="menu" element={<MenuScreen />} />
        <Route path="tables" element={<TablesScreen />} />
        <Route
          path="reservations"
          element={<StaffReservations settingsPath={`${base}/reservations/settings`} />}
        />
        <Route path="reservations/settings" element={<SettingsScreen backTo={`${base}/reservations`} />} />
        <Route path="users" element={<UsersScreen />} />
        <Route path="stats" element={<StatsScreen />} />
        <Route path="*" element={<Navigate to={`${base}/menu`} replace />} />
      </Routes>
    </StaffLayout>
  )
}
