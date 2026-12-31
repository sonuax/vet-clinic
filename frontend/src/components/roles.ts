import type { Role } from '../api/auth'

/** Корінь кабінету ролі: від нього будуються адреси вкладок */
export const HOME_BY_ROLE: Record<Role, string> = {
  ADMIN: '/admin',
  VET: '/vet',
  OWNER: '/owner',
}

/** Куди потрапляє користувач після входу: у адміністратора головної вкладки немає, перша — «Аналітика» */
export const START_BY_ROLE: Record<Role, string> = {
  ADMIN: '/admin/analytics',
  VET: '/vet',
  OWNER: '/owner',
}
