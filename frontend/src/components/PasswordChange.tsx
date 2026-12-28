import { useId, useState, type FormEvent } from 'react'
import * as auth from '../api/auth'
import { ApiError, tokenStorage } from '../api/client'
import { checkPasswordChange, MIN_PASSWORD, serverPasswordError, type PasswordErrors, type PasswordFields } from './passwordRules'

const EMPTY: PasswordFields = { current: '', next: '', repeat: '' }

/** Блок «Змінити пароль» у профілі (усі ролі). Після зміни інші пристрої виходять, ця вкладка отримує новий токен. */
export function PasswordChange({ email }: { email: string }) {
  const [fields, setFields] = useState(EMPTY)
  const [errors, setErrors] = useState<PasswordErrors>({})
  const [saving, setSaving] = useState(false)
  const [done, setDone] = useState(false)

  function edit(name: keyof PasswordFields, value: string) {
    setFields({ ...fields, [name]: value })
    setErrors({ ...errors, [name]: undefined, form: undefined })
    setDone(false)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const found = checkPasswordChange(fields)
    setErrors(found)
    if (Object.keys(found).length) return
    setSaving(true)
    try {
      const { access_token } = await auth.changePassword(fields.current, fields.next)
      tokenStorage.replace(access_token)
      setFields(EMPTY)
      setDone(true)
    } catch (err) {
      setErrors(err instanceof ApiError && err.status === 422 ? serverPasswordError(err.message) : { form: err instanceof Error ? err.message : 'Не вдалося змінити пароль' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="account-row account-password">
      <div>
        <h2 className="block-title">Змінити пароль</h2>
        <p className="small muted">Після зміни на інших пристроях потрібно буде увійти знову.</p>
        <form className="account-form" onSubmit={submit} noValidate>
          {/* для менеджерів паролів: до якого акаунта належить пароль */}
          <input type="email" name="username" autoComplete="username" value={email} readOnly hidden />
          <PasswordInput label="Поточний пароль" autoComplete="current-password" value={fields.current} error={errors.current} onChange={(v) => edit('current', v)} />
          <PasswordInput label="Новий пароль" autoComplete="new-password" hint={`Щонайменше ${MIN_PASSWORD} символів`} value={fields.next} error={errors.next} onChange={(v) => edit('next', v)} />
          <PasswordInput label="Повторіть новий пароль" autoComplete="new-password" value={fields.repeat} error={errors.repeat} onChange={(v) => edit('repeat', v)} />
          {errors.form && <p className="small error" role="alert">{errors.form}</p>}
          {done && <p className="small account-done" role="status">Пароль змінено. На інших пристроях потрібно увійти знову.</p>}
          <div className="form-actions">
            <button className="btn btn-primary" disabled={saving}>{saving ? 'Збереження…' : 'Змінити пароль'}</button>
          </div>
        </form>
      </div>
    </section>
  )
}

interface InputProps {
  label: string
  autoComplete: string
  value: string
  error?: string
  hint?: string
  onChange: (value: string) => void
}

function PasswordInput({ label, autoComplete, value, error, hint, onChange }: InputProps) {
  const id = useId()
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className="account-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="password" required autoComplete={autoComplete} value={value} aria-invalid={error ? true : undefined} aria-describedby={described} onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="small muted" id={`${id}-hint`}>{hint}</span>}
      {error && <span className="small error" id={`${id}-error`} role="alert">{error}</span>}
    </div>
  )
}
