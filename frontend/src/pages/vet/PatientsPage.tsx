import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/clinic'
import alert from '../../assets/patient-alert.svg'
import chevron from '../../assets/patient-chevron.svg'
import { PatientStatusLabel } from '../../components/PatientStatus'
import search_ from '../../assets/search.svg'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { fullDate, joinFilled, number, plural } from '../owner/schedule'
import { stayMoment } from '../../components/hospital'

/** Календар із хрестиком: остання неявка (окрема від трикутника алергії) */
function NoShowIcon() {
  return (
    <svg className="mark-icon no-show" width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="2.5" y="4" width="15" height="13.5" rx="3" />
      <path d="M2.5 8.5h15M6.5 2.5v3M13.5 2.5v3M7.8 11.6l4.4 4.4M12.2 11.6l-4.4 4.4" />
    </svg>
  )
}

/** Позначка-іконка: підказка (title) і текст для екранних читачів */
function Mark({ icon, label }: { icon: string | 'no-show'; label: string }) {
  return (
    <span className="mark" title={label}>
      {icon === 'no-show' ? <NoShowIcon /> : <img src={icon} alt="" />}
      <span className="sr-only">{label}</span>
    </span>
  )
}

const PAGE = 10
const FILTERS: [api.PatientFilter | null, string][] = [
  [null, 'Усі'],
  ['treatment', 'На лікуванні'],
  ['vaccination', 'Щеплення скоро'],
  ['cats', 'Коти'],
  ['dogs', 'Собаки'],
  ['birds', 'Птахи'],
]

/** «Пацієнти» за макетом «10». */
export default function PatientsPage() {
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<api.PatientFilter | null>(null)
  const [status, setStatus] = useState<api.PatientStatus | null>(null)
  const [page, setPage] = useState(0)
  const [data, setData] = useState<Awaited<ReturnType<typeof api.fetchPatients>> | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    // пауза, щоб не слати запит на кожну літеру
    const timer = setTimeout(() => {
      api
        .fetchPatients({ search: search.trim(), filter, status, limit: PAGE, offset: page * PAGE })
        .then((result) => !cancelled && (setData(result), setError('')))
        .catch((err) => !cancelled && setError(err.message))
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [search, filter, status, page])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const pages = Math.max(1, Math.ceil(data.total / PAGE))

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Пацієнти</h1>
        <span className="muted">
          {data.pets_total} {plural(data.pets_total, 'тварина', 'тварини', 'тварин')} · {data.owners_total}{' '}
          {plural(data.owners_total, 'власник', 'власники', 'власників')}
        </span>
      </div>
      <div className="filters">
        <label className="search-box">
          <img src={search_} alt="" />
          <input
            type="search"
            aria-label="Пошук пацієнта"
            placeholder="Кличка, власник або телефон…"
            maxLength={100}
            value={search}
            onChange={(e) => (setSearch(e.target.value), setPage(0))}
          />
        </label>
        <select
          aria-label="Статус пацієнта"
          value={status ?? ''}
          onChange={(e) => (setStatus((e.target.value || null) as api.PatientStatus | null), setPage(0))}
        >
          <option value="">Усі статуси</option>
          {(Object.keys(api.PATIENT_STATUSES) as api.PatientStatus[]).map((value) => (
            <option key={value} value={value}>{api.PATIENT_STATUSES[value]}</option>
          ))}
        </select>
        <div className="filter-row" role="group" aria-label="Фільтр пацієнтів">
          {FILTERS.map(([value, label]) => (
            <button key={label} className="filter" aria-pressed={filter === value} onClick={() => (setFilter(value), setPage(0))}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="small error" role="alert">{error}</p>}
      <div>
        <div className="patient patient-head small muted" aria-hidden="true">
          <span>Тварина</span>
          <span>Власник</span>
          <span>Останній візит</span>
          <span>Вага</span>
          <span>Статус</span>
        </div>
        <ul className="lined">
          {data.items.map(({ pet, last_visit: visit, vaccination_soon: due, last_no_show: noShow, status: state, hospital_since: hospital }) => (
            <li key={pet.id}>
              <Link className={`patient tap${state === 'DONE' ? ' patient-done' : ''}`} to={`/vet/records/${pet.id}`}>
                <span className="patient-pet">
                  <PetPhoto pet={pet} size={44} radius={999} />
                  <span>
                    <strong>
                      {pet.name}
                      {pet.allergies.length > 0 && <Mark icon={alert} label={`Є алергії: ${pet.allergies.join(', ')}`} />}
                      {noShow && <Mark icon="no-show" label="Остання неявка" />}
                    </strong>
                    <span className="small muted">{joinFilled([pet.species, pet.breed])}</span>
                  </span>
                </span>
                <span className="small">
                  <strong>{pet.owner.full_name}</strong>
                  {(pet.owner.phone ?? pet.owner.email) && <span className="muted">{pet.owner.phone ?? pet.owner.email}</span>}
                </span>
                <span className="small">
                  {visit ? `${fullDate(new Date(visit.starts_at))} · ${visit.service ?? 'прийом'}` : '—'}
                </span>
                <strong className="small">{pet.weight_kg ? `${number(pet.weight_kg)} кг` : '—'}</strong>
                <span className="patient-status">
                  <PatientStatusLabel status={state} />
                  {hospital && <span className="status-tag st-SCHEDULED" title={`У стаціонарі з ${stayMoment(hospital)}`}>У стаціонарі</span>}
                  {due && <span className="status-tag due" title="Щеплення скоро">Щеплення скоро</span>}
                </span>
                <img className="patient-chevron chev" src={chevron} alt="" />
              </Link>
            </li>
          ))}
        </ul>
      </div>
      {data.items.length === 0 && <p className="muted">Нікого не знайдено.</p>}
      <ul className="mark-legend small muted" aria-label="Легенда позначок">
        <li><img src={alert} alt="" /><span>Є алергії</span></li>
        <li><NoShowIcon /><span>Остання неявка</span></li>
        <li><span className="status-tag due">Щеплення скоро</span><span>протягом 30 днів</span></li>
        {(Object.keys(api.PATIENT_STATUSES) as api.PatientStatus[]).map((value) => (
          <li key={value}><PatientStatusLabel status={value} /></li>
        ))}
      </ul>
      <div className="pager small muted">
        <span>Показано {data.items.length} із {data.total}</span>
        {pages > 1 && (
          <>
            <button className="round" aria-label="Попередня сторінка" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
            <strong>{page + 1} / {pages}</strong>
            <button className="round" aria-label="Наступна сторінка" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>›</button>
          </>
        )}
      </div>
    </div>
  )
}
