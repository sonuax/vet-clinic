import type { Role } from '../api/auth'
import { HOME_BY_ROLE } from './roles'

const BOOKING = '/owner/appointments/new'

/** Вхід із поверненням до форми запису; послугу й лікаря форма підставить, якщо вони підходять тварині */
export function bookingLogin(choice: { service?: number; vet?: number } = {}) {
  const extra = Object.entries(choice).map(([key, id]) => `&${key}=${id}`).join('')
  return `/login?next=${BOOKING}${extra}`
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

/** Після входу: `wanted`, якщо воно з кабінету цієї ролі, інакше її головна */
export function afterLogin(role: Role, wanted?: string | null) {
  const home = HOME_BY_ROLE[role]
  return wanted && (wanted === home || wanted.startsWith(`${home}/`) || wanted.startsWith(`${home}?`)) ? wanted : home
}
