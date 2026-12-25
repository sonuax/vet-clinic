import { useEffect, useState, type ReactNode, type SubmitEvent } from 'react'
import * as authApi from '../api/auth'
import { useAuth } from '../context/AuthContext'
import '../styles/login.css'

interface Props {
  registering?: boolean
  className?: string
  /** заголовок і пояснення над полями */
  children: ReactNode
  /** під кнопкою: перемикач «Вперше тут?», демо-входи */
  footer?: ReactNode
}

/** Форма входу й реєстрації, спільна для `/login` і лендингу. Куди перейти далі, вирішує сторінка. */
export function LoginForm({ registering = false, className = '', children, footer }: Props) {
  const { login } = useAuth()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState('')
  const [hint, setHint] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // помилка входу не стосується реєстрації й навпаки
  useEffect(() => setError(''), [registering])

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      if (registering) await authApi.register({ full_name: fullName, email, password })
      await login(email, password, remember)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося увійти')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className={`login-card ${className}`} onSubmit={handleSubmit}>
      {children}
      {registering && (
        <label className="field">
          Ім’я та прізвище
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} required autoComplete="name" />
        </label>
      )}
      <label className="field">
        Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
      </label>
      <label className="field">
        Пароль
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={registering ? 8 : undefined}
          autoComplete={registering ? 'new-password' : 'current-password'}
        />
      </label>
      <div className="login-row">
        <label className="remember small">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Запам’ятати мене
        </label>
        {!registering && (
          <button type="button" className="link-button" onClick={() => setHint('Щоб відновити пароль, зверніться до адміністратора клініки.')}>
            Забули пароль?
          </button>
        )}
      </div>
      {hint && !registering && <p className="small muted">{hint}</p>}
      {error && (
        <p className="small error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="btn btn-primary" disabled={submitting}>
        {submitting ? 'Зачекайте…' : registering ? 'Створити кабінет' : 'Увійти'}
      </button>
      {footer}
    </form>
  )
}
