import { useState, type SubmitEvent } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import * as authApi from '../api/auth'
import chipBell from '../assets/chip-bell.svg'
import chipCalendar from '../assets/chip-calendar.svg'
import chipPill from '../assets/chip-pill.svg'
import dog from '../assets/pet-dog.png'
import photo from '../assets/photo-cat-dog.webp'
import { Logo } from '../components/Logo'
import { HOME_BY_ROLE } from '../components/roles'
import { useAuth } from '../context/AuthContext'
import '../styles/layout.css'
import '../styles/login.css'

export default function LoginPage() {
  const { user, loading, login } = useAuth()
  const [registering, setRegistering] = useState(false)
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const from = (useLocation().state as { from?: string } | null)?.from
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState('')
  const [hint, setHint] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (loading) return <p className="center">Завантаження…</p>
  if (user) {
    // посилання з листа («Обрати інший час») відкривається після входу, якщо воно з кабінету цієї ролі
    const home = HOME_BY_ROLE[user.role]
    return <Navigate to={from && (from === home || from.startsWith(`${home}/`)) ? from : home} replace />
  }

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

  function toggleMode() {
    setRegistering(!registering)
    setError('')
    setHint('')
  }

  return (
    <main className="login">
      <div className="login-block">
        <div className="login-photo">
          <img src={photo} alt="Руде кошеня та цуценя" />
          <div className="login-fade" />
        </div>

        <div className="login-intro">
          <Logo />
          <h1 className="display">
            Турбота
            <br />
            про хвостатих
            <br />
            без клопотів
          </h1>
          <p className="lead">Записи до лікаря, графік лікування й нагадування про ліки та щеплення — в одному місці.</p>
          <ul className="login-chips">
            <li>
              <img src={chipCalendar} alt="" />
              Запис онлайн 24/7
            </li>
            <li>
              <img src={chipPill} alt="" />
              Графік лікування
            </li>
            <li>
              <img src={chipBell} alt="" />
              Нагадування про ліки
            </li>
          </ul>
        </div>

        <form className="login-card appear" onSubmit={handleSubmit}>
          <h2 className="display">{registering ? 'Реєстрація' : 'Вітаємо знову!'}</h2>
          <p className="small muted">
            {registering
              ? 'Створіть кабінет власника, щоб записувати улюбленців на прийом'
              : 'Увійдіть, щоб керувати записами та лікуванням ваших улюбленців'}
          </p>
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
          {hint && <p className="small muted">{hint}</p>}
          {error && (
            <p className="small error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? 'Зачекайте…' : registering ? 'Створити кабінет' : 'Увійти'}
          </button>
          <div className="login-switch">
            <img src={dog} alt="" />
            <div>
              <strong>{registering ? 'Вже з нами?' : 'Вперше тут?'}</strong>
              <span className="small">{registering ? 'тоді просто увійдіть' : 'за 1 хвилину'}</span>
            </div>
            <button type="button" className="btn btn-accent" onClick={toggleMode}>
              {registering ? 'Вхід' : 'Реєстрація'}
            </button>
          </div>
          <p className="small muted">Демо: owner@ / vet@ / admin@example.com</p>
        </form>
      </div>
      <footer className="login-info">
        <span>м. Львів, вул. Зелена, 12</span>
        <span>Пн–Сб 9:00–18:00</span>
        <span>+38 (032) 123-45-67</span>
      </footer>
    </main>
  )
}
