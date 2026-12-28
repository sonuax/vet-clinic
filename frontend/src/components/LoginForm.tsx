import { useEffect, useId, useState, type InputHTMLAttributes, type ReactNode, type Ref, type SubmitEvent } from 'react'
import { createPortal } from 'react-dom'
import * as authApi from '../api/auth'
import { ApiError } from '../api/client'
import dog from '../assets/pet-dog.png'
import { useAuth } from '../context/AuthContext'
import { Drawer } from './admin/Drawer'
import { ForgotPassword } from './ForgotPassword'
import '../styles/login.css'

interface Props {
  registering: boolean
  onRegistering: (registering: boolean) => void
  /** поле email: сюди сторінка ставить фокус */
  emailRef: Ref<HTMLInputElement>
  className?: string
  /** заголовок і пояснення над полями */
  children: ReactNode
}

type FieldName = 'name' | 'email' | 'password'
type Errors = Partial<Record<FieldName | 'form', string>>

const MIN_PASSWORD = 8
const REQUIRED: Record<FieldName, string> = { name: 'Вкажіть ім’я та прізвище', email: 'Вкажіть email', password: 'Вкажіть пароль' }

/** Перевіряє заповнені поля до запиту; повідомлення показуємо біля полів, а не підказками браузера */
function check(form: HTMLFormElement, registering: boolean): Errors {
  const errors: Errors = {}
  for (const input of form.querySelectorAll<HTMLInputElement>('input[name]')) {
    const name = input.name as FieldName
    if (!input.value.trim()) errors[name] = REQUIRED[name]
    else if (input.validity.typeMismatch) errors[name] = 'Перевірте адресу: має бути схоже на name@example.com'
  }
  if (registering && !errors.password && (form.elements.namedItem('password') as HTMLInputElement).value.length < MIN_PASSWORD) {
    errors.password = `Пароль має містити щонайменше ${MIN_PASSWORD} символів`
  }
  return errors
}

/** До якого поля належить відповідь сервера */
function serverErrors(error: unknown): Errors {
  const message = error instanceof Error ? error.message : 'Не вдалося увійти'
  const status = error instanceof ApiError ? error.status : 0
  return status === 401 ? { password: message } : status === 409 ? { email: message } : { form: message }
}

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  ref?: Ref<HTMLInputElement>
}

function Field({ label, error, ...input }: FieldProps) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} required aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-error` : undefined} {...input} />
      {error && <span className="small error" id={`${id}-error`} role="alert">{error}</span>}
    </div>
  )
}

/** Форма входу й реєстрації з перемикачем. Куди перейти далі, вирішує сторінка. */
export function LoginForm({ registering, onRegistering, emailRef, className = '', children }: Props) {
  const { login } = useAuth()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [errors, setErrors] = useState<Errors>({})
  const [forgot, setForgot] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  // помилка входу не стосується реєстрації й навпаки
  useEffect(() => setErrors({}), [registering])

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const show = (found: Errors) => {
      setErrors(found)
      const first = [...form.querySelectorAll<HTMLInputElement>('input[name]')].find((input) => found[input.name as FieldName])
      first?.focus()
    }
    const invalid = check(form, registering)
    if (Object.keys(invalid).length) return show(invalid)
    setErrors({})
    setSubmitting(true)
    try {
      if (registering) await authApi.register({ full_name: fullName, email, password })
      await login(email, password, remember)
    } catch (err) {
      show(serverErrors(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
    <form noValidate className={`login-card ${className}`} onSubmit={handleSubmit}>
      {children}
      {registering && (
        <Field label="Ім’я та прізвище" name="name" value={fullName} error={errors.name} autoComplete="name" onChange={(e) => {
          setFullName(e.target.value)
          setErrors({ ...errors, name: undefined })
        }} />
      )}
      <Field label="Email" ref={emailRef} name="email" type="email" value={email} error={errors.email} autoComplete="username" onChange={(e) => {
        setEmail(e.target.value)
        setErrors({ ...errors, email: undefined })
      }} />
      <Field label="Пароль" name="password" type="password" value={password} error={errors.password} autoComplete={registering ? 'new-password' : 'current-password'} onChange={(e) => {
        setPassword(e.target.value)
        setErrors({ ...errors, password: undefined })
      }} />
      <div className="login-row">
        <label className="remember small">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Запам’ятати мене
        </label>
        {!registering && (
          <button type="button" className="link-button" aria-haspopup="dialog" onClick={() => setForgot(true)}>
            Забули пароль?
          </button>
        )}
      </div>
      {errors.form && <p className="small error" role="alert">{errors.form}</p>}
      <button type="submit" className="btn btn-primary" disabled={submitting}>
        {submitting ? 'Зачекайте…' : registering ? 'Створити кабінет' : 'Увійти'}
      </button>
      <div className="login-switch">
        <img src={dog} alt="" />
        <div>
          <strong>{registering ? 'Вже маєте кабінет?' : 'Вперше тут?'}</strong>
          {!registering && <span className="small">Реєстрація займає хвилину</span>}
        </div>
        <button type="button" className="btn btn-accent" onClick={() => onRegistering(!registering)}>
          {registering ? 'Увійти' : 'Зареєструватися'}
        </button>
      </div>
    </form>
    {/* у body: поза формою входу (інакше форма листа вкладена) і поза стилями секцій лендингу */}
    {forgot && createPortal(
      <Drawer title="Відновлення пароля" onClose={() => setForgot(false)}>
        {(close) => <ForgotPassword initialEmail={email} onDone={close} />}
      </Drawer>,
      document.body,
    )}
    </>
  )
}
