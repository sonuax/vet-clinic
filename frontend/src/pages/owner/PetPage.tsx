import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import pillIcon from '../../assets/course-pill.svg'
import stethoscope from '../../assets/course-steth.svg'
import crumb from '../../assets/crumb.svg'
import doseAlert from '../../assets/dose-alert.svg'
import doseCheck from '../../assets/dose-check.svg'
import doseNext from '../../assets/dose-next.svg'
import legendNext from '../../assets/legend-next.svg'
import alert from '../../assets/health-alert.svg'
import plus from '../../assets/plus.svg'
import rowChevron from '../../assets/row-chevron.svg'
import { PetForm } from '../../components/owner/PetForm'
import { PetFacts } from '../../components/PetFacts'
import { Vaccinations } from '../../components/Vaccinations'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import {
  addDays, courseProgress, dayKey, dayLabel, fromKey, fullDate, longDate, markedBy, monday, number, shortDate, timeLabel, weekdayLabel, followUpUrl, visitSummary, visitStatus, intervalLabel, canChangeMark,
} from './schedule'
import { MarkIcon } from '../../components/owner/MarkIcon'
import { MarkChange } from '../../components/owner/MarkChange'
import { useMarkDone } from './useMarkDone'

interface Data {
  pet: api.Pet
  plans: api.TreatmentPlan[]
  vets: api.Vet[]
  services: api.Service[]
  appointments: api.Appointment[]
  records: api.MedicalRecord[]
}


