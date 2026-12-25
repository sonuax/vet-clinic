import { describe, expect, it } from 'vitest'
import type { Reminder } from '../../api/reminders'
import { externalChannels, nearestReminder, visitReminderText } from './summary'

const base = {
  kind: 'APPOINTMENT_24H', channel: 'IN_APP', status: 'PENDING', remind_at: '2027-06-21T07:00:00Z', event_at: '2027-06-22T07:00:00Z',
  sent_at: null, read_at: null, error: null, title: 'Кнопа: Профілактичний огляд', details: '', pet_id: 1, pet_name: 'Кнопа',
  appointment_id: 5, procedure_id: null, medical_record_id: null, plan_id: null,
} as unknown as Reminder
let id = 0
const r = (changes: Partial<Reminder>) => ({ ...base, id: ++id, ...changes }) as Reminder
const now = new Date('2027-06-20T09:00:00Z')
const starts = new Date('2027-06-22T07:00:00Z')

describe('нагадування про прийом', () => {
  it('ще не створені: за правилом сервера', () => {
    expect(visitReminderText([], starts, now)).toBe('Нагадаємо за 24 год і за 2 год')
    expect(visitReminderText(null, new Date('2027-06-20T15:00:00Z'), now)).toBe('Нагадаємо за 2 год')
    expect(visitReminderText([], new Date('2027-06-20T10:00:00Z'), now)).toBeNull()
  })
  it('заплановані: час кожного, канали не дублюються', () => {
    const items = [r({}), r({ channel: 'EMAIL' }), r({ kind: 'APPOINTMENT_2H', remind_at: '2027-06-22T05:00:00Z' })]
    expect(visitReminderText(items, starts, now)).toBe('Нагадаємо 21 червня о 10:00 і 22 червня о 08:00')
  })
  it('надіслані й скасовані', () => {
    const sent = r({ status: 'SENT', sent_at: '2027-06-21T07:00:00Z' })
    expect(visitReminderText([sent, r({ kind: 'APPOINTMENT_2H', remind_at: '2027-06-22T05:00:00Z' })], starts, now)).toBe('Нагадування надіслано · наступне 22 червня о 08:00')
    expect(visitReminderText([sent, r({ kind: 'APPOINTMENT_2H', status: 'SENT' })], starts, now)).toBe('Нагадування надіслано')
    expect(visitReminderText([r({ status: 'CANCELLED' })], starts, now)).toBe('Нагадаємо за 24 год і за 2 год')
  })
})

describe('картка «Нагадування» на головній', () => {
  it('найближче заплановане з усіма каналами', () => {
    const items = [
      r({ kind: 'FOLLOW_UP', remind_at: '2027-07-01T06:00:00Z', event_at: '2027-07-04T06:00:00Z', title: 'Кнопа: час записатися на повторний огляд' }),
      r({ channel: 'IN_APP' }), r({ channel: 'TELEGRAM' }), r({ channel: 'EMAIL' }),
      r({ kind: 'VISIT_MOVED', remind_at: '2027-06-20T08:00:00Z' }),
      r({ status: 'SENT', remind_at: '2027-06-19T08:00:00Z' }),
    ]
    expect(nearestReminder(items)).toEqual({ title: 'Кнопа: Профілактичний огляд · 22 червня, 10:00', channels: 'Telegram, Email, На сайті' })
  })
  it('рекомендована дата без часу; порожньо — null', () => {
    const follow = r({ kind: 'FOLLOW_UP', event_at: '2027-07-04T06:00:00Z', title: 'Кнопа: час записатися на повторний огляд' })
    expect(nearestReminder([follow])?.title).toBe('Кнопа: час записатися на повторний огляд · 4 липня')
    expect(nearestReminder([])).toBeNull()
  })
  it('зовнішні канали: на сервері й у профілі', () => {
    const user = { notify_email: true, notify_telegram: true, telegram_connected: false }
    expect(externalChannels(user, { email: true, telegram: true })).toEqual(['EMAIL'])
    expect(externalChannels({ ...user, telegram_connected: true }, { email: false, telegram: true })).toEqual(['TELEGRAM'])
    expect(externalChannels({ ...user, notify_email: false }, { email: true, telegram: true })).toEqual([])
  })
})
