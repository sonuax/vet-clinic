import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import pill from '../../assets/timeline-pill.svg'
import syringe from '../../assets/timeline-syringe.svg'
import { Vaccinations } from '../../components/Vaccinations'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { age, courseProgress, fullDate, number, orDash } from '../owner/schedule'

interface Data {
  pet: api.Pet
  plans: api.TreatmentPlan[]
  records: api.MedicalRecord[]
  vets: api.Vet[]
  procedures: api.Procedure[]
  appointments: api.Appointment[]
  services: api.Service[]
}

const SEX = { MALE: 'Самець', FEMALE: 'Самка', UNKNOWN: 'Невідома' }

/** Медична картка за макетом «05». */
export default function MedicalCardPage() {
  const petId = Number(useParams().petId)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  const [filter, setFilter] = useState<'all' | 'exam' | 'vaccine'>('all')
  const { user } = useAuth()

  useEffect(() => {
    let cancelled = false
    async function load() {
      const [pets, plans, records, vets, appointments, services] = await Promise.all([
        api.fetchPets(), api.fetchPlans(), api.fetchRecords(), api.fetchVets(), api.fetchAppointments(), api.fetchServices(),
      ])
      const pet = pets.find((item) => item.id === petId)
      if (!pet) throw new Error('Тварину не знайдено')
      const procedures = await api.fetchPetProcedures(pet.id)
      const own = <T extends { pet_id: number }>(items: T[]) => items.filter((item) => item.pet_id === pet.id)
      if (!cancelled) setData({ pet, plans: own(plans), records: own(records), vets, procedures, appointments: own(appointments), services })
    }
    load().catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [petId])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.pet.id !== petId) return <p className="muted">Завантаження…</p>

  const { pet, plans, records, vets, procedures, appointments, services } = data
  const active = plans.filter((plan) => plan.status === 'ACTIVE' && plan.prescriptions.some((item) => item.kind !== 'VACCINATION'))
  const isVaccination = (record: api.MedicalRecord) => record.record_type === 'VACCINATION'
  const serviceName = (record: api.MedicalRecord) => {
    const visit = appointments.find((item) => item.id === record.appointment_id)
    return services.find((item) => item.id === visit?.service_id)?.name
  }
  const history = records
    .filter((record) => filter === 'all' || isVaccination(record) === (filter === 'vaccine'))
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
  // кожен запис показує поля свого типу: огляд, вакцинація або процедура
  const details = (record: api.MedicalRecord) => {
    const weight = record.weight_kg && `${number(record.weight_kg)} кг`
    const rows: (readonly [string, string | null | false])[] =
      record.record_type === 'VACCINATION'
        ? [
            ['Вакцина', record.vaccine_name],
            ['Серія', record.vaccine_batch],
            ['Вага', weight],
            ['Реакція', record.notes],
            ['Наступне щеплення', record.next_vaccination_date && fullDate(new Date(`${record.next_vaccination_date}T12:00:00`))],
          ]
        : record.record_type === 'PROCEDURE'
          ? [
              ['Вага', weight],
              ['Рекомендації', record.recommendations],
              ['Примітки', record.notes],
            ]
          : [
              ['Скарги', record.complaints],
              ['Огляд', record.examination],
              ['Вага', weight],
              ['Рекомендації', record.recommendations],
              ['Примітки', record.notes],
            ]
    return rows.filter(([, value]) => value) as [string, string][]
  }
  const title = (record: api.MedicalRecord) =>
    record.record_type === 'VACCINATION'
      ? `Вакцинація: ${record.vaccine_name ?? ''}`
      : record.record_type === 'PROCEDURE'
        ? `${serviceName(record) ?? 'Процедура'}: ${record.diagnosis ?? ''}`
        : record.diagnosis || serviceName(record) || 'Огляд'
  const hasPlan = (record: api.MedicalRecord) => plans.some((plan) => plan.medical_record_id === record.id)
  const facts = [
    ['Вид', pet.species],
    ['Порода', orDash(pet.breed)],
    ['Стать', SEX[pet.sex]],
    ['Вік', pet.birth_date ? age(pet.birth_date) : '—'],
    ['Вага', pet.weight_kg ? `${number(pet.weight_kg)} кг` : '—'],
    ['Чип', pet.microchip ?? '—'],
  ]

  return (
    <div className="page">
      <header className="card-head">
        <PetPhoto pet={pet} size={150} radius={24} />
        <div className="pet-profile-main">
          <nav className="crumbs small">
            <Link to="/vet/records">Медкартки</Link>
            <img src={crumb} alt="" />
            <strong>Медична картка</strong>
          </nav>
          <div className="name-line">
            <h1 className="display now-name">{pet.name}</h1>
            {active.length > 0 && <span className="status-tag">На лікуванні</span>}
            {pet.allergies.length > 0 && (
              <span className="allergy-pill">
                <img src={alert} alt="" />
                Алергія: {pet.allergies.join(', ')}
              </span>
            )}
          </div>
          <dl className="fact-boxes">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt className="small muted">{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <address className="small">
          Власник
          <strong>{pet.owner.full_name}</strong>
          {pet.owner.phone && <span>{pet.owner.phone}</span>}
          <span>{pet.owner.email}</span>
        </address>
      </header>

      <div className="split pet-details">
        <div className="column">
          <section>
            <h2 className="block-title">Здоров’я</h2>
            <p><strong>Алергії:</strong> {pet.allergies.join(', ') || 'не вказані'}</p>
            <p><strong>Хронічні захворювання:</strong> {pet.chronic_conditions || 'не вказані'}</p>
            <p><strong>Особливості:</strong> {pet.notes || 'не вказані'}</p>
          </section>
          <section>
            <div className="block-head">
              <h2 className="block-title">Історія звернень</h2>
              <div className="filters">
                {([['all', 'Усі'], ['exam', 'Огляди'], ['vaccine', 'Щеплення']] as const).map(([value, label]) => (
                  <button key={value} className="filter" aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>
                ))}
              </div>
            </div>
            {history.length === 0 && <p className="muted">Записів немає.</p>}
            <ul className="history">
              {history.map((record) => (
                <li key={record.id}>
                  <span className="history-mark"><img src={isVaccination(record) ? syringe : pill} alt="" /></span>
                  <div className="row-body">
                    <strong>{title(record)}</strong>
                    <span className="small muted">{fullDate(new Date(record.created_at))}</span>
                    {details(record).map(([label, value]) => (
                      <p key={label} className="small"><strong>{label}:</strong> {value}</p>
                    ))}
                    <p className="small muted">{vets.find((vet) => vet.id === record.vet_id)?.full_name ?? 'Лікар'}</p>
                    {/* план створюється лише з запису і лише його автором */}
                    {record.record_type !== 'VACCINATION' && (
                      <p className="small">
                        <strong>Подальші дії:</strong>{' '}
                        {record.needs_treatment_plan ? (hasPlan(record) ? 'план лікування створено' : 'потрібен план лікування') : 'план лікування не потрібен'}
                      </p>
                    )}
                    {record.vet_id === user?.id && (
                      <Link className="btn btn-secondary" to={`/vet/plans/new?record=${record.id}`}>Призначити лікування</Link>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>
        <aside className="column">
          <section>
            <h2 className="block-title">Активний план</h2>
            {active.length === 0 && <p className="muted">Немає.</p>}
            {active.map((plan) => {
              const progress = courseProgress(plan.prescriptions.filter((item) => item.kind !== 'VACCINATION'))
              return (
                <div key={plan.id}>
                  <Link className="inline-link" to={`/vet/plans/${plan.id}`}>{plan.title}</Link>
                  {progress?.current && <span className="small muted"> · день {progress.day} з {progress.total}</span>}
                  <ul className="lined">
                    {plan.prescriptions.map((item) => {
                      const doses = procedures.filter((dose) => dose.prescription_id === item.id)
                      return (
                        <li key={item.id} className="drawer-head small">
                          <span>{item.name}</span>
                          <strong>{doses.filter((dose) => dose.status === 'DONE').length} / {doses.length}</strong>
                        </li>
                      )
                    })}
                  </ul>
                </div>
              )
            })}
          </section>
          <Vaccinations plans={plans} procedures={procedures} records={records} />
        </aside>
      </div>
    </div>
  )
}
