import type { Role } from '../api/auth'
import { HOME_BY_ROLE, START_BY_ROLE } from './roles'

const BOOKING = '/owner/appointments/new'

/** Вхід і реєстрація — блок «Ваш кабінет вже чекає» на лендингу; параметри стоять після якоря: `/#kabinet?next=…` */
export const CABINET = '/#kabinet'
export const REGISTER = `${CABINET}?mode=register`

/** Вхід із поверненням до форми запису; послугу й лікаря форма підставить, якщо вони підходять тварині */
export function bookingLogin(choice: { service?: number; vet?: number } = {}) {
  const extra = Object.entries(choice).map(([key, id]) => `&${key}=${id}`).join('')
  return `${CABINET}?next=${BOOKING}${extra}`
}

/** Вхід із поверненням на захищену сторінку */
export const loginFor = (path: string) => `${CABINET}?next=${encodeURIComponent(path)}`

/** Параметри з якоря `#kabinet?…`; null, якщо якір інший */
export function cabinetParams(hash: string): URLSearchParams | null {
  const [id, query = ''] = hash.split(/\?(.*)/s)
  return id === '#kabinet' ? new URLSearchParams(query) : null
}

/**
 * Куди повернути після входу: `next` (разом із `service` і `vet`) або null.
 * Лише внутрішній шлях: повна адреса, `//сайт` чи `/\сайт` відкинули б користувача на чужий сайт.
 */
export function nextPath(params: URLSearchParams): string | null {
  const next = params.get('next')
  if (!next || !next.startsWith('/')) return null
  let url: URL
  try {
    url = new URL(next, window.location.origin)
  } catch {
    return null
  }
  // браузер сам нормалізує `/\`, табуляції та `/./`, тож звіряємо вже розібрану адресу
  if (url.origin !== window.location.origin || url.pathname.startsWith('//')) return null
  for (const key of ['service', 'vet']) {
    const id = params.get(key)
    if (id && /^\d+$/.test(id)) url.searchParams.set(key, id)
  }
  return url.pathname + url.search
}

/** Після входу: `wanted`, якщо воно з кабінету цієї ролі, інакше її стартова сторінка */
export function afterLogin(role: Role, wanted?: string | null) {
  const home = HOME_BY_ROLE[role]
  return wanted && (wanted === home || wanted.startsWith(`${home}/`) || wanted.startsWith(`${home}?`)) ? wanted : START_BY_ROLE[role]
}
