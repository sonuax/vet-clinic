import type { Role } from '../api/auth'

export const HOME_BY_ROLE: Record<Role, string> = {
  ADMIN: '/admin',
  VET: '/vet',
  OWNER: '/owner',
}
