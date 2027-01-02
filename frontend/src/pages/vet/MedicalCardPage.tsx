import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import pill from '../../assets/timeline-pill.svg'
import syringe from '../../assets/timeline-syringe.svg'
import { PetFacts } from '../../components/PetFacts'
import { FinishedCourses, isCourse } from '../../components/courses/FinishedCourses'
import { Vaccinations } from '../../components/Vaccinations'
import { RecordForm } from '../../components/vet/RecordForm'
import { recordHeading } from '../../components/vet/recordTitle'
import { WeightChart } from '../../components/vet/WeightChart'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { canEditRecord, courseProgress, fromKey, fullDate, number } from '../owner/schedule'

interface Data {
  pet: api.Pet
  plans: api.TreatmentPlan[]
  records: api.MedicalRecord[]
  vets: api.Vet[]
  procedures: api.Procedure[]
  appointments: api.Appointment[]
  services: api.Service[]
}

/** Медична картка за макетом «05». */
export default function MedicalCardPage() {
  const petId = Number(useParams().petId)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  const [filter, setFilter] = useState<'all' | 'exam' | 'vaccine'>('all')
  const { user } = useAuth()

  const [editing, setEditing] = useState<api.MedicalRecord | null>(null)

  const load = useCallback(async () => {
      const [pets, plans, records, vets, appointments, services] = await Promise.all([
        api.fetchPets(), api.fetchPlans(), api.fetchRecords(), api.fetchVetNames(), api.fetchAppointments(), api.fetchServices(),
      ])
      const pet = pets.find((item) => item.id === petId)
      if (!pet) throw new Error('Тварину не знайдено')
      const procedures = await api.fetchPetProcedures(pet.id)
      const own = <T extends { pet_id: number }>(items: T[]) => items.filter((item) => item.pet_id === pet.id)
      return { pet, plans: own(plans), records: own(records), vets, procedures, appointments: own(appointments), services }
  }, [petId])

  useEffect(() => {
    let cancelled = false
    load()
      .then((fresh) => !cancelled && setData(fresh))
      .catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [load])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.pet.id !== petId) return <p className="muted">Завантаження…</p>

  const { pet, plans, records, vets, procedures, appointments, services } = data
  const active = plans.filter((plan) => plan.status === 'ACTIVE' && isCourse(plan))
  const isVaccination = (record: api.MedicalRecord) => record.record_type === 'VACCINATION'
  const visitOf = (record: api.MedicalRecord) => appointments.find((item) => item.id === record.appointment_id)
  const serviceName = (record: api.MedicalRecord) => {
    const visit = visitOf(record)
    return services.find((item) => item.id === visit?.service_id)?.name
  }
  const history = records
    .filter((record) => filter === 'all' || isVaccination(record) === (filter === 'vaccine'))
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
  // кожен запис показує поля свого типу: огляд, вакцинація або процедура
  const details = (record: api.MedicalRecord) => {
    const weight = record.weight_kg && `${number(record.weight_kg)} кг`
    const rows: (readonly [string, string | null | undefined | false])[] =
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
              ['Повторний огляд', record.follow_up_date && fullDate(fromKey(record.follow_up_date))],
              ['Примітки', record.notes],
            ]
          : [
              ['Скарги', record.complaints],
              ['Огляд', record.examination],
              ['Вага', weight],
              ['Рекомендації', record.recommendations],
              ['Повторний огляд', record.follow_up_date && fullDate(fromKey(record.follow_up_date))],
              ['Примітки', record.notes],
            ]
    return rows.filter(([, value]) => value) as [string, string][]
  }
  // «{послуга}: {перше речення висновку}» до 80 символів; повний висновок — під заголовком
  const heading = (record: api.MedicalRecord) =>
    record.record_type === 'VACCINATION'
      ? { title: `Вакцинація: ${record.vaccine_name ?? ''}`, full: null }
      : recordHeading(serviceName(record) ?? (record.record_type === 'PROCEDURE' ? 'Процедура' : 'Огляд'), record.diagnosis)
  const planOf = (record: api.MedicalRecord) => plans.find((plan) => plan.medical_record_id === record.id)
  const hasPlan = (record: api.MedicalRecord) => planOf(record) !== undefined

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
          <PetFacts pet={pet} />
        </div>
        <address className="small">
          Власник
          <strong>{pet.owner.full_name}</strong>
          {pet.owner.phone && <span>{pet.owner.phone}</span>}
          {pet.owner.email && <span>{pet.owner.email}</span>}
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
          {/* уся історія з вагою: фільтр «Історії звернень» на графік не впливає */}
          <WeightChart records={records} />
          {/* лише для читання: процедури «у стаціонарі» лікар відмічає на сторінці плану */}
          <FinishedCourses
            plans={plans}
            procedures={procedures}
            vetName={(id) => vets.find((vet) => vet.id === id)?.full_name ?? 'Лікар'}
            openLatest={false}
            planUrl={(plan) => `/vet/plans/${plan.id}`}
          />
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
              {history.map((record) => {
                const { title, full } = heading(record)
                const plan = planOf(record)
                const own = record.vet_id === user?.id
                const canPlan = own && record.needs_treatment_plan && !hasPlan(record)
                const canEdit = own && canEditRecord(record) && visitOf(record) !== undefined
                return (
                <li key={record.id}>
                  <span className="history-mark"><img src={isVaccination(record) ? syringe : pill} alt="" /></span>
                  <div className="row-body">
                    <strong>{title}</strong>
                    {full && <p className="small">{full}</p>}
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
                    {(plan || canPlan || canEdit) && (
                      <span className="record-actions">
                        {plan ? (
                          <Link className="btn btn-secondary a-small" to={`/vet/plans/${plan.id}`}>Відкрити план</Link>
                        ) : canPlan && (
                          <Link className="btn btn-secondary a-small" to={`/vet/plans/new?record=${record.id}`}>Призначити лікування</Link>
                        )}
                        {canEdit && (
                          <button className="btn btn-secondary a-small" title="Можна до 23:59 наступного дня після створення" onClick={() => setEditing(record)}>Редагувати</button>
                        )}
                      </span>
                    )}
                  </div>
                </li>
                )
              })}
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
      {editing && (
        <RecordForm
          key={editing.id}
          pet={pet}
          appointment={visitOf(editing)!}
          services={services}
          record={editing}
          onClose={() => setEditing(null)}
          onSaved={() => load().then(setData).catch((err) => setError(err.message))}
        />
      )}
    </div>
  )
}
