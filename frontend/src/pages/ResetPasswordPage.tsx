import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import * as auth from '../api/auth'
import { ApiError } from '../api/client'
import { ForgotPassword } from '../components/ForgotPassword'
import { Logo } from '../components/Logo'
import { MIN_PASSWORD, newPasswordError, tokenFromHash } from '../components/passwordRules'
import '../styles/landing.css'
import '../styles/layout.css'
import '../styles/login.css'
import { Footer } from './landing/Footer'

type Stage = 'form' | 'done' | 'invalid' | 'resend'

/** Публічна сторінка: новий пароль за посиланням із листа. */
export default function ResetPasswordPage() {
  const [token] = useState(() => tokenFromHash(window.location.hash))
  const [stage, setStage] = useState<Stage>(token ? 'form' : 'invalid')

  useEffect(() => {
    // токен — лише в пам'яті: прибираємо з адресного рядка й історії
    if (window.location.hash) window.history.replaceState(window.history.state, '', window.location.pathname)
    const title = document.title
    document.title = 'Новий пароль — VetConnect'
    return () => void (document.title = title)
  }, [])

  return (
    <div className="landing l-page">
      <header className="l-header solid">
        <Link className="l-logo" to="/" aria-label="VetConnect: на головну"><Logo accent /></Link>
        <Link className="btn l-outline l-home" to="/">На головну</Link>
      </header>
      <main className="l-reset">
        <div className="login-card lift--static">
          <h1 className="l-reset-title">{stage === 'done' ? 'Пароль змінено' : stage === 'resend' ? 'Відновлення пароля' : 'Новий пароль'}</h1>
          {stage === 'form' && <NewPasswordForm token={token} onDone={() => setStage('done')} onInvalid={() => setStage('invalid')} />}
          {stage === 'done' && (
            <>
              <p role="status">Тепер увійдіть із новим паролем. На всіх пристроях, де був відкритий кабінет, потрібно увійти знову.</p>
              <Link className="btn btn-primary" to="/login">Увійти</Link>
            </>
          )}
          {stage === 'invalid' && (
            <>
              <p role="alert">{token ? 'Посилання недійсне: воно застаріло або вже використане.' : 'У посиланні немає коду відновлення. Відкрийте посилання з листа повністю.'}</p>
              <p className="small muted">Посилання діє 30 хвилин і лише один раз. Можна отримати нове.</p>
              <button type="button" className="btn btn-primary" onClick={() => setStage('resend')}>Надіслати ще раз</button>
            </>
          )}
          {stage === 'resend' && <ForgotPassword />}
        </div>
      </main>
      <Footer />
    </div>
  )
}

function NewPasswordForm({ token, onDone, onInvalid }: { token: string; onDone: () => void; onInvalid: () => void }) {
  const id = useId()
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [errors, setErrors] = useState<{ password?: string; repeat?: string; form?: string }>({})
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found: typeof errors = {}
    const passwordError = newPasswordError(password)
    if (passwordError) found.password = passwordError
    if (!repeat) found.repeat = 'Повторіть новий пароль'
    else if (!passwordError && repeat !== password) found.repeat = 'Паролі не збігаються'
    setErrors(found)
    if (found.password || found.repeat) {
      event.currentTarget.querySelector<HTMLInputElement>(`#${CSS.escape(found.password ? `${id}-p` : `${id}-r`)}`)?.focus()
      return
    }
    setSaving(true)
    try {
      await auth.confirmPasswordReset(token, password)
      onDone()
    } catch (err) {
      // 422 з текстом — посилання недійсне (пароль уже перевірено вище тими самими правилами)
      if (err instanceof ApiError && err.status === 422 && err.message.startsWith('Посилання')) onInvalid()
      else setErrors({ form: err instanceof Error ? err.message : 'Не вдалося змінити пароль' })
      setSaving(false)
    }
  }

  const describe = (key: 'p' | 'r', error?: string, hint?: boolean) =>
    [hint && `${id}-${key}-hint`, error && `${id}-${key}-error`].filter(Boolean).join(' ') || undefined

  return (
    <form className="column" noValidate onSubmit={submit}>
      <div className="field">
        <label htmlFor={`${id}-p`}>Новий пароль</label>
        <input id={`${id}-p`} type="password" autoComplete="new-password" required value={password} aria-invalid={errors.password ? true : undefined} aria-describedby={describe('p', errors.password, true)} onChange={(e) => (setPassword(e.target.value), setErrors({ ...errors, password: undefined, form: undefined }))} />
        <span className="small muted" id={`${id}-p-hint`}>Щонайменше {MIN_PASSWORD} символів</span>
        {errors.password && <span className="small error" id={`${id}-p-error`} role="alert">{errors.password}</span>}
      </div>
      <div className="field">
        <label htmlFor={`${id}-r`}>Повторіть новий пароль</label>
        <input id={`${id}-r`} type="password" autoComplete="new-password" required value={repeat} aria-invalid={errors.repeat ? true : undefined} aria-describedby={describe('r', errors.repeat)} onChange={(e) => (setRepeat(e.target.value), setErrors({ ...errors, repeat: undefined, form: undefined }))} />
        {errors.repeat && <span className="small error" id={`${id}-r-error`} role="alert">{errors.repeat}</span>}
      </div>
      {errors.form && <p className="small error" role="alert">{errors.form}</p>}
      <button className="btn btn-primary" disabled={saving}>{saving ? 'Збереження…' : 'Зберегти пароль'}</button>
    </form>
  )
}
