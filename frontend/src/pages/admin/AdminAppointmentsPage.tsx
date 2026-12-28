import { useEffect, useState } from 'react'
import * as api from '../../api/admin'
import { fetchVetNames } from '../../api/clinic'
import { Pager } from '../../components/admin/Pager'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortQuery, type Sort } from '../../components/admin/sorting'
import { StatusTag, STATUS_LABEL } from '../../components/admin/StatusTag'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { fullDate, timeLabel } from '../owner/schedule'

const PAGE = 15
const COLUMNS = { '--cols': '150px minmax(0,1fr) minmax(0,1.2fr) minmax(0,1.2fr) minmax(0,1.2fr) 130px' } as React.CSSProperties
const SORT_COLUMNS: SortColumn<api.AppointmentSort>[] = [
  { key: 'date', label: 'Дата і час' },
  { key: 'pet', label: 'Тварина' },
  { key: 'owner', label: 'Власник' },
  { key: 'vet', label: 'Лікар' },
  { key: 'service', label: 'Послуга' },
  { key: 'status', label: 'Статус' },
]
const EMPTY: api.AppointmentFilters = { date_from: '', date_to: '', vet_id: '', status: '' }

/** «Прийоми»: усі прийоми клініки з фільтрами за датою, лікарем і статусом. */
export default function AdminAppointmentsPage() {
  const [filters, setFilters] = useState(EMPTY)
  const [page, setPage] = useState(0)
  const [sort, setSort] = useState<Sort<api.AppointmentSort> | null>(null)
  const [data, setData] = useState<{ items: api.AdminAppointment[]; total: number } | null>(null)
  const [vets, setVets] = useState<{ id: number; full_name: string }[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    fetchVetNames().then(setVets).catch(() => undefined)
  }, [])

  const wrongRange = filters.date_from !== '' && filters.date_to !== '' && filters.date_to < filters.date_from

  useEffect(() => {
    if (wrongRange) return
    let cancelled = false
    api
      .fetchAppointments(filters, PAGE, page * PAGE, sortQuery(sort))
      .then((result) => !cancelled && (setData(result), setError('')))
      .catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [filters, page, sort, wrongRange])

  const change = (patch: Partial<api.AppointmentFilters>) => (setFilters({ ...filters, ...patch }), setPage(0))
  const dirty = Object.values(filters).some(Boolean)

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Прийоми</h1>
        <span className="muted">{data.total} у списку</span>
      </div>
      <div className="a-filters">
        <label className="field">
          Від
          <input type="date" value={filters.date_from} max={filters.date_to || undefined} onChange={(e) => change({ date_from: e.target.value })} />
        </label>
        <label className="field">
          До
          <input type="date" value={filters.date_to} min={filters.date_from || undefined} onChange={(e) => change({ date_to: e.target.value })} />
        </label>
        <label className="field">
          Лікар
          <select value={filters.vet_id} onChange={(e) => change({ vet_id: e.target.value })}>
            <option value="">Усі лікарі</option>
            {vets.map((vet) => (
              <option key={vet.id} value={vet.id}>{vet.full_name}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Статус
          <select value={filters.status} onChange={(e) => change({ status: e.target.value as api.Status | '' })}>
            <option value="">Усі статуси</option>
            {(Object.keys(STATUS_LABEL) as api.Status[]).map((value) => (
              <option key={value} value={value}>{STATUS_LABEL[value]}</option>
            ))}
          </select>
        </label>
        {dirty && <button className="btn btn-secondary" onClick={() => (setFilters(EMPTY), setPage(0))}>Скинути</button>}
      </div>
      {wrongRange && <p className="small error" role="alert">Кінець періоду раніше за початок.</p>}
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        {/* нове сортування — з першої сторінки, фільтри лишаються */}
        <SortHeader columns={SORT_COLUMNS} sort={sort} onSort={(next) => (setSort(next), setPage(0))} style={COLUMNS} />
        <ul className="lined">
          {data.items.map((item) => {
            const start = new Date(item.starts_at)
            return (
              <li key={item.id}>
                <div className="a-row" style={COLUMNS}>
                  <span className="small">{fullDate(start)} · {timeLabel(start)}</span>
                  <strong className="small">{item.pet_name}</strong>
                  <span className="small" data-label="Власник">{item.owner_name}</span>
                  <span className="small" data-label="Лікар">{item.vet_name}</span>
                  <span className="small" data-label="Послуга">{item.service_name ?? '—'}</span>
                  <span><StatusTag status={item.status} /></span>
                </div>
              </li>
            )
          })}
        </ul>
      </div>
      {data.items.length === 0 && <p className="muted">Прийомів за цими умовами немає.</p>}
      <Pager page={page} size={PAGE} total={data.total} shown={data.items.length} onPage={setPage} />
    </div>
  )
}
