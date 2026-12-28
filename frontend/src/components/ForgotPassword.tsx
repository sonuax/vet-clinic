import { useId, useState, type FormEvent } from 'react'
import * as auth from '../api/auth'
import '../styles/login.css'
import '../styles/pages.css'

/** Запит листа для відновлення пароля: на формі входу (у бічній панелі) і на сторінці /reset-password. */
export function ForgotPassword({ initialEmail = '', onDone }: { initialEmail?: string; onDone?: () => void }) {
  const id = useId()
  const [email, setEmail] = useState(initialEmail)
  const [error, setError] = useState('')
  const [sent, setSent] = useState('')
  const [sending, setSending] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const input = event.currentTarget.elements.namedItem('email') as HTMLInputElement
    if (!email.trim()) return setError('Вкажіть email'), input.focus()
    if (input.validity.typeMismatch) return setError('Перевірте адресу: має бути схоже на name@example.com'), input.focus()
    setSending(true)
    try {
      setSent((await auth.requestPasswordReset(email.trim())).detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося надіслати лист')
    } finally {
      setSending(false)
    }
  }

  if (sent) {
    return (
      <div className="column">
        <p role="status">{sent}.</p>
        <p className="small muted">Не бачите листа? Перевірте папку «Спам» або надішліть ще раз за хвилину.</p>
        {onDone && <div className="form-actions"><button type="button" className="btn btn-primary" onClick={onDone}>Зрозуміло</button></div>}
      </div>
    )
  }
  return (
    <form className="column" noValidate onSubmit={submit}>
      <p className="small muted">Вкажіть email акаунта, і ми надішлемо посилання, щоб задати новий пароль.</p>
      <div className="field">
        <label htmlFor={id}>Email</label>
        <input id={id} name="email" type="email" autoComplete="email" autoFocus required value={email} aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-error` : undefined} onChange={(e) => (setEmail(e.target.value), setError(''))} />
        {error && <span className="small error" id={`${id}-error`} role="alert">{error}</span>}
      </div>
      <div className="form-actions">
        <button className="btn btn-primary" disabled={sending}>{sending ? 'Надсилаємо…' : 'Надіслати посилання'}</button>
      </div>
    </form>
  )
}
