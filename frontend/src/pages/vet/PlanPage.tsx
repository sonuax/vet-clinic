import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import crumb from '../../assets/crumb.svg'
import alert from '../../assets/health-alert.svg'
import { notifyAttentionChanged } from '../../components/useAttention'
import { HospitalPanel } from '../../components/vet/HospitalStay'
import { useAuth } from '../../context/AuthContext'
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
  const [asking, setAsking] = useState<'close' | 'early' | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const navigate = useNavigate()
  const userId = useAuth().user?.id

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
  const marked = procedures.filter((item) => item.status === 'DONE' || item.status === 'SKIPPED').length
  // без відміток план можна видалити зовсім; з відмітками він лише скасовується й лишається в історії
  const removable = marked === 0
  const cancelled = plan.status === 'CANCELLED'
  const early = plan.close_reason !== null

  async function refresh() {
    const [fresh, items] = await Promise.all([api.fetchPlan(planId), api.fetchPlanProcedures(planId)])
    setData((current) => current && { ...current, plan: fresh, procedures: items })
  }

  async function closePlan() {
    setBusy(true)
    setActionError('')
    try {
      if (asking === 'close' && removable) {
        await api.deletePlan(plan.id)
        notifyAttentionChanged()
        navigate('/vet/plans', { replace: true })
        return
      }
      if (asking === 'early') await api.finishPlanEarly(plan.id, reason.trim())
      else await api.cancelPlan(plan.id)
      notifyAttentionChanged()
      await refresh()
      setAsking(null)
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Не вдалося змінити план')
    } finally {
      setBusy(false)
    }
  }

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
      <p className="small muted">
        Відмічено {marked} з {procedures.length}.{' '}
        {cancelled
          ? 'План скасовано: невідмічені процедури та їхні нагадування скасовано.'
          : early
            ? `План завершено достроково, причина: ${plan.close_reason}. Невідмічені процедури та їхні нагадування скасовано.`
            : plan.status === 'COMPLETED'
              ? 'Усі процедури відмічено, план завершено. Якщо скасувати відмітку, він знову стане активним.'
              : 'Майбутні дні відмічати не можна. Процедури вдома відмічає власник, у стаціонарі — лікар.'}
      </p>
      {(removable || plan.status === 'ACTIVE') && (
        <div className="plan-close">
          {asking === 'early' ? (
            <form
              className="early-finish"
              onSubmit={(event) => {
                event.preventDefault()
                closePlan()
              }}
            >
              <p>Завершити план достроково? Невідмічені процедури та їхні нагадування буде скасовано, змінити план уже не можна.</p>
              <label className="field">
                Причина (її побачить власник)
                <input value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={255} pattern=".*\S.*" autoFocus />
              </label>
              <span className="confirm">
                <button className="btn btn-primary a-small" disabled={busy || !reason.trim()}>Так, завершити</button>
                <button type="button" className="btn btn-secondary a-small" disabled={busy} onClick={() => setAsking(null)}>Ні</button>
              </span>
            </form>
          ) : asking ? (
            <>
              <p>
                {removable
                  ? 'Видалити план разом з усіма процедурами й нагадуваннями? Повернути його не можна.'
                  : 'Скасувати план? Невідмічені процедури та їхні нагадування буде скасовано, відмічені лишаться в історії. Відновити план не можна.'}
              </p>
              <span className="confirm">
                <button className="btn btn-accent a-small" disabled={busy} onClick={closePlan}>{removable ? 'Так, видалити' : 'Так, скасувати'}</button>
                <button className="btn btn-secondary a-small" disabled={busy} onClick={() => setAsking(null)}>Ні</button>
              </span>
            </>
          ) : (
            <span className="confirm">
              {plan.status === 'ACTIVE' && (
                <button className="btn btn-secondary a-small" onClick={() => setAsking('early')}>Завершити план достроково</button>
              )}
              <button className="btn btn-secondary a-small" onClick={() => setAsking('close')}>{removable ? 'Видалити план' : 'Скасувати план'}</button>
            </span>
          )}
          {actionError && <p className="small error" role="alert">{actionError}</p>}
        </div>
      )}
      {plan.hospital_stay && (
        <HospitalPanel
          stay={plan.hospital_stay}
          author={plan.vet_id === userId}
          onChanged={() => {
            notifyAttentionChanged()
            refresh().catch((err) => setActionError(err.message))
          }}
        />
      )}
      <PlaceSettings
        plan={plan}
        procedures={procedures}
        onChanged={refresh}
      />
      <ProcedureList
        procedures={procedures}
        readOnly={cancelled || early}
        onChange={(changed) => {
          setData({ ...data, procedures: procedures.map((item) => (item.id === changed.id ? changed : item)) })
          // пропуск міг додати процедуру в кінець курсу або прибрати додану
          refresh().catch((err) => setActionError(err.message))
        }}
      />
    </div>
  )
}
