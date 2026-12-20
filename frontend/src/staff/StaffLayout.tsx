import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from '../ui/Icon'
import { Logo } from '../ui/Logo'
import { CHANGE_PASSWORD_PATH, useAuth } from './auth'
import './staff.css'

const ROLE_LABEL = { SUPERADMIN: 'Admin centrale', ADMIN: 'Ristoratore', WAITER: 'Cameriere' } as const

type Props = {
  title: string
  /** Pulsanti o navigazione a destra, prima del nome utente (sotto 900 px vanno su una riga propria). */
  actions?: ReactNode
  children: ReactNode
}

/** Guscio comune delle schermate staff: barra con titolo, utente, ruolo e "Esci". */
export function StaffLayout({ title, actions, children }: Props) {
  const { session, logout } = useAuth()
  return (
    <div className="app-bg" style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <header className="glass staff-bar">
        <Logo size={30} />
        <h1 className="display staff-bar__title" title={title}>
          {title}
        </h1>
        {actions && <div className="staff-bar__actions">{actions}</div>}
        {session && (
          <div className="staff-bar__user">
            <div className="staff-bar__who" title={`${session.username} · ${ROLE_LABEL[session.role]}`}>
              <div className="staff-bar__name">{session.username}</div>
              <div className="staff-bar__role">{ROLE_LABEL[session.role]}</div>
            </div>
            <Link to={CHANGE_PASSWORD_PATH} className="btn btn--ghost staff-bar__btn">
              <Icon name="lock" size={15} /> <span className="staff-bar__label">Password</span>
            </Link>
            <button type="button" className="btn btn--ghost staff-bar__btn" onClick={() => logout()}>
              <Icon name="logout" size={15} /> <span className="staff-bar__label">Esci</span>
            </button>
          </div>
        )}
      </header>
      <main className="scroll staff-main">
        <div className="enter">{children}</div>
      </main>
    </div>
  )
}
