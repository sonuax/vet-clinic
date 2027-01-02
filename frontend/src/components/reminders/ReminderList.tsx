import type { ReactNode } from 'react'
import { LEAD, type ReminderChannel, type ReminderEvent, type ReminderKind } from '../../api/reminders'
import bell from '../../assets/ch-bell.svg'
import mail from '../../assets/ch-mail.svg'
import send from '../../assets/ch-send.svg'
import clock from '../../assets/meta-clock.svg?raw'
import calendarIcon from '../../assets/rem-calendar.svg'
import pillIcon from '../../assets/rem-pill.svg'
import syringe from '../../assets/rem-syringe.svg'
import { PetPhoto } from '../../pages/owner/PetPhoto'
import { addDays, dayKey, longDate, shortDate, timeLabel } from '../../pages/owner/schedule'
import { Icon } from '../Icon'

const KIND_ICON: Record<ReminderKind, string> = {
  APPOINTMENT_24H: calendarIcon,
  APPOINTMENT_2H: calendarIcon,
  PROCEDURE: pillIcon,
  PROCEDURE_DUE: pillIcon,
  VACCINATION: syringe,
  NEXT_VACCINATION: syringe,
  FOLLOW_UP: calendarIcon,
  VISIT_CANCELLED: calendarIcon,
  VISIT_MOVED: calendarIcon,
  PLAN_COMPLETED: pillIcon,
  UNMARKED_DOSES: pillIcon,
  HOSPITAL_ADMITTED: calendarIcon,
  HOSPITAL_DISCHARGED: calendarIcon,
}
const CHANNEL: Record<ReminderChannel, { icon: string; label: string }> = {
  TELEGRAM: { icon: send, label: 'Telegram' },
  EMAIL: { icon: mail, label: 'Email' },
  IN_APP: { icon: bell, label: 'На сайті' },
}
const STATUS_LABEL = { PENDING: 'очікує', SENT: 'надіслано', FAILED: 'не вдалося', CANCELLED: 'скасовано' }
const MARK = { PENDING: '', SENT: '✓', FAILED: '✕', CANCELLED: '' }

/** Розділи за днем: «Сьогодні», «Завтра» / «Вчора», далі за датою. */
export function sections(events: ReminderEvent[], direction: 'upcoming' | 'sent'): [string, ReminderEvent[]][] {
  const today = dayKey(new Date())
  const label = (event: ReminderEvent) => {
    const key = dayKey(event.at)
    if (key === today) return 'Сьогодні'
    if (direction === 'upcoming') return key === addDays(today, 1) ? 'Завтра' : 'Далі цього тижня'
    return key === addDays(today, -1) ? 'Вчора' : longDate(event.at)
  }
  const result: [string, ReminderEvent[]][] = []
  for (const event of events) {
    const name = label(event)
    const last = result[result.length - 1]
    if (last && last[0] === name) last[1].push(event)
    else result.push([name, [event]])
  }
  return result
}

export function ReminderGroups({
  events,
  direction,
  showOwner,
  action,
}: {
  events: ReminderEvent[]
  direction: 'upcoming' | 'sent'
  showOwner?: boolean
  /** кнопка в рядку, наприклад «Прочитано» */
  action?: (event: ReminderEvent) => ReactNode
}) {
  const today = dayKey(new Date())
  const tomorrow = addDays(today, 1)
  return (
    <>
      {sections(events, direction).map(([name, items]) => (
        <section key={name} className="reminder-group">
          <h2 className="block-title">{name}</h2>
          <ul>
            {items.map((event) => {
              const unread = event.channels.some((item) => item.channel === 'IN_APP' && item.status === 'SENT' && !item.read_at)
              // у «Майбутніх» лише дальші дні показують дату; у «Надісланих» дату показує розділ
              const withDate = direction === 'upcoming' && dayKey(event.at) > tomorrow
              return (
                <li key={event.key} className={`row reminder${unread ? ' unread' : ''}`}>
                  <PetPhoto pet={{ name: event.petName, species: event.petSpecies, species_group: event.petGroup, photo_url: event.petPhoto }} size={44} />
                  <span className="row-body">
                    <strong>
                      <img src={KIND_ICON[event.kind]} alt="" />
                      {event.title}
                      {unread && <span className="new-dot" role="img" aria-label="нове" />}
                    </strong>
                    <span className="small muted">
                      {[event.details, showOwner ? `власник: ${event.ownerName}` : ''].filter(Boolean).join(' · ')}
                    </span>
                  </span>
                  <span className="reminder-side">
                    <span className="channels">
                      {event.channels.map((item) => {
                        const channel = CHANNEL[item.channel]
                        const retry = item.status === 'PENDING' && item.error
                        const text = `${channel.label}: ${STATUS_LABEL[item.status]}${item.error ? ` (${item.error})` : ''}`
                        return (
                          <span key={item.id} className={`chan ${item.status.toLowerCase()}${retry ? ' retry' : ''}`} title={text}>
                            <img src={channel.icon} alt={text} />
                            {MARK[item.status] && <b aria-hidden>{MARK[item.status]}</b>}
                          </span>
                        )
                      })}
                    </span>
                    <span className="reminder-lead small" title="Коли або чому надходить нагадування">{LEAD[event.kind]}</span>
                    <span className="send-time small muted">
                      <Icon svg={clock} />
                      {withDate && `${shortDate(event.at)} · `}
                      {timeLabel(event.at)}
                    </span>
                    {action?.(event)}
                  </span>
                </li>
              )
            })}
          </ul>
        </section>
      ))}
      <p className="legend small muted">
        {(['TELEGRAM', 'EMAIL', 'IN_APP'] as const).map((channel) => (
          <span key={channel}>
            <img src={CHANNEL[channel].icon} alt="" /> {channel === 'IN_APP' ? 'на сайті' : CHANNEL[channel].label}
          </span>
        ))}
        <span className="legend-status"><b className="ok">✓</b> надіслано</span>
        <span className="legend-status"><b className="bad">✕</b> не вдалося</span>
      </p>
    </>
  )
}
