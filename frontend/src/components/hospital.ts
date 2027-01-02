import { inHospital, type HospitalStay, type PrescriptionInput } from '../api/clinic'
import { addDays, dayKey, fromClinicInput, longDate, plural, price, timeLabel, toClinicInput } from '../pages/owner/schedule'

/** «1 доба», «3 доби», «5 діб» */
export const daysText = (days: number) => `${days} ${plural(days, 'доба', 'доби', 'діб')}`

/** «28 грудня, 12:00» */
export const stayMoment = (iso: string) => `${longDate(new Date(iso))}, ${timeLabel(new Date(iso))}`

/** Поточна (для активного) або підсумкова (після виписки) вартість: «2 доби · 900 ₴» */
export const stayCost = (stay: Pick<HospitalStay, 'current_days' | 'current_total'>) =>
  `${daysText(stay.current_days)} · ${price(stay.current_total)}`

const HOUR = 3_600_000

/** Госпіталізація вже почалася (час госпіталізації може бути й у майбутньому) */
export const started = (stay: Pick<HospitalStay, 'admitted_at'>, now = Date.now()) => Date.parse(stay.admitted_at) <= now

/** Діб — кількість ночей, як на бекенді: календарні дні між датами (час клініки), щонайменше одна */
export function nights(from: string, to: string) {
  const days = (Date.parse(dayKey(new Date(to))) - Date.parse(dayKey(new Date(from)))) / (24 * HOUR)
  return Math.max(1, Math.round(days))
}

/** «госпіталізація 10 січня, 09:30 · орієнтовна виписка 13 січня» або «у стаціонарі з 10 січня · виписка 13 січня» */
export function stayText(stay: Pick<HospitalStay, 'admitted_at' | 'planned_discharge_at'>, now = Date.now()) {
  const discharge = longDate(new Date(stay.planned_discharge_at))
  return started(stay, now)
    ? `у стаціонарі з ${longDate(new Date(stay.admitted_at))} · виписка ${discharge}`
    : `госпіталізація ${stayMoment(stay.admitted_at)} · орієнтовна виписка ${discharge}`
}

/** Орієнтовно до виписки */
export function plannedCost(stay: Pick<HospitalStay, 'admitted_at' | 'planned_discharge_at' | 'price_per_day'>) {
  const days = nights(stay.admitted_at, stay.planned_discharge_at)
  return `${daysText(days)} · ${price(String(days * Number(stay.price_per_day)))}`
}

/**
 * Орієнтовні дати стаціонару до попереднього перегляду (точні — з перегляду, бекенд враховує нічні години):
 * госпіталізація — за 30 хв до першої процедури «у стаціонарі», виписка — о 10:00 наступного дня після останньої.
 */
export function guessHospital(items: PrescriptionInput[]): { admitted: string; discharge: string } | null {
  const clinic = items.filter(inHospital)
  if (!clinic.length) return null
  const first = Math.min(...clinic.map((item) => Date.parse(item.first_dose_at)))
  const last = Math.max(
    ...clinic.map((item) => {
      const start = Date.parse(item.first_dose_at)
      if (!item.interval_hours || !item.duration_days) return start
      const doses = Math.max(1, Math.ceil((item.duration_days * 24) / item.interval_hours))
      return start + (doses - 1) * item.interval_hours * HOUR
    }),
  )
  const discharge = Date.parse(fromClinicInput(`${addDays(dayKey(new Date(last)), 1)}T10:00`))
  return {
    admitted: toClinicInput(new Date(first - 30 * 60_000).toISOString()),
    discharge: toClinicInput(new Date(discharge).toISOString()),
  }
}
