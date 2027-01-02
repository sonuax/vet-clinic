/* Дати в часовому поясі клініки. Графік лікування рахує бекенд. */
import type { Appointment, MedicalRecord, Prescription, Procedure } from '../../api/clinic'

const TIME_ZONE = 'Europe/Kyiv'
const HOUR = 3_600_000

const format = (locale: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat(locale, { timeZone: TIME_ZONE, ...options })

const keyFormat = format('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit' })
const timeFormat = format('uk-UA', { hour: '2-digit', minute: '2-digit' })
const dayFormat = format('uk-UA', { day: 'numeric' })
const monthFormat = format('uk-UA', { month: 'short' })
const longFormat = format('uk-UA', { day: 'numeric', month: 'long' })

/** YYYY-MM-DD за часом клініки */
export const dayKey = (date: Date) => keyFormat.format(date)
export const timeLabel = (date: Date) => timeFormat.format(date)
export const dayLabel = (date: Date) => dayFormat.format(date)
export const monthLabel = (date: Date) => monthFormat.format(date).replace('.', '')
export const longDate = (date: Date) => longFormat.format(date)
export const daysBetween = (fromKey: string, toKey: string) =>
  Math.round((Date.parse(toKey) - Date.parse(fromKey)) / (24 * HOUR))

export function plural(count: number, one: string, few: string, many: string) {
  const [units, tens] = [count % 10, count % 100]
  if (units === 1 && tens !== 11) return one
  if (units >= 2 && units <= 4 && (tens < 12 || tens > 14)) return few
  return many
}

const weekdayFormat = format('uk-UA', { weekday: 'short' })

/** Ключ доби через days днів */
export const addDays = (key: string, days: number) => new Date(Date.parse(key) + days * 24 * HOUR).toISOString().slice(0, 10)
/** Полудень UTC — та сама календарна доба в часовому поясі клініки */
export const fromKey = (key: string) => new Date(`${key}T12:00:00Z`)
export const weekdayLabel = (date: Date) => weekdayFormat.format(date)
export const isSunday = (key: string) => fromKey(key).getUTCDay() === 0

const HOUR_MS = HOUR
/** Понеділок тижня, в який входить доба */
export const monday = (key: string) => addDays(key, -((fromKey(key).getUTCDay() + 6) % 7))
export const shortDate = (date: Date) => format('uk-UA', { day: '2-digit', month: '2-digit' }).format(date)
export const fullDate = (date: Date) => format('uk-UA', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(date)
export const price = (value: string) => `${Number(value).toLocaleString('uk-UA')} ₴`
/** Склеює непорожні значення через « · »: порожні й «-» (як «не вказано») пропускаються */
export const joinFilled = (values: (string | null | undefined | false)[], separator = ' · ') =>
  values.filter((value): value is string => !!value && /[\p{L}\p{N}]/u.test(value)).join(separator)

/** Значення поля або «—», якщо порожнє чи складається лише з дефіса */
export const orDash = (value: string | null | undefined) => joinFilled([value]) || '—'

/** Короткий заголовок запису за його типом (діагноз, вакцина або результат) */
export const recordTitle = (record: { record_type: string; diagnosis: string | null; vaccine_name: string | null }) =>
  record.record_type === 'VACCINATION' ? `Вакцинація: ${record.vaccine_name ?? ''}` : record.diagnosis || 'Огляд'

/** Рядок візиту в історії власника: вакцина з датою наступної, результат процедури або діагноз */
export function visitSummary(record: Pick<MedicalRecord, 'record_type' | 'diagnosis' | 'vaccine_name' | 'next_vaccination_date'>) {
  if (record.record_type !== 'VACCINATION') return record.diagnosis || 'Огляд'
  const next = record.next_vaccination_date
  return joinFilled([record.vaccine_name, next && `наступне щеплення: ${fullDate(fromKey(next))}`]) || 'Вакцинація'
}

/** Стан візиту без запису лікаря */
export const VISIT_STATUS = {
  SCHEDULED: 'Лікар ще не додав висновок',
  COMPLETED: 'Лікар ще не додав висновок',
  CANCELLED: 'Скасовано',
  NO_SHOW: 'Не з’явилися',
  CANCELLED_BY_CLINIC: 'Скасовано клінікою',
}

/** Стан візиту власника; для скасованого клінікою — з причиною */
export const visitStatus = (item: Pick<Appointment, 'status' | 'cancel_reason'>) =>
  item.status === 'CANCELLED_BY_CLINIC' && item.cancel_reason ? `Скасовано клінікою: ${item.cancel_reason}` : VISIT_STATUS[item.status]

/** Форма запису з тією самою твариною й послугою (після скасування клінікою) */
export const bookAgainUrl = (petId: number, serviceId: number | null) =>
  `/owner/appointments/new?pet=${petId}${serviceId ? `&service=${serviceId}` : ''}`

/** Найближчий запланований прийом тварини на цю послугу: щоб не записатися вдруге з посилання «Обрати інший час» */
export const existingBooking = <T extends Pick<Appointment, 'pet_id' | 'service_id' | 'status' | 'starts_at'>>(
  appointments: T[],
  petId: number | undefined,
  serviceId: number | null | undefined,
  now = new Date(),
) =>
  appointments
    .filter((item) => item.pet_id === petId && item.service_id === serviceId && item.status === 'SCHEDULED' && new Date(item.starts_at) > now)
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at))[0]

/** Форма запису на повторний огляд: тварина, «Профілактичний огляд» і той самий лікар */
export const followUpUrl = (petId: number, vetId: number | null) =>
  `/owner/appointments/new?pet=${petId}&visit=follow-up${vetId ? `&vet=${vetId}` : ''}`

