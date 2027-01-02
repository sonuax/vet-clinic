import { useCallback, useEffect, useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import type { Role, User } from '../../api/auth'
import { SPECIES_GROUPS } from '../../api/clinic'
import { fetchAffected, type Affected } from '../../api/schedule'
import search_ from '../../assets/search.svg'
import { BlockedVetVisits } from '../../components/admin/BlockedVetVisits'
import { DeletionRequests } from '../../components/admin/DeletionRequests'
import { Drawer } from '../../components/admin/Drawer'
import { Pager } from '../../components/admin/Pager'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortQuery, type Sort } from '../../components/admin/sorting'
import { notifyAffectedChanged } from '../../components/useAffectedCount'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/schedule.css'
import '../../styles/vet.css'
import { initials, plural } from '../owner/schedule'

const PAGE = 10
const ROLES: [Role | '', string][] = [
  ['', 'Усі'],
  ['OWNER', 'Власники'],
  ['VET', 'Лікарі'],
  ['ADMIN', 'Адміністратори'],
]
const COLUMNS = { '--cols': 'minmax(0,2fr) minmax(0,1fr) 130px 190px 150px' } as React.CSSProperties
const SORT_COLUMNS: SortColumn<api.UserSort>[] = [
  { key: 'name', label: 'Користувач' },
  { key: 'phone', label: 'Телефон' },
  { key: 'role', label: 'Роль' },
  { key: 'access', label: 'Доступ' },
  { label: '' },
]
const ROLE_LABEL: Record<Role, string> = { OWNER: 'Власник', VET: 'Лікар', ADMIN: 'Адміністратор' }

/** Стан доступу: сам власник деактивував, дані стерто чи заблокував адміністратор */
const access = (user: User) =>
  user.anonymized_at ? 'Знеособлений' : user.deactivated_at ? 'Деактивовано власником' : user.is_active ? 'Активний' : 'Заблокований'

