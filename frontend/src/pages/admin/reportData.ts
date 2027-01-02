import * as api from '../../api/admin'
import { addDays, dayKey, fromKey, fullDate } from '../owner/schedule'

/** Дані «Аналітики» й друкованого звіту (`ReportPrintPage`): лише наявні API звітів, без змін бекенду. */

export type ReportSource = { period: api.Period } | { from: string; to: string }

export interface Report {
  from: string
  to: string
  previousFrom: string
  previousTo: string
  /** поточні тиждень, місяць, рік (дані дашборда) чи довільні дати */
  kind: api.Period | 'range'
  summary: api.Summary
  previous: api.Totals
  /** лише для тижня, місяця й року: API рахує нових пацієнтів тільки в дашборді */
  newPatients: number | null
  series: api.Dashboard['series']
  granularity: api.Dashboard['granularity']
  /** «Популярні послуги»: перші 5, як на дашборді */
  topServices: api.ServiceRow[]
  vets: api.VetRow[]
  /** відповідь дашборда (тиждень, місяць, рік): прийоми сьогодні, нагадування, останні прийоми; для довільних дат — `null` */
  dashboard: api.Dashboard | null
}

const KEY = /^\d{4}-\d{2}-\d{2}$/
const CANCELLED: api.Status[] = ['CANCELLED', 'CANCELLED_BY_CLINIC']
const monthName = new Intl.DateTimeFormat('uk-UA', { month: 'long', timeZone: 'UTC' })

/** З адреси: `?period=week|month|year` або `?from=&to=` (YYYY-MM-DD, початок не пізніше кінця). */
export function parseSource(params: URLSearchParams): ReportSource | null {
  const period = params.get('period')
  if (period === 'week' || period === 'month' || period === 'year') return { period }
  const from = params.get('from') ?? ''
  const to = params.get('to') ?? ''
  return KEY.test(from) && KEY.test(to) && from <= to ? { from, to } : null
}

/** останній день місяця, у якому лежить `key` */
const lastDay = (key: string) => addDays(`${nextMonth(key)}-01`, -1)
/** «2026-12» → «2027-01»; приймає і день («2026-12-05») */
function nextMonth(key: string) {
  const year = Number(key.slice(0, 4))
  const month = Number(key.slice(5, 7))
  return month === 12 ? `${year + 1}-01` : `${year}-${String(month + 1).padStart(2, '0')}`
}
export const isFullMonth = (from: string, to: string) => from.endsWith('-01') && to === lastDay(from)
export const isFullYear = (from: string, to: string) => from.endsWith('-01-01') && to === `${from.slice(0, 4)}-12-31`
export const daysIn = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000) + 1

/** Попередній період: місяць → попередній місяць, рік → попередній рік, інакше стільки ж днів перед початком (тиждень — попередній тиждень). */
export function previousRange(from: string, to: string): [string, string] {
  if (isFullYear(from, to)) {
    const year = Number(from.slice(0, 4)) - 1
    return [`${year}-01-01`, `${year}-12-31`]
  }
  if (isFullMonth(from, to)) {
    const end = addDays(from, -1)
    return [`${end.slice(0, 7)}-01`, end]
  }
  return [addDays(from, -daysIn(from, to)), addDays(from, -1)]
}

/** Як `reports.change` на бекенді: % до попереднього, `null`, якщо там 0. */
export const change = (current: number, previous: number) =>
  previous ? Math.round(((current - previous) * 1000) / previous) / 10 : null

/** «грудень 2026», «2026 рік», «21.12 – 27.12.2026», «01.12.2026 – 26.12.2026» */
export function periodName(from: string, to: string) {
  if (isFullYear(from, to)) return `${from.slice(0, 4)} рік`
  if (isFullMonth(from, to)) return `${monthName.format(fromKey(from))} ${from.slice(0, 4)}`
  const start = fullDate(fromKey(from))
  return `${from.slice(0, 4) === to.slice(0, 4) ? start.slice(0, 5) : start} – ${fullDate(fromKey(to))}`
}

/** Назва файлу PDF: «Звіт VetConnect 2026-12», «Звіт VetConnect 2026», «Звіт VetConnect 2026-12-21 – 2026-12-27» */
export function documentTitle(from: string, to: string) {
  if (isFullYear(from, to)) return `Звіт VetConnect ${from.slice(0, 4)}`
  if (isFullMonth(from, to)) return `Звіт VetConnect ${from.slice(0, 7)}`
  return `Звіт VetConnect ${from} – ${to}`
}

/** Прийоми без скасованих по днях (до 62 днів) або по місяцях — так само, як `series` дашборда. */
export function seriesFrom(appointments: Pick<api.AdminAppointment, 'starts_at' | 'status'>[], from: string, to: string) {
  const counts = new Map<string, number>()
  for (const item of appointments) {
    if (CANCELLED.includes(item.status)) continue
    const day = dayKey(new Date(item.starts_at))
    counts.set(day, (counts.get(day) ?? 0) + 1)
  }
  if (daysIn(from, to) <= 62) {
    const series = []
    for (let day = from; day <= to; day = addDays(day, 1)) series.push({ date: day, appointments: counts.get(day) ?? 0 })
    return { series, granularity: 'day' as const }
  }
  const series = []
  for (let month = from.slice(0, 7); month <= to.slice(0, 7); month = nextMonth(month)) {
    let total = 0
    for (const [day, n] of counts) if (day.startsWith(month)) total += n
    series.push({ date: `${month}-01`, appointments: total })
  }
  return { series, granularity: 'month' as const }
}

async function allAppointments(from: string, to: string) {
  const items: api.AdminAppointment[] = []
  for (let offset = 0; ; offset += 100) {
    const page = await api.fetchAppointments({ date_from: from, date_to: to, vet_id: '', status: '' }, 100, offset)
    items.push(...page.items)
    if (items.length >= page.total || page.items.length === 0) return items
  }
}

export async function loadReport(source: ReportSource): Promise<Report> {
  if ('period' in source) {
    const dashboard = await api.fetchDashboard(source.period)
    const [previousFrom, previousTo] = previousRange(dashboard.date_from, dashboard.date_to)
    const [summary, previous] = await Promise.all([
      api.fetchSummary(dashboard.date_from, dashboard.date_to),
      api.fetchSummary(previousFrom, previousTo),
    ])
    return {
      from: dashboard.date_from,
      to: dashboard.date_to,
      previousFrom,
      previousTo,
      kind: source.period,
      summary,
      previous: previous.totals,
      newPatients: dashboard.new_patients,
      series: dashboard.series,
      granularity: dashboard.granularity,
      topServices: dashboard.services,
      vets: dashboard.vets,
      dashboard,
    }
  }
  const { from, to } = source
  const [previousFrom, previousTo] = previousRange(from, to)
  const [summary, previous, appointments] = await Promise.all([
    api.fetchSummary(from, to),
    api.fetchSummary(previousFrom, previousTo),
    allAppointments(from, to),
  ])
  return {
    from,
    to,
    previousFrom,
    previousTo,
    kind: 'range',
    summary,
    previous: previous.totals,
    newPatients: null,
    ...seriesFrom(appointments, from, to),
    // графік — лише послуги з прийомами: рядок стаціонару рахує доби, не прийоми
    topServices: summary.services.filter((service) => service.days == null).slice(0, 5),
    vets: summary.vets,
    dashboard: null,
  }
}