/** Автор змінює запис до 23:59 наступного дня після створення за часом клініки (так само перевіряє бекенд) */
export const canEditRecord = (record: Pick<MedicalRecord, 'created_at'>, now = new Date()) =>
  dayKey(now) <= addDays(dayKey(new Date(record.created_at)), 1)

export const number = (value: string) => Number(value).toLocaleString('uk-UA')
export const initials = (name: string) => name.split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toUpperCase()

export function inDays(date: Date) {
  const days = daysBetween(dayKey(new Date()), dayKey(date))
  if (days === 0) return 'сьогодні'
  if (days === 1) return 'завтра'
  return `через ${days} ${plural(days, 'день', 'дні', 'днів')}`
}

/** Вік на сьогодні або на дату `at` (у виписці — на день прийому) */
export function age(birth: string, at = new Date()) {
  const born = new Date(birth)
  const now = at
  let months = (now.getFullYear() - born.getFullYear()) * 12 + now.getMonth() - born.getMonth()
  if (now.getDate() < born.getDate()) months -= 1
  if (months < 12) return `${months} ${plural(months, 'місяць', 'місяці', 'місяців')}`
  const years = Math.floor(months / 12)
  return `${years} ${plural(years, 'рік', 'роки', 'років')}`
}

/** Перший і останній день курсу за призначеннями; «день N з M» — лише якщо сьогодні всередині */
export function courseProgress(prescriptions: Prescription[]) {
  if (!prescriptions.length) return null
  const spans = prescriptions.map((item) => {
    const first = Date.parse(item.first_dose_at)
    const count =
      item.interval_hours && item.duration_days ? Math.max(1, Math.floor((item.duration_days * 24) / item.interval_hours)) : 1
    return [first, first + (count - 1) * (item.interval_hours ?? 0) * HOUR_MS]
  })
  const start = dayKey(new Date(Math.min(...spans.map((span) => span[0]))))
  const end = dayKey(new Date(Math.max(...spans.map((span) => span[1]))))
  const day = daysBetween(start, dayKey(new Date())) + 1
  const total = daysBetween(start, end) + 1
  return { start, end, day, total, current: day >= 1 && day <= total }
}

/** Статус курсу в картці тварини: «день 3 з 7»; курс, довший за 30 днів, — «до 25 червня» */
export function courseStatus(progress: { day: number; total: number; end: string }) {
  return progress.total > 30 ? `На лікуванні · до ${longDate(fromKey(progress.end))}` : `На лікуванні · день ${progress.day} з ${progress.total}`
}

/** ISO з UTC → значення datetime-local за часом клініки */
export const toClinicInput = (iso: string) => `${dayKey(new Date(iso))}T${timeLabel(new Date(iso))}`

/** Значення datetime-local, введене за часом клініки, → ISO з UTC */
export function fromClinicInput(value: string) {
  const guess = Date.parse(`${value}:00Z`)
  const offset = (moment: number) => Date.parse(`${keyFormat.format(moment)}T${timeFormat.format(moment)}:00Z`) - moment
  // друге наближення — на випадок переходу на літній чи зимовий час
  return new Date(guess - offset(guess - offset(guess))).toISOString()
}

/** Власник змінює свою відмітку до 23:59 наступного дня після `scheduled_at` за часом клініки (так само перевіряє бекенд) */
export const canChangeMark = (item: Pick<Procedure, 'status' | 'scheduled_at' | 'place' | 'plan_closed'> & { kind?: Procedure['kind'] }, now = new Date()) =>
  !item.plan_closed && item.place === 'HOME' && item.kind !== 'VACCINATION' && (item.status === 'DONE' || item.status === 'SKIPPED') && dayKey(now) <= addDays(dayKey(new Date(item.scheduled_at)), 1)

/** «відмітка: Олена Коваль, 09:12» — хто й коли відмітив процедуру; для іншого дня додається дата */
export function markedBy(item: Pick<Procedure, 'status' | 'completed_at' | 'completed_by_name'>) {
  if (item.status === 'PLANNED' || !item.completed_at || !item.completed_by_name) return null
  const at = new Date(item.completed_at)
  const when = dayKey(at) === dayKey(new Date()) ? timeLabel(at) : `${shortDate(at)} ${timeLabel(at)}`
  return `відмітка: ${item.completed_by_name}, ${when}`
}

export type TimeUnit = 'hour' | 'day' | 'week'
export const UNIT_HOURS: Record<TimeUnit, number> = { hour: 1, day: 24, week: 168 }
export const UNIT_LABEL: Record<TimeUnit, string> = { hour: 'години', day: 'дні', week: 'тижні' }

/** Найбільша одиниця, у якій значення ціле: 168 год → 1 тиждень, 36 год → 36 годин */
export function splitHours(hours: number): { value: number; unit: TimeUnit } {
  const unit = (['week', 'day'] as const).find((item) => hours % UNIT_HOURS[item] === 0) ?? 'hour'
  return { value: hours / UNIT_HOURS[unit], unit }
}

/** «кожні 12 год», «щодня», «щотижня», «кожні 2 тижні» */
export function intervalLabel(hours: number) {
  const { value, unit } = splitHours(hours)
  if (unit === 'hour') return value === 1 ? 'щогодини' : `кожні ${value} год`
  if (value === 1) return unit === 'day' ? 'щодня' : 'щотижня'
  return `кожні ${value} ${unit === 'day' ? plural(value, 'день', 'дні', 'днів') : plural(value, 'тиждень', 'тижні', 'тижнів')}`
}

/** «10 днів», «4 тижні» */
export function durationLabel(days: number) {
  const { value, unit } = splitHours(days * 24)
  return `${value} ${unit === 'week' ? plural(value, 'тиждень', 'тижні', 'тижнів') : plural(value, 'день', 'дні', 'днів')}`
}
