import type { ReactNode } from 'react'
import { useAuth } from '../context/AuthContext'

export function Cabinet({ title, children }: { title: string; children?: ReactNode }) {
  const { user, logout } = useAuth()
  return (
    <>
      <header className="header">
        <strong>Ветеринарна клініка</strong>
        <span>
          {user?.full_name} <button onClick={logout}>Вийти</button>
        </span>
      </header>
      <main className="content">
        <h1>{title}</h1>
        {children ?? <p>Розділ у розробці.</p>}
      </main>
    </>
  )
}
