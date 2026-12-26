import { addDays, dayKey, daysBetween, longDate, timeLabel } from '../owner/schedule'

/** «у понеділок»: знахідний відмінок, тиждень починається з понеділка */
const WEEKDAYS = ['у понеділок', 'у вівторок', 'у середу', 'у четвер', 'у пʼятницю', 'у суботу', 'у неділю']

/**
 * Найближчий вільний час для лендингу: «сьогодні з 15:30», «завтра з 9:00», «у понеділок з 9:00» (до тижня наперед),
 * «29 грудня з 9:00». Дні й час — за часом клініки; null — вільного часу немає.
 */
export function freeTimeLabel(iso: string | null, now = new Date()) {
  if (!iso) return null
  const at = new Date(iso)
  const [day, today] = [dayKey(at), dayKey(now)]
  const ahead = daysBetween(today, day)
  const when =
    ahead <= 0 ? 'сьогодні' : day === addDays(today, 1) ? 'завтра' : ahead < 7 ? WEEKDAYS[(new Date(`${day}T12:00:00Z`).getUTCDay() + 6) % 7] : longDate(at)
  return `${when} з ${timeLabel(at).replace(/^0/, '')}`
}
