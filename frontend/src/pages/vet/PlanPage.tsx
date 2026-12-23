import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import { PlaceSettings } from '../../components/vet/PlaceSettings'
import { ProcedureList } from '../../components/vet/ProcedureList'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PLAN_STATUS } from './PlansPage'

interface Data {
  plan: api.TreatmentPlan
  pet: api.Pet
  procedures: api.Procedure[]
}

export default function PlanPage() {
  const planId = Number(useParams().planId)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    async function load() {
      const [plan, pets, procedures] = await Promise.all([api.fetchPlan(planId), api.fetchPets(), api.fetchPlanProcedures(planId)])
      const pet = pets.find((item) => item.id === plan.pet_id)!
      if (!cancelled) setData({ plan, pet, procedures })
    }
    load().catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [planId])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data || data.plan.id !== planId) return <p className="muted">Завантаження…</p>

  const { plan, pet, procedures } = data
  const marked = procedures.filter((item) => item.status !== 'PLANNED').length

  return (
    <div className="page">
      <nav className="crumbs small">
        <Link className="muted" to="/vet/plans">Плани лікування</Link>
        <img src={crumb} alt="" />
        <strong>{PLAN_STATUS[plan.status]}</strong>
      </nav>
      <div className="name-line">
        <h1 className="display booking-title">{plan.title}</h1>
        <Link className="inline-link" to={`/vet/records/${pet.id}`}>{pet.name} · {pet.owner.full_name}</Link>
        {pet.allergies.length > 0 && (
          <span className="allergy-pill">
            <img src={alert} alt="" />
            Алергія: {pet.allergies.join(', ')}
          </span>
        )}
      </div>
      <p className="small muted">Відмічено {marked} з {procedures.length}. Майбутні дні відмічати не можна. Процедури вдома відмічає власник, у клініці — лікар.</p>
      <PlaceSettings
        plan={plan}
        procedures={procedures}
        onChanged={async () => {
          const [fresh, items] = await Promise.all([api.fetchPlan(planId), api.fetchPlanProcedures(planId)])
          setData((current) => current && { ...current, plan: fresh, procedures: items })
        }}
      />
      <ProcedureList
        procedures={procedures}
        onChange={(changed) => setData({ ...data, procedures: procedures.map((item) => (item.id === changed.id ? changed : item)) })}
      />
    </div>
  )
}
