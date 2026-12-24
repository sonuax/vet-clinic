import { Navigate, Outlet, useLocation } from 'react-router-dom'
import type { Role } from '../api/auth'
import { useAuth } from '../context/AuthContext'
import { HOME_BY_ROLE } from './roles'

// Перевірка на фронтенді лише для зручності: доступ до даних захищає бекенд.
export function ProtectedRoute({ role }: { role: Role }) {
  const { user, loading } = useAuth()
  const { pathname, search } = useLocation()
  if (loading) return <p className="center">Завантаження…</p>
  if (!user) return <Navigate to="/login" replace state={{ from: pathname + search }} />
  if (user.role !== role) return <Navigate to={HOME_BY_ROLE[user.role]} replace />
  return <Outlet />
}
