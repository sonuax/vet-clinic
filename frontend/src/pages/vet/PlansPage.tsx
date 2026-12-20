import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/clinic'
import plus from '../../assets/plus.svg'
import chevron from '../../assets/patient-chevron.svg'
import { ProcedureList } from '../../components/vet/ProcedureList'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { dayKey, fromKey, fullDate } from '../owner/schedule'

interface Data {
  pets: api.Pet[]
  plans: api.TreatmentPlan[]
  today: api.Procedure[]
}

export const PLAN_STATUS = { ACTIVE: 'Активний', COMPLETED: 'Завершений', CANCELLED: 'Скасований' }

/** Список планів лікування та процедури на сьогодні. */
export default function PlansPage() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [all, setAll] = useState(false)

  useEffect(() => {
    Promise.all([api.fetchPets(), api.fetchPlans(), api.fetchProcedures(dayKey(new Date()))])
      .then(([pets, plans, today]) => setData({ pets, plans, today }))
      .catch((err) => setError(err.message))
  }, [])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const petById = new Map(data.pets.map((pet) => [pet.id, pet]))
  const plans = data.plans.filter((plan) => all || plan.status === 'ACTIVE')

  return (
    <div className="page">
      <div className="page-head">
        <h1 className="display page-title">Плани лікування</h1>
        <Link className="btn btn-accent" to="/vet/plans/new">
          <img src={plus} alt="" />
          Новий план
        </Link>
      </div>
      <div className="split pet-details">
        <div className="column">
          <div className="filters">
            <button className="filter" aria-pressed={!all} onClick={() => setAll(false)}>Активні</button>
            <button className="filter" aria-pressed={all} onClick={() => setAll(true)}>Усі</button>
          </div>
          {plans.length === 0 && <p className="muted">Планів немає.</p>}
          <ul className="lined">
            {plans.map((plan) => {
              const pet = petById.get(plan.pet_id)
              return (
                <li key={plan.id}>
                  <Link className="row plan-row" to={`/vet/plans/${plan.id}`}>
                    {pet && <PetPhoto pet={pet} size={48} radius={999} />}
                    <span className="row-body">
                      <strong>{plan.title}</strong>
                      <span className="small muted">
                        {[pet?.name, pet?.owner.full_name, `з ${fullDate(fromKey(plan.start_date))}`].filter(Boolean).join(' · ')}
                      </span>
                      <span className="small">{plan.prescriptions.map((item) => item.name).join(', ')}</span>
                    </span>
                    {all && <span className="status-tag">{PLAN_STATUS[plan.status]}</span>}
                    <img src={chevron} alt="" />
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>
        <aside className="column">
          <h2 className="block-title">Процедури на сьогодні</h2>
          {data.today.length === 0 && <p className="muted">Немає.</p>}
          <ProcedureList
            procedures={data.today}
            caption={(item) => petById.get(item.pet_id)?.name}
            onChange={(changed) => setData({ ...data, today: data.today.map((item) => (item.id === changed.id ? changed : item)) })}
          />
        </aside>
      </div>
    </div>
  )
}
