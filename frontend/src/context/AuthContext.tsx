import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import * as authApi from '../api/auth'
import { ApiError, tokenStorage } from '../api/client'

interface AuthState {
  user: authApi.User | null
  loading: boolean
  login: (email: string, password: string, remember: boolean) => Promise<void>
  logout: () => void
  /** оновлює дані користувача після зміни профілю */
  setUser: (user: authApi.User) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<authApi.User | null>(null)
  const [loading, setLoading] = useState(() => tokenStorage.get() !== null)

  // відновлення сесії після перезавантаження сторінки
  useEffect(() => {
    if (!tokenStorage.get()) return
    authApi
      .fetchMe()
      .then(setUser)
      .catch((error) => {
        // видаляємо токен лише якщо сервер його відхилив, а не коли API тимчасово недоступний
        if (error instanceof ApiError && error.status === 401) tokenStorage.clear()
      })
      .finally(() => setLoading(false))
  }, [])

  async function login(email: string, password: string, remember: boolean) {
    const { access_token } = await authApi.login(email, password)
    tokenStorage.set(access_token, remember)
    setUser(await authApi.fetchMe())
  }

  function logout() {
    tokenStorage.clear()
    setUser(null)
  }

  return <AuthContext.Provider value={{ user, loading, login, logout, setUser }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth потрібно викликати всередині AuthProvider')
  return context
}
