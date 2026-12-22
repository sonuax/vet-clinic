import type * as api from '../api/clinic'
import vaccineDue from '../assets/vac-due.svg'
import vaccine from '../assets/vac.svg'
import { dayKey, daysBetween, fullDate } from '../pages/owner/schedule'

export function Vaccinations({ plans, procedures, records = [] }: { plans: api.TreatmentPlan[]; procedures: api.Procedure[]; records?: api.MedicalRecord[] }) {
  const now = new Date()
  // «Наступне щеплення» з дати, яку лікар вказав при вакцинації: за кожною вакциною береться останній запис
  const latest = new Map<string, api.MedicalRecord>()
  for (const record of [...records].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
    if (record.record_type === 'VACCINATION' && record.vaccine_name) latest.set(record.vaccine_name.toLowerCase(), record)
  }
  const upcoming = [...latest.values()]
    .filter((record) => record.next_vaccination_date)
    .map((record) => {
      const date = new Date(`${record.next_vaccination_date}T12:00:00`)
      const passed = dayKey(date) < dayKey(now)
      return { record, date, due: passed || daysBetween(dayKey(now), dayKey(date)) <= 30, passed }
    })
    .sort((a, b) => a.date.getTime() - b.date.getTime())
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
      {items.length === 0 && upcoming.length === 0 && <p className="muted">Записів про щеплення немає.</p>}
      <ul className="vaccines">
        {upcoming.map(({ record, date, due, passed }) => (
          <li key={`record-${record.id}`} className="small">
            <img src={due ? vaccineDue : vaccine} alt="" />
            <strong>Наступне щеплення: {record.vaccine_name}</strong>
            <span className={due ? 'soon' : 'muted'}>{passed ? `прострочено з ${fullDate(date)}` : fullDate(date)}</span>
          </li>
        ))}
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
