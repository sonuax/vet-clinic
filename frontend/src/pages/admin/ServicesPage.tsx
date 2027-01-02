import { useCallback, useEffect, useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import { HOSPITAL_TYPE_LABEL, RECORD_TYPES, type RecordType } from '../../api/clinic'
import { Drawer } from '../../components/admin/Drawer'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortRows, type Sort } from '../../components/admin/sorting'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { plural, price } from '../owner/schedule'

const COLUMNS = { '--cols': 'minmax(0,2fr) 120px 110px minmax(0,1fr) 230px' } as React.CSSProperties
type Key = 'name' | 'price' | 'duration' | 'status'
const SORT_COLUMNS: SortColumn<Key>[] = [
  { key: 'name', label: 'Назва' },
  { key: 'price', label: 'Ціна' },
  { key: 'duration', label: 'Тривалість' },
  { key: 'status', label: 'Статус' },
  { label: '' },
]
const statusLabel = (service: api.AdminService) => (service.is_active ? 'Активна' : 'Вимкнена')
/** список невеликий і приходить увесь, тож сортуємо на клієнті */
const sortValue = (service: api.AdminService, key: Key) =>
  key === 'name' ? service.name : key === 'price' ? Number(service.price) : key === 'duration' ? service.duration_minutes : statusLabel(service)

/** «Послуги»: створення, ціна й тривалість, вимкнення без видалення. */
export default function ServicesPage() {
  const [items, setItems] = useState<api.AdminService[] | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<api.AdminService | 'new' | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const [sort, setSort] = useState<Sort<Key> | null>(null)

  const load = useCallback(
    () =>
      api
        .fetchAllServices()
        .then((list) => (setItems(list), setError('')))
        .catch((err) => setError(err.message)),
    [],
  )
  useEffect(() => {
    load()
  }, [load])

  async function toggle(service: api.AdminService) {
    setBusy(service.id)
    setError('')
    try {
      await api.updateService(service.id, { is_active: !service.is_active })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити послугу')
    } finally {
      setBusy(null)
    }
  }

  if (!items) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>
  const active = items.filter((item) => item.is_active).length

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Послуги</h1>
        <button className="btn btn-primary" onClick={() => setEditing('new')}>Додати послугу</button>
      </div>
      <p className="muted">
        {active} {plural(active, 'активна', 'активні', 'активних')} із {items.length}. Вимкнена послуга зникає з форми запису, але лишається в історії прийомів.
      </p>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={setSort} style={COLUMNS} />
        <ul className="lined">
          {sortRows(items, sort, sortValue).map((service) => (
            <li key={service.id} className={service.is_active ? undefined : 'a-off'}>
              <div className="a-row" style={COLUMNS}>
                <strong>{service.name}</strong>
                <span data-label="Ціна"><strong>{price(service.price)}</strong>{service.record_type === 'HOSPITAL' && <span className="small muted"> / доба</span>}</span>
                <span className="small" data-label="Тривалість">{service.record_type === 'HOSPITAL' ? '—' : `${service.duration_minutes} хв`}</span>
                <span className="a-tags">
                  <span className={`status-tag ${service.is_active ? 'st-COMPLETED' : 'st-CANCELLED'}`}>{statusLabel(service)}</span>
                  <span className="status-tag">{service.record_type === 'HOSPITAL' ? HOSPITAL_TYPE_LABEL : RECORD_TYPES.find(([value]) => value === service.record_type)?.[1]}</span>
                  {service.requires_reason && <span className="status-tag">Потрібен опис</span>}
                </span>
                <span className="a-actions">
                  <button className="btn btn-secondary a-small" onClick={() => setEditing(service)}>Змінити</button>
                  <button className="btn btn-secondary a-small" disabled={busy === service.id} onClick={() => toggle(service)}>
                    {service.is_active ? 'Вимкнути' : 'Увімкнути'}
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {editing && (
        <Drawer title={editing === 'new' ? 'Нова послуга' : 'Змінити послугу'} onClose={() => setEditing(null)}>
          {(close) => <ServiceForm service={editing === 'new' ? null : editing} close={close} onSaved={load} />}
        </Drawer>
      )}
    </div>
  )
}

function ServiceForm({ service, close, onSaved }: { service: api.AdminService | null; close: () => void; onSaved: () => void }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  // стаціонар: ціна за добу, тривалість не використовується, тип не змінюється
  const hospital = service?.record_type === 'HOSPITAL'

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const data: api.ServiceInput = {
      name: String(form.get('name') ?? '').trim(),
      price: Number(form.get('price')),
      duration_minutes: hospital ? service!.duration_minutes : Number(form.get('duration')),
      requires_reason: hospital ? false : form.get('reason') === 'on',
      record_type: hospital ? 'HOSPITAL' : (String(form.get('record_type')) as RecordType),
    }
    setSaving(true)
    setError('')
    try {
      await (service ? api.updateService(service.id, data) : api.createService(data))
      onSaved()
      close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти послугу')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      <label className="field">
        Назва
        <input name="name" required maxLength={255} pattern=".*\S.*" defaultValue={service?.name ?? ''} />
      </label>
      <div className="field-pair">
        <label className="field">
          {hospital ? 'Ціна за добу, ₴' : 'Ціна, ₴'}
          <input name="price" type="number" required min="0" max="99999999" step="0.01" defaultValue={service?.price ?? ''} />
        </label>
        {!hospital && (
          <label className="field">
            Тривалість, хв
            <input name="duration" type="number" required min="1" max="1440" step="1" defaultValue={service?.duration_minutes ?? 30} />
          </label>
        )}
      </div>
      {hospital ? (
        <p className="small muted">
          Стаціонар призначає лікар у плані лікування, на прийом на нього не записуються. Нова ціна діє для наступних госпіталізацій: у поточних лишається ціна на момент госпіталізації.
        </p>
      ) : (
        <>
          <label className="field">
            Тип запису (форма «Завершити прийом»)
            <select name="record_type" defaultValue={service?.record_type ?? 'EXAM'}>
              {RECORD_TYPES.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="a-check">
            <input name="reason" type="checkbox" defaultChecked={service?.requires_reason ?? false} />
            <span>Під час запису просити описати, що турбує</span>
          </label>
        </>
      )}
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
        <button className="btn btn-primary" disabled={saving}>{service ? 'Зберегти' : 'Створити послугу'}</button>
      </div>
    </form>
  )
}