export default function PetPage() {
  const petId = Number(useParams().petId)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)
  // ключ форми: кожне відкриття починається з чистого стану
  const [formVersion, setFormVersion] = useState(0)
  const navigate = useNavigate()
  const { procedures, setProcedures, saving, markError, complete } = useMarkDone([], async () => {
    // остання відмітка завершує план, скасована — знову відкриває
    const [doses, plans] = await Promise.all([api.fetchPetProcedures(petId), api.fetchPlans()])
    setData((current) => current && { ...current, plans: plans.filter((plan) => plan.pet_id === petId) })
    return doses
  })

  useEffect(() => {
    let cancelled = false
    async function load() {
      const [pets, plans, vets, services, appointments, records] = await Promise.all([
        api.fetchPets(),
        api.fetchPlans(),
        api.fetchVets(),
        api.fetchServices(),
        api.fetchAppointments(),
        api.fetchRecords(),
      ])
      const pet = pets.find((item) => item.id === petId)
      if (!pet) throw new Error('Тварину не знайдено')
      const doses = await api.fetchPetProcedures(pet.id)
      if (cancelled) return
      const own = <T extends { pet_id: number }>(items: T[]) => items.filter((item) => item.pet_id === pet.id)
      setProcedures(doses)
      setData({ pet, plans: own(plans), vets, services, appointments: own(appointments), records: own(records) })
    }
    load().catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [petId, setProcedures])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.pet.id !== petId) return <p className="muted">Завантаження…</p>

  const { pet, plans, vets } = data
  // щойно завершений курс лишається на місці, поки його відмітки ще можна виправити
  const shown = (plan: api.TreatmentPlan) =>
    plan.status === 'ACTIVE' ||
    (plan.status === 'COMPLETED' && procedures.some((dose) => dose.plan_id === plan.id && canChangeMark(dose)))
  const active = plans.filter((plan) => shown(plan) && plan.prescriptions.some((item) => item.kind !== 'VACCINATION'))
  const finished = plans.filter((plan) => plan.status !== 'ACTIVE' && !active.includes(plan))
  // останній огляд чи процедура задає повторний огляд: новіший запис без дати знімає рекомендацію
  const latest = data.records
    .filter((record) => record.record_type === 'EXAM' || record.follow_up_date)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))[0]
  const followUp = latest?.follow_up_date ? latest : null
  const vetName = (id: number) => vets.find((vet) => vet.id === id)?.full_name ?? 'Лікар'

  return (
    <div className="page">
      <header className="pet-profile">
        <PetPhoto pet={pet} size={150} radius={26} />
        <div className="pet-profile-main">
          <nav className="crumbs small">
            <Link className="muted" to="/owner/pets">Мої тварини</Link>
            <img src={crumb} alt="" />
            <strong>{pet.name}</strong>
          </nav>
          <div className="name-line">
            <h1 className="display">{pet.name}</h1>
            {pet.allergies.length > 0 && (
              <span className="allergy-pill">
                <img src={alert} alt="" />
                Алергія: {pet.allergies.join(', ')}
              </span>
            )}
          </div>
          <PetFacts pet={pet} />
          {followUp && (
            <p className="small">
              <strong>Рекомендований повторний огляд:</strong> {fullDate(fromKey(followUp.follow_up_date!))}{' '}
              <Link className="inline-link" to={followUpUrl(pet.id, followUp.vet_id)}>Записатися</Link>
            </p>
          )}
          {pet.chronic_conditions && <p className="small"><strong>Хронічні захворювання:</strong> {pet.chronic_conditions}</p>}
          {pet.notes && <p className="small"><strong>Особливості:</strong> {pet.notes}</p>}
        </div>
        <div className="pet-profile-actions">
          <Link className="btn btn-accent" to={`/owner/appointments/new?pet=${pet.id}`}>
            <img src={plus} alt="" />
            Записатися
          </Link>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setFormVersion((value) => value + 1)
              setEditing(true)
            }}
          >
            Редагувати
          </button>
        </div>
      </header>

      <div className="split pet-details">
        <div className="column">
          {markError && <p className="small error" role="alert">{markError}</p>}
          {active.length === 0 && (
            <section>
              <h2 className="block-title">Курс лікування</h2>
              <p className="muted">Активного курсу немає.</p>
            </section>
          )}
          {active.map((plan) => (
            <Course
              key={plan.id}
              plan={plan}
              vet={vetName(plan.vet_id)}
              doses={procedures.filter((dose) => dose.plan_id === plan.id)}
              saving={saving}
              onDone={complete}
            />
          ))}
          {active.length > 0 && (
            <p className="legend small muted">
              <span><img src={doseCheck} alt="" /> виконано</span>
              <span><img src={doseAlert} alt="" /> пропущено</span>
              <span><img src={legendNext} alt="" /> наступна</span>
            </p>
          )}
          <section>
            <h2 className="block-title">Завершені курси</h2>
            {finished.length === 0 && <p className="muted">Ще немає.</p>}
            <ul className="lined">
              {finished.map((plan) => (
                <li key={plan.id}>
                  <strong>{plan.title}</strong>
                  <p className="small muted">
                    {vetName(plan.vet_id)} · з {longDate(fromKey(plan.start_date))} · {plan.status === 'CANCELLED' ? 'скасовано' : plan.close_reason ? `завершено достроково: ${plan.close_reason}` : 'завершено'}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="column">
          <Vaccinations plans={plans} procedures={procedures} records={data.records} />
          <Visits data={data} />
        </aside>
      </div>

      {editing && (
        <dialog className="drawer" ref={openModal} onClose={() => setEditing(false)} aria-label="Форма тварини">
          <PetForm
            key={formVersion}
            pet={pet}
            onSaved={(saved) => setData((current) => current && { ...current, pet: saved })}
            onPhotoFailed={() => {}}
            onDeleted={() => navigate('/owner/pets', { replace: true })}
            onClose={() => setEditing(false)}
          />
        </dialog>
      )}
    </div>
  )
}

/** Модальне вікно браузера: затемнення, Esc і фокус усередині */
const openModal = (dialog: HTMLDialogElement | null) => {
  if (dialog && !dialog.open) dialog.showModal()
}

interface CourseProps {
  plan: api.TreatmentPlan
  vet: string
  doses: api.Procedure[]
  saving: number[]
  onDone: (id: number, status?: 'DONE' | 'SKIPPED' | 'PLANNED') => void
}

/** На вузькому екрані тиждень прокручується: одразу показуємо сьогоднішній день. */
function showToday(column: HTMLDivElement | null) {
  const box = column?.parentElement?.parentElement
  if (column && box) box.scrollLeft += column.getBoundingClientRect().left - box.getBoundingClientRect().left
}

function Course({ plan, vet, doses, saving, onDone }: CourseProps) {
  const now = new Date()
  const today = dayKey(now)
  const [start, setStart] = useState(monday(today))
  const days = Array.from({ length: 7 }, (_, index) => addDays(start, index))
  const progress = courseProgress(plan.prescriptions.filter((item) => item.kind !== 'VACCINATION'))
  const done = doses.filter((dose) => dose.status === 'DONE').length
  const next = doses.find((dose) => dose.status === 'PLANNED' && new Date(dose.scheduled_at) >= now)
  const share = doses.length ? (done / doses.length) * 100 : 0

  return (
    <section className="course">
      <div className="block-head">
        <h2 className="block-title">Курс лікування</h2>
        <span className="small muted">
          {plan.title} · {vet}
          {plan.status === 'COMPLETED' && ' · курс завершено'}
          {progress && ` · ${longDate(fromKey(progress.start))} — ${longDate(fromKey(progress.end))}`}
        </span>
      </div>
      <div className="progress">
        <span className="bar">
          <span style={{ width: `${share}%` }} />
        </span>
        <strong className="small">
          {progress?.current && `день ${progress.day} з ${progress.total} · `}виконано {done} з {doses.length}
        </strong>
      </div>
      <ul className="course-items">
        {plan.prescriptions.map((item) => {
          const formula = doses.find((dose) => dose.prescription_id === item.id && dose.dose_formula)?.dose_formula
          return (
            <li key={item.id} className="small">
              <img src={item.kind === 'PROCEDURE' ? stethoscope : pillIcon} alt="" />
              <span>
                <strong>
                  {item.name} {item.dosage}
                </strong>
                <span className="muted">
                  {[item.interval_hours ? intervalLabel(item.interval_hours) : 'одноразово', formula].filter(Boolean).join(' · ')}
                </span>
              </span>
            </li>
          )
        })}
      </ul>
      <div className="block-head">
        <span className="small muted">
          {longDate(fromKey(days[0]))} — {longDate(fromKey(days[6]))}
        </span>
        <button className="round" aria-label="Попередній тиждень" onClick={() => setStart(addDays(start, -7))}>‹</button>
        <button className="round" aria-label="Наступний тиждень" onClick={() => setStart(addDays(start, 7))}>›</button>
      </div>
      <div className="week-scroll">
        <div className="week">
          {days.map((day) => (
            <div key={day} ref={day === today ? showToday : undefined} className={day === today ? 'week-column today' : 'week-column'}>
              <div className="week-head">
                <span className="small">{day === today ? 'сьогодні' : weekdayLabel(fromKey(day))}</span>
                <b>{dayLabel(fromKey(day))}</b>
              </div>
              {doses
                .filter((dose) => dayKey(new Date(dose.scheduled_at)) === day)
                .map((dose) => {
                  const icon = dose.status === 'DONE' ? doseCheck : dose.status === 'SKIPPED' ? doseAlert : dose === next ? doseNext : null
                  return (
                    <div key={dose.id} className={`cell ${dose === next ? 'next' : ''} ${dose.status === 'SKIPPED' ? 'skipped' : ''}`}>
                      <div>
                        <strong>{timeLabel(new Date(dose.scheduled_at))}</strong>
                        {icon && <img src={icon} alt={dose.status === 'DONE' ? 'виконано' : dose.status === 'SKIPPED' ? 'пропущено' : 'наступна'} />}
                      </div>
                      <span className="cell-name" title={dose.name}>{dose.name}</span>
                      {dose.dose_mg && <span>{number(dose.dose_mg)} мг</span>}
                      {dose.replaces_id && <span className="small muted">замість пропущеної</span>}
                      {markedBy(dose) && <span className="small muted">{markedBy(dose)}</span>}
                      {dose.status === 'PLANNED' && dose.place === 'CLINIC' && <span className="small muted cell-place">у клініці</span>}
                      {/* наперед не відмічаємо, щоб не сплутати день; у клініці відмічає лише лікар */}
                      {dose.status === 'PLANNED' && dose.place === 'HOME' && day <= today && (
                        <span className="mark-icons">
                          <MarkIcon kind="done" label="Виконано" disabled={saving.includes(dose.id)} onClick={() => onDone(dose.id, 'DONE')} />
                          <MarkIcon kind="skip" label="Пропущено" disabled={saving.includes(dose.id)} onClick={() => onDone(dose.id, 'SKIPPED')} />
                        </span>
                      )}
                      <MarkChange compact dose={dose} saving={saving.includes(dose.id)} onDone={(id, status) => onDone(id, status)} />
                    </div>
                  )
                })}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Visits({ data }: { data: Data }) {
  const [open, setOpen] = useState('')
  const now = new Date()
  const linked = new Set<number>()
  const visits = data.appointments
    .filter((item) => item.status !== 'SCHEDULED' || new Date(item.starts_at) <= now)
    .map((item) => {
      const record = data.records.find((entry) => entry.appointment_id === item.id)
      if (record) linked.add(record.id)
      const title = data.services.find((service) => service.id === item.service_id)?.name ?? 'Прийом'
      return { key: `a${item.id}`, date: new Date(item.starts_at), title, record, status: visitStatus(item) }
    })
  // висновки без запису на прийом теж є візитами
  const walkIns = data.records
    .filter((record) => !linked.has(record.id))
    .map((record) => ({ key: `r${record.id}`, date: new Date(record.created_at), title: 'Огляд', record, status: '' }))
  const rows = [...visits, ...walkIns].sort((a, b) => b.date.getTime() - a.date.getTime())

  return (
    <section className="visits">
      <h2 className="block-title">Історія візитів</h2>
      {rows.length === 0 && <p className="muted">Візитів ще не було.</p>}
      <ul>
        {rows.map((row) => (
          <li key={row.key}>
            <button aria-expanded={open === row.key} onClick={() => setOpen(open === row.key ? '' : row.key)}>
              <span className="small muted">{shortDate(row.date)}</span>
              <span className="small">
                <strong>{row.title}</strong>
                <span className="muted">{row.record ? visitSummary(row.record) : row.status}</span>
              </span>
              <img src={rowChevron} alt="" />
            </button>
            {open === row.key && (
              <p className="small">
                {fullDate(row.date)} · {row.record ? row.record.recommendations || row.record.notes || visitSummary(row.record) : row.status}
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
