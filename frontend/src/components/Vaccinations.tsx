import type * as api from '../api/clinic'
import vaccineDue from '../assets/vac-due.svg'
import vaccine from '../assets/vac.svg'
import { dayKey, daysBetween, fullDate } from '../pages/owner/schedule'

export function Vaccinations({ plans, procedures }: { plans: api.TreatmentPlan[]; procedures: api.Procedure[] }) {
  const now = new Date()
  const items = plans
    .filter((plan) => plan.status !== 'CANCELLED')
    .flatMap((plan) => plan.prescriptions)
    .filter((item) => item.kind === 'VACCINATION')
    .map((item) => {
      const own = procedures.filter((dose) => dose.prescription_id === item.id)
      const next = own.find((dose) => dose.status === 'PLANNED' && new Date(dose.scheduled_at) >= now)
      const overdue = own.find((dose) => dose.status === 'PLANNED' && new Date(dose.scheduled_at) < now)
      const done = own.filter((dose) => dose.status === 'DONE').at(-1)
      if (next) {
        const date = new Date(next.scheduled_at)
        return { item, text: `наступне ${fullDate(date)}`, due: daysBetween(dayKey(now), dayKey(date)) <= 30 }
      }
      if (overdue) return { item, text: `прострочено з ${fullDate(new Date(overdue.scheduled_at))}`, due: true }
      return { item, text: done ? `зроблено ${fullDate(new Date(done.scheduled_at))}` : '—', due: false }
    })

  return (
    <section>
      <h2 className="block-title">Щеплення</h2>
      {items.length === 0 && <p className="muted">Записів про щеплення немає.</p>}
      <ul className="vaccines">
        {items.map(({ item, text, due }) => (
          <li key={item.id} className="small">
            <img src={due ? vaccineDue : vaccine} alt="" />
            <strong>{item.name}</strong>
            <span className={due ? 'soon' : 'muted'}>{text}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
