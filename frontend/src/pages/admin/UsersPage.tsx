import { useCallback, useEffect, useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import type { Role, User } from '../../api/auth'
import search_ from '../../assets/search.svg'
import { Drawer } from '../../components/admin/Drawer'
import { Pager } from '../../components/admin/Pager'
import { useAuth } from '../../context/AuthContext'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { initials, plural } from '../owner/schedule'

const PAGE = 10
const ROLES: [Role | '', string][] = [
  ['', 'Усі'],
  ['OWNER', 'Власники'],
  ['VET', 'Лікарі'],
  ['ADMIN', 'Адміністратори'],
]
const ROLE_LABEL: Record<Role, string> = { OWNER: 'Власник', VET: 'Лікар', ADMIN: 'Адміністратор' }

/** «Користувачі»: пошук, фільтр за роллю, створення лікаря, блокування. */
export default function UsersPage() {
  const selfId = useAuth().user?.id
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const [page, setPage] = useState(0)
  const [data, setData] = useState<{ items: User[]; total: number } | null>(null)
  const [error, setError] = useState('')
  const [creating, setCreating] = useState(false)
  const [busy, setBusy] = useState<number | null>(null)

  const load = useCallback(() => {
    return api
      .fetchUsers({ search: search.trim(), role, limit: PAGE, offset: page * PAGE })
      .then((result) => (setData(result), setError('')))
      .catch((err) => setError(err.message))
  }, [search, role, page])

  useEffect(() => {
    // пауза, щоб не слати запит на кожну літеру
    const timer = setTimeout(load, 250)
    return () => clearTimeout(timer)
  }, [load])

  async function toggle(user: User) {
    setBusy(user.id)
    setError('')
    try {
      await api.setUserActive(user.id, !user.is_active)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити доступ')
    } finally {
      setBusy(null)
    }
  }

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Користувачі</h1>
        <button className="btn btn-primary" onClick={() => setCreating(true)}>Додати лікаря</button>
      </div>
      <p className="muted">{data.total} {plural(data.total, 'користувач', 'користувачі', 'користувачів')}</p>
      <div className="filters">
        <label className="search-box">
          <img src={search_} alt="" />
          <input
            type="search"
            aria-label="Пошук користувача"
            placeholder="Ім’я або email…"
            maxLength={100}
            value={search}
            onChange={(e) => (setSearch(e.target.value), setPage(0))}
          />
        </label>
        {ROLES.map(([value, label]) => (
          <button key={label} className="filter" aria-pressed={role === value} onClick={() => (setRole(value), setPage(0))}>
            {label}
          </button>
        ))}
      </div>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        <div className="a-row a-head small muted" style={{ '--cols': 'minmax(0,2fr) minmax(0,1.2fr) 130px 130px 150px' } as React.CSSProperties} aria-hidden="true">
          <span>Користувач</span>
          <span>Телефон</span>
          <span>Роль</span>
          <span>Доступ</span>
          <span />
        </div>
        <ul className="lined">
          {data.items.map((user) => (
            <li key={user.id} className={user.is_active ? undefined : 'a-off'}>
              <div className="a-row" style={{ '--cols': 'minmax(0,2fr) minmax(0,1.2fr) 130px 130px 150px' } as React.CSSProperties}>
                <span className="a-person">
                  <span className="avatar">{initials(user.full_name)}</span>
                  <span>
                    <strong>{user.full_name}</strong>
                    <span className="small muted">{user.email}</span>
                  </span>
                </span>
                <span className="small" data-label="Телефон">{user.phone ?? '—'}</span>
                <span><span className="status-tag soft">{ROLE_LABEL[user.role]}</span></span>
                <span><span className={`status-tag ${user.is_active ? 'st-COMPLETED' : 'st-NO_SHOW'}`}>{user.is_active ? 'Активний' : 'Заблокований'}</span></span>
                <span className="a-actions">
                  <button
                    className="btn btn-secondary a-small"
                    disabled={busy === user.id || user.id === selfId}
                    title={user.id === selfId ? 'Не можна заблокувати власний обліковий запис' : undefined}
                    onClick={() => toggle(user)}
                  >
                    {user.is_active ? 'Заблокувати' : 'Розблокувати'}
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {data.items.length === 0 && <p className="muted">Нікого не знайдено.</p>}
      <Pager page={page} size={PAGE} total={data.total} shown={data.items.length} onPage={setPage} />
      {creating && <NewVet onClose={() => setCreating(false)} onSaved={load} />}
    </div>
  )
}

function NewVet({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  return <Drawer title="Новий лікар" onClose={onClose}>{(close) => <VetForm close={close} onSaved={onSaved} />}</Drawer>
}

function VetForm({ close, onSaved }: { close: () => void; onSaved: () => void }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    setSaving(true)
    setError('')
    try {
      await api.createVet({
        full_name: text('name'),
        email: text('email'),
        phone: text('phone') || undefined,
        password: String(form.get('password') ?? ''),
      })
      onSaved()
      close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося створити лікаря')
      setSaving(false)
    }
  }

  return (
      <form className="column" onSubmit={submit}>
        <label className="field">
          Повне ім’я
          <input name="name" required maxLength={255} autoComplete="off" />
        </label>
        <label className="field">
          Email
          <input name="email" type="email" required maxLength={255} autoComplete="off" />
        </label>
        <label className="field">
          Телефон
          <input name="phone" type="tel" maxLength={32} autoComplete="off" />
        </label>
        <label className="field">
          Пароль (від 8 символів)
          <input name="password" type="password" required minLength={8} maxLength={72} autoComplete="new-password" />
        </label>
        {error && <p className="small error" role="alert">{error}</p>}
        <div className="form-actions">
          <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
          <button className="btn btn-primary" disabled={saving}>Створити лікаря</button>
        </div>
      </form>
  )
}
