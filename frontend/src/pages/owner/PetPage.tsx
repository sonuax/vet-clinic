import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import pillIcon from '../../assets/course-pill.svg'
import stethoscope from '../../assets/course-steth.svg'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import plus from '../../assets/plus.svg'
import rowChevron from '../../assets/row-chevron.svg'
import { CourseLegend, CourseWeek } from '../../components/courses/CourseWeek'
import { FinishedCourses, isCourse } from '../../components/courses/FinishedCourses'
import { HospitalNote, stayLine } from '../../components/owner/HospitalNote'
import { PetForm } from '../../components/owner/PetForm'
import { PetFacts } from '../../components/PetFacts'
import { Vaccinations } from '../../components/Vaccinations'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import {
  courseProgress, dayKey, fromKey, fullDate, longDate, shortDate, followUpUrl, visitSummary, visitStatus, intervalLabel,
} from './schedule'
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
        api.fetchVetNames(),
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

  // #course-<plan> — з банера «дози без відмітки» й листа: одразу до календаря курсу
  const { hash } = useLocation()
  const ready = Boolean(data)
  useEffect(() => {
    if (ready && hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: 'start' })
  }, [ready, hash])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.pet.id !== petId) return <p className="muted">Завантаження…</p>

  const { pet, plans, vets } = data
  // завершений курс одразу йде в «Завершені курси»; виправлена там відмітка може знову відкрити його
  const active = plans.filter((plan) => plan.status === 'ACTIVE' && isCourse(plan))
  // останній огляд чи процедура задає повторний огляд: новіший запис без дати знімає рекомендацію
  const latest = data.records
    .filter((record) => record.record_type === 'EXAM' || record.follow_up_date)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))[0]
  const followUp = latest?.follow_up_date ? latest : null
  const vetName = (id: number) => vets.find((vet) => vet.id === id)?.full_name ?? 'Лікар'
  const inHospital = plans.map((plan) => plan.hospital_stay).find((stay) => stay?.status === 'ACTIVE') ?? null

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
          {inHospital && <HospitalNote stay={inHospital} />}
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
          {active.length > 0 && <CourseLegend />}
          <FinishedCourses
            plans={plans}
            procedures={procedures}
            vetName={vetName}
            openLatest={active.length === 0}
            saving={saving}
            onMark={complete}
            focus={Number(/^#course-(\d+)$/.exec(hash)?.[1]) || undefined}
          />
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

function Course({ plan, vet, doses, saving, onDone }: CourseProps) {
  const now = new Date()
  const progress = courseProgress(plan.prescriptions.filter((item) => item.kind !== 'VACCINATION'))
  const done = doses.filter((dose) => dose.status === 'DONE').length
  const next = doses.find((dose) => dose.status === 'PLANNED' && new Date(dose.scheduled_at) >= now)
  const share = doses.length ? (done / doses.length) * 100 : 0

  return (
    <section className="course" id={`course-${plan.id}`}>
      <div className="block-head">
        <h2 className="block-title">Курс лікування</h2>
        <span className="small muted">
          {plan.title} · {vet}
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
      {stayLine(plan.hospital_stay) && plan.hospital_stay?.status === 'DISCHARGED' && <p className="small muted">{stayLine(plan.hospital_stay)}</p>}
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
      <CourseWeek doses={doses} focus={dayKey(now)} next={next} saving={saving} onMark={onDone} />
    </section>
  )
}

const CANCELLED: api.Appointment['status'][] = ['CANCELLED', 'CANCELLED_BY_CLINIC']

function Visits({ data }: { data: Data }) {
  const [open, setOpen] = useState('')
  const now = new Date()
  const linked = new Set<number>()
  // візит — прийом, що відбувся або мав відбутися: скасовані не показуємо (вони в «Моїх записах»), неявки — так
  const visits = data.appointments
    .filter((item) => !CANCELLED.includes(item.status) && new Date(item.starts_at) <= now)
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
        {rows.map((row) => {
          const text = (
            <>
              <span className="small muted">{shortDate(row.date)}</span>
              <span className="small">
                <strong>{row.title}</strong>
                <span className="muted">{row.record ? visitSummary(row.record) : row.status}</span>
              </span>
            </>
          )
          // без висновку розгортати нічого: рядок лише зі статусом
          if (!row.record) return <li key={row.key}><div className="visit-row">{text}</div></li>
          return (
            <li key={row.key}>
              <button aria-expanded={open === row.key} onClick={() => setOpen(open === row.key ? '' : row.key)}>
                {text}
                <img src={rowChevron} alt="" />
              </button>
              {open === row.key && (
                <p className="small">
                  {fullDate(row.date)} · {row.record.recommendations || visitSummary(row.record)}
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
