import { useState } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import type { Role } from '../api/auth'
import { useAuth } from '../context/AuthContext'
import { loginFor } from './next'
import { START_BY_ROLE } from './roles'

// Перевірка на фронтенді лише для зручності: доступ до даних захищає бекенд.
export function ProtectedRoute({ role }: { role: Role }) {
  const { user, loading } = useAuth()
  const { pathname, search } = useLocation()
  // користувач був і зник, поки сторінка відкрита, — це «Вийти», а не перехід без входу
  const [signedIn, setSignedIn] = useState(false)
  if (user && !signedIn) setSignedIn(true)

  if (loading) return <p className="center">Завантаження…</p>
  if (!user) return <Navigate to={signedIn ? '/' : loginFor(pathname + search)} replace />
  if (user.role !== role) return <Navigate to={START_BY_ROLE[user.role]} replace />
  return <Outlet />
}
