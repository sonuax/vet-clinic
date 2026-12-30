import type { User } from '../../api/auth'
import type { Reminder, ReminderChannel } from '../../api/reminders'
import { dayKey, longDate, timeLabel } from '../../pages/owner/schedule'

export const CHANNEL_NAME: Record<ReminderChannel, string> = { TELEGRAM: 'Telegram', EMAIL: 'Email', IN_APP: 'На сайті' }
const ORDER: ReminderChannel[] = ['TELEGRAM', 'EMAIL', 'IN_APP']
const HOUR = 3_600_000
/** Повідомлення про зміни надсилаються одразу, «запланованими» вони не бувають. */
const NOTICES = new Set(['VISIT_CANCELLED', 'VISIT_MOVED', 'PLAN_COMPLETED', 'UNMARKED_DOSES'])
/** Рекомендовані дати без точного часу. */
const DATE_ONLY = new Set(['FOLLOW_UP', 'NEXT_VACCINATION'])

/** Зовнішні канали, куди нагадування підуть власнику: налаштовані на сервері й увімкнені в профілі. */
export function externalChannels(user: Pick<User, 'notify_email' | 'notify_telegram' | 'telegram_connected'>, server: { email: boolean; telegram: boolean }) {
  const result: ReminderChannel[] = []
  if (server.telegram && user.notify_telegram && user.telegram_connected) result.push('TELEGRAM')
  if (server.email && user.notify_email) result.push('EMAIL')
  return result
}

export const channelList = (channels: ReminderChannel[]) =>
  ORDER.filter((channel) => channels.includes(channel)).map((channel) => CHANNEL_NAME[channel]).join(', ')

/** Найближче заплановане нагадування (усі його канали): «Кнопа: Профілактичний огляд · 22 червня, 10:00». */
export function nearestReminder(items: Reminder[]) {
  const pending = items
    .filter((item) => item.status === 'PENDING' && !NOTICES.has(item.kind))
    .sort((a, b) => a.remind_at.localeCompare(b.remind_at) || a.id - b.id)
  const first = pending[0]
  if (!first) return null
  const same = pending.filter((item) => item.kind === first.kind && item.event_at === first.event_at && item.pet_id === first.pet_id)
  const at = new Date(first.event_at)
  const when = DATE_ONLY.has(first.kind) ? longDate(at) : `${longDate(at)}, ${timeLabel(at)}`
  return { title: `${first.title} · ${when}`, channels: channelList(same.map((item) => item.channel)) }
}

const moment = (date: Date, now: Date) => (dayKey(date) === dayKey(now) ? `сьогодні о ${timeLabel(date)}` : `${longDate(date)} о ${timeLabel(date)}`)

/** Рядок про нагадування для одного прийому. */
export function visitReminderText(items: Reminder[] | null, startsAt: Date, now = new Date()) {
  const visit = (items ?? []).filter((item) => item.kind.startsWith('APPOINTMENT_') && item.status !== 'CANCELLED')
  const pending = [...new Set(visit.filter((item) => item.status === 'PENDING').map((item) => item.remind_at))].sort().map((iso) => new Date(iso))
  const sent = visit.some((item) => item.status === 'SENT')
  if (sent && pending.length) return `Нагадування надіслано · наступне ${moment(pending[0], now)}`
  if (sent) return 'Нагадування надіслано'
  if (pending.length) return `Нагадаємо ${pending.map((date) => moment(date, now)).join(' і ')}`
  // нагадувань ще немає (або не вдалося завантажити): за правилом сервера
  const left = startsAt.getTime() - now.getTime()
  if (left > 24 * HOUR) return 'Нагадаємо за 24 год і за 2 год'
  if (left > 2 * HOUR) return 'Нагадаємо за 2 год'
  return null
}