/** «Користувачі»: пошук, фільтр за роллю, створення лікаря, блокування, запити на видалення даних. */
export default function UsersPage() {
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const [page, setPage] = useState(0)
  const [sort, setSort] = useState<Sort<api.UserSort> | null>(null)
  const [data, setData] = useState<{ items: User[]; total: number } | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<User | 'new' | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const [requests, setRequests] = useState<api.DeletionRequest[]>([])
  const [message, setMessage] = useState('')
  const [blocked, setBlocked] = useState<{ vet: User; items: Affected[] } | null>(null)

  const loadRequests = useCallback(() => api.fetchDeletionRequests().then(setRequests).catch((err) => setError(err.message)), [])
  useEffect(() => {
    loadRequests()
  }, [loadRequests])

  const load = useCallback(() => {
    return api
      .fetchUsers({ search: search.trim(), role, limit: PAGE, offset: page * PAGE, ...sortQuery(sort) })
      .then((result) => (setData(result), setError('')))
      .catch((err) => setError(err.message))
  }, [search, role, page, sort])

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
      if (user.role === 'VET') {
        // майбутні прийоми заблокованого лікаря треба передати чи скасувати
        const items = user.is_active ? await fetchAffected(user.id) : []
        if (items.length) setBlocked({ vet: user, items })
        notifyAffectedChanged()
      }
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
        <button className="btn btn-primary" onClick={() => setEditing('new')}>Додати лікаря</button>
      </div>
      <p className="muted">{data.total} {plural(data.total, 'користувач', 'користувачі', 'користувачів')}</p>
      {message && <p className="notice small" role="status">{message}</p>}
      <DeletionRequests items={requests} onDone={(text) => (setMessage(text), loadRequests(), load())} />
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
        <div className="filter-row" role="group" aria-label="Роль">
          {ROLES.map(([value, label]) => (
            <button key={label} className="filter" aria-pressed={role === value} onClick={() => (setRole(value), setPage(0))}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        {/* нове сортування — з першої сторінки, пошук і роль лишаються */}
        <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={(next) => (setSort(next), setPage(0))} style={COLUMNS} />
        <ul className="lined">
          {data.items.map((user) => (
            <li key={user.id} className={user.is_active ? undefined : 'a-off'}>
              <div className="a-row" style={COLUMNS}>
                <span className="a-person">
                  <span className="avatar">{initials(user.full_name)}</span>
                  <span>
                    <strong>{user.full_name}</strong>
                    {user.role === 'VET' && user.specialization && <span className="small">{user.specialization}</span>}
                    <span className="small muted">{user.email}</span>
                  </span>
                </span>
                <span className="small" data-label="Телефон">{user.phone ?? '—'}</span>
                <span><span className="status-tag soft">{ROLE_LABEL[user.role]}</span></span>
                <span><span className={`status-tag ${user.is_active ? 'st-COMPLETED' : 'st-NO_SHOW'}`}>{access(user)}</span></span>
                <span className="a-actions">
                  {user.role === 'VET' && <button className="btn btn-secondary a-small" onClick={() => setEditing(user)}>Змінити</button>}
                  {!user.anonymized_at && (
                    <button
                      className="btn btn-secondary a-small"
                      disabled={busy === user.id || (user.role === 'ADMIN' && user.is_active)}
                      title={user.role === 'ADMIN' && user.is_active ? 'Адміністратора не можна заблокувати' : undefined}
                      onClick={() => toggle(user)}
                    >
                      {user.is_active ? 'Заблокувати' : user.deactivated_at ? 'Відновити' : 'Розблокувати'}
                    </button>
                  )}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {data.items.length === 0 && <p className="muted">Нікого не знайдено.</p>}
      <Pager page={page} size={PAGE} total={data.total} shown={data.items.length} onPage={setPage} />
      {blocked && <BlockedVetVisits vet={blocked.vet} initial={blocked.items} onClose={() => setBlocked(null)} />}
      {editing && <EditVet vet={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={load} />}
    </div>
  )
}

function EditVet({ vet, onClose, onSaved }: { vet: User | null; onClose: () => void; onSaved: () => void }) {
  return (
    <Drawer title={vet ? 'Змінити лікаря' : 'Новий лікар'} onClose={onClose}>
      {(close) => <VetForm vet={vet} close={close} onSaved={onSaved} />}
    </Drawer>
  )
}

/** Створення й редагування лікаря: контакти, спеціалізація, послуги (галочки) і види тварин. */
function VetForm({ vet, close, onSaved }: { vet: User | null; close: () => void; onSaved: () => void }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [services, setServices] = useState<api.AdminService[] | null>(null)
  const [serviceIds, setServiceIds] = useState<number[]>(vet?.service_ids ?? [])
  const [species, setSpecies] = useState<string[]>(vet?.vet_species ?? [])

  useEffect(() => {
    api.fetchAllServices().then((list) => setServices(list.filter((item) => item.record_type !== 'HOSPITAL' && (item.is_active || serviceIds.includes(item.id))))).catch((err) => setError(err.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const toggle = <T,>(list: T[], value: T) => (list.includes(value) ? list.filter((item) => item !== value) : [...list, value])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const profile = { specialization: text('specialization') || null, service_ids: serviceIds, vet_species: species }
    setSaving(true)
    setError('')
    try {
      if (vet) await api.updateVet(vet.id, { ...profile, full_name: text('name'), ...(text('phone') && { phone: text('phone') }) })
      else
        await api.createVet({
          ...profile,
          full_name: text('name'),
          email: text('email'),
          phone: text('phone') || undefined,
          password: String(form.get('password') ?? ''),
        })
      onSaved()
      close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти лікаря')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      <label className="field">
        Повне ім’я
        <input name="name" required maxLength={255} autoComplete="off" defaultValue={vet?.full_name ?? ''} />
      </label>
      {!vet && (
        <label className="field">
          Email
          <input name="email" type="email" required maxLength={255} autoComplete="off" />
        </label>
      )}
      <label className="field">
        Телефон
        <input name="phone" type="tel" maxLength={32} autoComplete="off" defaultValue={vet?.phone ?? ''} />
      </label>
      {!vet && (
        <label className="field">
          Пароль (від 8 символів)
          <input name="password" type="password" required minLength={8} maxLength={72} autoComplete="new-password" />
        </label>
      )}
      <label className="field">
        Спеціалізація
        <input name="specialization" maxLength={100} placeholder="Наприклад, Терапевт" defaultValue={vet?.specialization ?? ''} />
      </label>
      <fieldset className="a-group">
        <legend>Послуги, які надає</legend>
        {!services && <span className="small muted">Завантаження…</span>}
        {services?.map((service) => (
          <label key={service.id} className="a-check">
            <input type="checkbox" checked={serviceIds.includes(service.id)} onChange={() => setServiceIds(toggle(serviceIds, service.id))} />
            <span>{service.name}{service.is_active ? '' : ' (вимкнена)'}</span>
          </label>
        ))}
        {services && serviceIds.length === 0 && <span className="small muted">Без послуг лікар не з’явиться у формі запису.</span>}
      </fieldset>
      <fieldset className="a-group">
        <legend>Види тварин</legend>
        {SPECIES_GROUPS.map((group) => (
          <label key={group} className="a-check">
            <input type="checkbox" checked={species.includes(group)} onChange={() => setSpecies(toggle(species, group))} />
            <span>{group[0].toUpperCase() + group.slice(1)}</span>
          </label>
        ))}
        <span className="small muted">{species.length === 0 ? 'Нічого не обрано: лікар приймає всі види.' : 'Лікар приймає лише обрані види.'}</span>
      </fieldset>
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
        <button className="btn btn-primary" disabled={saving}>{vet ? 'Зберегти' : 'Створити лікаря'}</button>
      </div>
    </form>
  )
}
