import { request } from './client'
import { list, type SpeciesGroup } from './clinic'

export type ReminderStatus = 'PENDING' | 'SENT' | 'FAILED' | 'CANCELLED'
export type ReminderChannel = 'EMAIL' | 'TELEGRAM' | 'IN_APP'
export type ReminderKind =
  | 'APPOINTMENT_24H' | 'APPOINTMENT_2H' | 'PROCEDURE' | 'PROCEDURE_DUE' | 'VACCINATION' | 'NEXT_VACCINATION' | 'FOLLOW_UP'
  | 'VISIT_CANCELLED' | 'VISIT_MOVED' | 'PLAN_COMPLETED' | 'UNMARKED_DOSES'
  | 'HOSPITAL_ADMITTED' | 'HOSPITAL_DISCHARGED'

/** Одне нагадування в одному каналі. */
export interface Reminder {
  id: number
  kind: ReminderKind
  channel: ReminderChannel
  status: ReminderStatus
  remind_at: string
  event_at: string
  sent_at: string | null
  read_at: string | null
  error: string | null
  title: string
  details: string
  pet_id: number
  pet_name: string
  pet_species: string
  pet_species_group: SpeciesGroup
  pet_photo_url: string | null
  owner_name: string
  appointment_id: number | null
  procedure_id: number | null
  medical_record_id: number | null
  plan_id: number | null
  vet_id: number | null
  service_id: number | null
  /** після скасування клінікою тварину вже записано на ту саму послугу */
  rebooked: boolean
  procedure_place: 'HOME' | 'CLINIC' | null
  procedure_status: 'PLANNED' | 'DONE' | 'SKIPPED' | 'CANCELLED' | null
}

/** За скільки до події приходить нагадування. */
export const LEAD: Record<ReminderKind, string> = {
  APPOINTMENT_24H: 'за 24 год',
  APPOINTMENT_2H: 'за 2 год',
  PROCEDURE: 'за 30 хв',
  PROCEDURE_DUE: 'час процедури',
  VACCINATION: 'за 3 дні',
  NEXT_VACCINATION: 'за 3 дні',
  FOLLOW_UP: 'за 3 дні',
  VISIT_CANCELLED: 'скасування',
  VISIT_MOVED: 'зміна лікаря',
  PLAN_COMPLETED: 'курс завершено',
  UNMARKED_DOSES: 'дози без відмітки',
  HOSPITAL_ADMITTED: 'госпіталізація',
  HOSPITAL_DISCHARGED: 'виписка',
}

const DAY = 24 * 3_600_000

/** Майбутні: ще не надіслані, на тиждень уперед (щеплення нагадуються за 3 дні, тож із запасом). */
export const fetchUpcoming = () =>
  list<Reminder>(`/reminders?status=PENDING&date_to=${encodeURIComponent(new Date(Date.now() + 9 * DAY).toISOString())}`)

/** Надіслані й невдалі за останній місяць, новіші першими. */
export const fetchSent = () =>
  list<Reminder>(
    `/reminders?status=SENT&status=FAILED&newest_first=true&date_from=${encodeURIComponent(new Date(Date.now() - 30 * DAY).toISOString())}`,
  )

/** Найближчі заплановані (від найранішого); для картки на головній вистачає першої сторінки. */
export const fetchNearest = (petId: number | null) =>
  request<{ items: Reminder[] }>(`/reminders?status=PENDING&limit=50${petId === null ? '' : `&pet_id=${petId}`}`).then((page) => page.items)

/** Нагадування власнику про один прийом: канал, статус, час */
export const fetchAppointmentReminders = (appointmentId: number) => list<Reminder>(`/reminders?appointment_id=${appointmentId}`)

export interface TestResult {
  results: { channel: ReminderChannel; ok: boolean; error: string | null }[]
  retry_after: number
}

/** Тестове повідомлення в усі ввімкнені канали; не частіше разу на 30 секунд. */
export const sendTest = () => request<TestResult>('/reminders/test', { method: 'POST' })

export const fetchChannels = () => request<{ email: boolean; telegram: boolean }>('/reminders/channels')
export const fetchUnread = () => request<{ count: number }>('/reminders/unread-count')

const post = (path: string) => request<{ count: number }>(path, { method: 'POST' })
export const markRead = (id: number) => post(`/reminders/${id}/read`)
export const markAllRead = () => post('/reminders/read-all')

/** Подія, про яку нагадують, одним рядком: канали окремо. */
export interface ReminderEvent {
  key: string
  at: Date
  petId: number
  petName: string
  petSpecies: string
  petGroup: SpeciesGroup
  petPhoto: string | null
  ownerName: string
  kind: ReminderKind
  title: string
  details: string
  procedureId: number | null
  vetId: number | null
  serviceId: number | null
  rebooked: boolean
  /** кнопки «Виконано» / «Пропущено»: у нагадуванні в момент процедури «вдома», поки її не відмічено */
  canMark: boolean
  channels: Reminder[]
}

export function groupEvents(items: Reminder[]): ReminderEvent[] {
  const groups = new Map<string, ReminderEvent>()
  for (const item of items) {
    const key = `${item.appointment_id ?? ''}/${item.procedure_id ?? ''}/${item.medical_record_id ?? ''}/${item.plan_id ?? ''}/${item.kind}/${item.event_at}${item.kind.startsWith('VISIT') ? `/${item.remind_at}` : ''}`
    const group = groups.get(key)
    if (group) {
      group.channels.push(item)
      continue
    }
    groups.set(key, {
      key,
      at: new Date(item.sent_at ?? item.remind_at),
      petId: item.pet_id,
      petName: item.pet_name,
      petSpecies: item.pet_species,
      petGroup: item.pet_species_group,
      petPhoto: item.pet_photo_url,
      ownerName: item.owner_name,
      kind: item.kind,
      title: item.title,
      details: item.details,
      procedureId: item.procedure_id,
      vetId: item.vet_id,
      serviceId: item.service_id,
      rebooked: item.rebooked,
      canMark: item.kind === 'PROCEDURE_DUE' && item.procedure_place === 'HOME' && item.procedure_status === 'PLANNED',
      channels: [item],
    })
  }
  const order: Record<ReminderChannel, number> = { TELEGRAM: 0, EMAIL: 1, IN_APP: 2 }
  for (const group of groups.values()) group.channels.sort((a, b) => order[a.channel] - order[b.channel])
  return [...groups.values()]
}
