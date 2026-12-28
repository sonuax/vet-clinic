import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import * as auth from '../api/auth'
import { Drawer } from '../components/admin/Drawer'
import { PasswordChange } from '../components/PasswordChange'
import { useAuth } from '../context/AuthContext'
import '../styles/account.css'
import '../styles/owner.css'
import '../styles/pages.css'
import { longDate } from './owner/schedule'

/** «Профіль» (усі ролі): контакти й зміна пароля; у власника ще деактивація акаунта й запит на видалення даних. */
export default function ProfilePage() {
  const { user, setUser, logout } = useAuth()
  const [open, setOpen] = useState<'deactivate' | 'delete' | null>(null)
  const [closed, setClosed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!user) return null

  async function withdraw() {
    setBusy(true)
    setError('')
    try {
      setUser(await auth.withdrawDeletion())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося відкликати запит')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page account">
      <h1 className="display page-title">Профіль</h1>
      <dl className="account-facts">
        <div><dt>Ім’я</dt><dd>{user.full_name}</dd></div>
        <div><dt>Email</dt><dd>{user.email}</dd></div>
        <div><dt>Телефон</dt><dd>{user.phone ?? '—'}</dd></div>
        {user.role === 'VET' && user.specialization && <div><dt>Спеціалізація</dt><dd>{user.specialization}</dd></div>}
      </dl>
      {user.role === 'OWNER' && <p className="small muted">Куди надсилати нагадування, налаштовується на сторінці <Link className="account-link" to="/owner/reminders">«Нагадування»</Link>.</p>}

      <PasswordChange email={user.email} />

      {user.role === 'OWNER' && (
        <>
        <section className="account-row">
          <div>
            <h2 className="block-title">Деактивувати акаунт</h2>
            <p className="small muted">Вхід буде закрито, майбутні прийоми скасовано, нагадування вимкнено. Дані лишаться, тож адміністратор клініки зможе відновити акаунт.</p>
          </div>
          <button className="btn btn-secondary" onClick={() => setOpen('deactivate')}>Деактивувати акаунт</button>
        </section>

        <section className="account-row">
          <div>
            <h2 className="block-title">Видалити мої дані</h2>
            {user.deletion_requested_at ? (
              <p className="small">Запит надіслано {longDate(new Date(user.deletion_requested_at))}. Після обробки адміністратором увійти в акаунт буде неможливо.</p>
            ) : (
              <p className="small muted">Адміністратор назавжди зітре ваше ім’я, email, телефон і Telegram. Історія лікування лишиться в клініці без ваших особистих даних. <Link className="account-link" to="/privacy">Докладніше</Link></p>
            )}
            {error && <p className="small error" role="alert">{error}</p>}
          </div>
          {user.deletion_requested_at
            ? <button className="btn btn-secondary" disabled={busy} onClick={withdraw}>Відкликати запит</button>
            : <button className="btn btn-secondary" onClick={() => setOpen('delete')}>Видалити мої дані</button>}
        </section>
        </>
      )}

      {open === 'deactivate' && (
        <Drawer title={closed ? 'Акаунт деактивовано' : 'Деактивувати акаунт?'} onClose={() => (closed ? logout() : setOpen(null))}>
          {(close) => closed ? (
            <div className="column">
              <p>Майбутні прийоми скасовано, нагадування вимкнено. Щоб відновити акаунт, зверніться до адміністратора клініки.</p>
              <div className="form-actions"><button className="btn btn-primary" onClick={close}>На головну</button></div>
            </div>
          ) : (
            <PasswordForm label="Деактивувати акаунт" close={close} onSubmit={(password) => auth.deactivate(password).then(() => setClosed(true))}>
              <ul className="account-list">
                <li>усі майбутні прийоми буде скасовано, лікарі отримають сповіщення;</li>
                <li>ви вийдете з акаунта на всіх пристроях;</li>
                <li>Telegram буде відв’язано, нагадування не надходитимуть.</li>
              </ul>
              <p className="small muted">Відновити акаунт може адміністратор клініки. Скасовані прийоми не повернуться.</p>
            </PasswordForm>
          )}
        </Drawer>
      )}
      {open === 'delete' && (
        <Drawer title="Видалити мої дані?" onClose={() => setOpen(null)}>
          {(close) => (
            <PasswordForm label="Надіслати запит" close={close} onSubmit={(password) => auth.requestDeletion(password).then((fresh) => (setUser(fresh), close()))}>
              <p>Адміністратор отримає запит і зітре ваші ім’я, email, телефон і Telegram. Після цього увійти чи відновити акаунт не можна.</p>
              <p className="small muted">Картки тварин, прийоми й медичні записи лишаться в клініці без ваших контактів. Заплановані прийоми не скасовуються: якщо вони не потрібні, спершу скасуйте їх у «Записах». До обробки запит можна відкликати.</p>
            </PasswordForm>
          )}
        </Drawer>
      )}
    </div>
  )
}

function PasswordForm({ label, close, onSubmit, children }: { label: string; close: () => void; onSubmit: (password: string) => Promise<unknown>; children: ReactNode }) {
  const [password, setPassword] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await onSubmit(password)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося виконати дію')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      {children}
      <label className="field">
        Ваш пароль
        <input type="password" required autoComplete="current-password" aria-invalid={error ? true : undefined} value={password} onChange={(e) => (setPassword(e.target.value), setError(''))} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Не зараз</button>
        <button className="btn btn-accent" disabled={saving}>{label}</button>
      </div>
    </form>
  )
}
