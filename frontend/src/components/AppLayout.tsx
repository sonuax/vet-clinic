import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import type { Role } from '../api/auth'
import bell from '../assets/tab-bell.svg'
import { useAuth } from '../context/AuthContext'
import '../styles/layout.css'
import { Logo } from './Logo'
import { TABS, tabUrl } from './navigation'

const ROLE_LABEL: Record<Role, string | null> = { OWNER: null, VET: 'Лікар', ADMIN: 'Адміністратор' }

/** Спільний каркас усіх кабінетів: верхній рядок, вкладки-теки, білий «аркуш». */
export function AppLayout() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  if (!user) return null

  const tabs = TABS[user.role]
  const words = user.full_name.split(/\s+/)
  const initials = words.slice(0, 2).map((word) => word[0]).join('').toUpperCase()
  const reminders = tabs.find((tab) => tab.path === 'reminders')
  const onFirstTab = pathname.replace(/\/$/, '') === tabUrl(user.role, '')

  return (
    <div className="shell">
      <header className="topbar">
        <Link to={tabUrl(user.role, '')}>
          <Logo accent />
        </Link>
        <span className="topbar-spacer" />
        {ROLE_LABEL[user.role] && <span className="role-label">{ROLE_LABEL[user.role]}</span>}
        {reminders && (
          <Link className="icon-button" to={tabUrl(user.role, reminders.path)} aria-label="Нагадування">
            <img src={bell} alt="" width={20} height={20} />
          </Link>
        )}
        <div className="user-menu">
          <button className="user-button" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>
            <span className="avatar">{initials}</span>
            {words[0]}
          </button>
          {menuOpen && (
            <div className="user-popup">
              <span className="small">{user.full_name}</span>
              <span className="small muted">{user.email}</span>
              <button className="btn btn-secondary" onClick={logout}>
                Вийти
              </button>
            </div>
          )}
        </div>
      </header>

      <nav className="tabs">
        {tabs.map((tab) => (
          <NavLink key={tab.path} className="tab" to={tabUrl(user.role, tab.path)} end={!tab.path}>
            <img src={tab.icon} alt="" />
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <main className={onFirstTab ? 'sheet first-tab' : 'sheet'}>
        <div className="appear" key={pathname}>
          <Outlet />
        </div>
      </main>
    </div>
  )
}
