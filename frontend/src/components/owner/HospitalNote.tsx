import type { HospitalStay } from '../../api/clinic'
import { price } from '../../pages/owner/schedule'
import { daysText, plannedCost, started, stayCost, stayMoment } from '../hospital'

/** Тварина в стаціонарі (або госпіталізація вже призначена): з якого часу, орієнтовна виписка й вартість. */
export function HospitalNote({ stay }: { stay: HospitalStay }) {
  const now = started(stay)
  return (
    <div className="hospital-note" id="hospital" role="status">
      <span className="status-tag st-SCHEDULED">{now ? 'У стаціонарі з' : 'Госпіталізація —'} {stayMoment(stay.admitted_at)}</span>
      <span className="small">
        Орієнтовна виписка — <strong>{stayMoment(stay.planned_discharge_at)}</strong>
      </span>
      <span className="small">
        {now ? 'Поточна вартість' : 'Орієнтовна вартість'}: <strong>{now ? stayCost(stay) : plannedCost(stay)}</strong>{' '}
        <span className="muted">({price(stay.price_per_day)} за добу)</span>
      </span>
    </div>
  )
}

/** Рядок в історії курсу: підсумок перебування після виписки. */
export function stayLine(stay: HospitalStay | null) {
  if (!stay) return null
  if (stay.status === 'ACTIVE') return `Стаціонар: з ${stayMoment(stay.admitted_at)}, ще не виписано`
  if (!stay.days) return 'Госпіталізацію скасовано — оплати немає'
  return `Стаціонар: ${daysText(stay.days)} · ${price(stay.total ?? '0')}`
}
