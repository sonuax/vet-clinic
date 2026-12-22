import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import type { Role } from '../api/auth'
import bell from '../assets/tab-bell.svg'
import { useAuth } from '../context/AuthContext'
import '../styles/layout.css'
import { Logo } from './Logo'
import { useAttention } from './useAttention'
import { useUnread } from './useUnread'
import { TABS, tabUrl } from './navigation'

const ROLE_LABEL: Record<Role, string | null> = { OWNER: null, VET: 'Лікар', ADMIN: 'Адміністратор' }

/** Спільний каркас усіх кабінетів: верхній рядок, вкладки-теки, білий «аркуш». */
export function AppLayout() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  // дзвіночок рахує сповіщення на сайті лише для власника: нагадування отримують тільки власники
  const unread = useUnread(user?.role === 'OWNER')
  // дзвіночок лікаря: незакриті прийоми, пацієнти без плану й пропущені процедури
  const attention = useAttention(user?.role === 'VET')
  if (!user) return null

  const tabs = TABS[user.role]
  const words = user.full_name.split(/\s+/)
  const initials = words.slice(0, 2).map((word) => word[0]).join('').toUpperCase()
  const reminders = tabs.find((tab) => tab.path === 'reminders')

  return (
    <div className="shell">
      <header className="topbar">
        <Link to={tabUrl(user.role, '')}>
          <Logo accent />
        </Link>
        <span className="topbar-spacer" />
        {ROLE_LABEL[user.role] && (
          <span className="role-label">{user.role === 'VET' && user.specialization ? user.specialization : ROLE_LABEL[user.role]}</span>
        )}
        {user.role === 'VET' && (
          <Link
            className="icon-button"
            to={tabUrl(user.role, '')}
            aria-label={attention.total ? `Потребують дій: ${attention.total}` : 'Потребують дій'}
            title={attention.total ? `Потребують дій: ${attention.total}` : 'Усе закрито'}
          >
            <img src={bell} alt="" width={20} height={20} />
            {attention.total > 0 && <span className="bell-badge">{attention.total > 99 ? '99+' : attention.total}</span>}
          </Link>
        )}
        {reminders && (
          <Link
            className="icon-button"
            to={unread ? `${tabUrl(user.role, reminders.path)}?tab=sent` : tabUrl(user.role, reminders.path)}
            aria-label={unread ? `Нагадування, непрочитаних: ${unread}` : 'Нагадування'}
          >
            <img src={bell} alt="" width={20} height={20} />
            {unread > 0 && <span className="bell-badge">{unread > 99 ? '99+' : unread}</span>}
          </Link>
        )}
        <div className="user-menu">
          <button className="user-button" aria-label={`Меню: ${user.full_name}`} aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>
            <span className="avatar">{initials}</span>
            <span className="user-name">{words[0]}</span>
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
          <NavLink key={tab.path} className="tab" to={tabUrl(user.role, tab.path)} end={!tab.path} title={tab.label} aria-label={tab.label}>
            <span className="tab-icon"><img src={tab.icon} alt="" /></span>
            <span className="tab-label">{tab.label}</span>
            <span className="tab-short">{tab.short ?? tab.label}</span>
            {user.role === 'VET' && !tab.path && attention.unclosed_appointments > 0 && (
              <span className="bell-badge tab-badge" aria-label={`Незакритих прийомів: ${attention.unclosed_appointments}`}>
                {attention.unclosed_appointments}
              </span>
            )}
          </NavLink>
        ))}
      </nav>
      <main className="sheet">
        <div className="appear" key={pathname}>
          <Outlet />
        </div>
      </main>
    </div>
  )
}
