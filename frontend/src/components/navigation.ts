import type { Role } from '../api/auth'
import bell from '../assets/tab-bell.svg'
import calendar from '../assets/tab-calendar.svg'
import clock from '../assets/clock.svg'
import chart from '../assets/tab-chart.svg'
import clipboard from '../assets/tab-clipboard.svg'
import home from '../assets/tab-home.svg'
import paw from '../assets/tab-paw.svg'
import pill from '../assets/tab-pill.svg'
import tag from '../assets/tab-tag.svg'
import users from '../assets/tab-users.svg'
import { HOME_BY_ROLE } from './roles'

export interface Tab {
  /** шлях відносно кабінету ролі; порожній — головна */
  path: string
  label: string
  /** підпис у нижній панелі телефона, якщо повний задовгий */
  short?: string
  icon: string
}

export const TABS: Record<Role, Tab[]> = {
  OWNER: [
    { path: '', label: 'Головна', icon: home },
    { path: 'pets', label: 'Мої тварини', short: 'Тварини', icon: paw },
    { path: 'appointments', label: 'Записи', icon: calendar },
    { path: 'reminders', label: 'Нагадування', icon: bell },
  ],
  VET: [
    { path: '', label: 'Розклад', icon: calendar },
    { path: 'patients', label: 'Пацієнти', icon: paw },
    { path: 'records', label: 'Медкартки', short: 'Картки', icon: clipboard },
    { path: 'plans', label: 'Плани лікування', short: 'Плани', icon: pill },
  ],
  ADMIN: [
    { path: '', label: 'Дашборд', icon: chart },
    { path: 'users', label: 'Користувачі', short: 'Люди', icon: users },
    { path: 'services', label: 'Послуги', icon: tag },
    { path: 'appointments', label: 'Прийоми', icon: calendar },
    { path: 'schedule', label: 'Розклад клініки', short: 'Розклад', icon: clock },
    { path: 'reports', label: 'Звіти', icon: clipboard },
  ],
}

export const tabUrl = (role: Role, path: string) =>
  path ? `${HOME_BY_ROLE[role]}/${path}` : HOME_BY_ROLE[role]
