import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import { Vaccinations } from '../../components/Vaccinations'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from '../owner/PetPhoto'
import { age, courseProgress, fullDate, number } from '../owner/schedule'

interface Data {
  pet: api.Pet
  plans: api.TreatmentPlan[]
  records: api.MedicalRecord[]
  vets: api.Vet[]
  procedures: api.Procedure[]
}

const SEX = { MALE: 'Самець', FEMALE: 'Самка', UNKNOWN: 'Невідома' }

/** Медична картка за макетом «05»: лише перегляд. */
export default function MedicalCardPage() {
  const petId = Number(useParams().petId)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    async function load() {
      const [pets, plans, records, vets] = await Promise.all([api.fetchPets(), api.fetchPlans(), api.fetchRecords(), api.fetchVets()])
      const pet = pets.find((item) => item.id === petId)
      if (!pet) throw new Error('Тварину не знайдено')
      const procedures = await api.fetchPetProcedures(pet.id)
      const own = <T extends { pet_id: number }>(items: T[]) => items.filter((item) => item.pet_id === pet.id)
      if (!cancelled) setData({ pet, plans: own(plans), records: own(records), vets, procedures })
    }
    load().catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [petId])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.pet.id !== petId) return <p className="muted">Завантаження…</p>

  const { pet, plans, records, vets, procedures } = data
  const active = plans.filter((plan) => plan.status === 'ACTIVE' && plan.prescriptions.some((item) => item.kind !== 'VACCINATION'))
  const history = [...records].sort((a, b) => b.created_at.localeCompare(a.created_at))
  const facts = [
    ['Вид', pet.species],
    ['Порода', pet.breed ?? '—'],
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
            <h2 className="block-title">Історія звернень</h2>
            {history.length === 0 && <p className="muted">Записів ще немає.</p>}
            <ul className="lined">
              {history.map((record) => (
                <li key={record.id}>
                  <strong>{record.diagnosis}</strong> <span className="small muted">{fullDate(new Date(record.created_at))}</span>
                  {record.notes && <p className="small">{record.notes}</p>}
                  <p className="small muted">{vets.find((vet) => vet.id === record.vet_id)?.full_name ?? 'Лікар'}</p>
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
                  <strong>{plan.title}</strong>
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
          <Vaccinations plans={plans} procedures={procedures} />
        </aside>
      </div>
    </div>
  )
}
