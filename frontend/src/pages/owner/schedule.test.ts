import { describe, expect, it, test } from 'vitest'
import { courseStatus, existingBooking } from './schedule'

test('статус курсу: короткий — «день N з M», довший за 30 днів — «до …»', () => {
  expect(courseStatus({ day: 3, total: 7, end: '2027-06-25' })).toBe('На лікуванні · день 3 з 7')
  expect(courseStatus({ day: 12, total: 30, end: '2027-06-25' })).toBe('На лікуванні · день 12 з 30')
  expect(courseStatus({ day: 12, total: 31, end: '2027-06-25' })).toBe('На лікуванні · до 25 червня')
})

describe('existingBooking', () => {
  const now = new Date('2027-01-10T08:00:00Z')
  const visit = (id: number, starts_at: string, changes = {}) =>
    ({ id, pet_id: 1, service_id: 2, status: 'SCHEDULED' as const, starts_at, ...changes })

  it('знаходить найближчий запланований прийом тієї самої тварини й послуги', () => {
    const items = [visit(1, '2027-01-12T10:00:00Z'), visit(2, '2027-01-11T10:00:00Z')]
    expect(existingBooking(items, 1, 2, now)?.id).toBe(2)
  })

  it('не зважає на інші послуги, інших тварин, скасовані й минулі прийоми', () => {
    const items = [
      visit(1, '2027-01-11T10:00:00Z', { service_id: 3 }),
      visit(2, '2027-01-11T10:00:00Z', { pet_id: 5 }),
      visit(3, '2027-01-11T10:00:00Z', { status: 'CANCELLED' }),
      visit(4, '2027-01-09T10:00:00Z'),
    ]
    expect(existingBooking(items, 1, 2, now)).toBeUndefined()
  })
})
