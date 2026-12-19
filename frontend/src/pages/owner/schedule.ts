/* Дати в часовому поясі клініки. Графік лікування рахує бекенд. */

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
