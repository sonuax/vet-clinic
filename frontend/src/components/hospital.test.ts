import { expect, test } from 'vitest'
import { guessHospital, nights, plannedCost } from './hospital'
import type { PrescriptionInput } from '../api/clinic'

// 09:00 за Києвом взимку = 07:00 UTC
const course = (first: string, days: number): PrescriptionInput =>
  ({ kind: 'PROCEDURE', name: 'Капельниця', place: 'CLINIC', first_dose_at: `${first}T07:00:00Z`, interval_hours: 24, duration_days: days }) as PrescriptionInput

test.each([
  ['2027-01-03', 3, '2027-01-06T10:00', 3],
  ['2027-01-03', 4, '2027-01-07T10:00', 4],
  ['2027-01-03', 1, '2027-01-04T10:00', 1],
])('процедури з %s, %i дн. → виписка %s, %i діб', (first, days, discharge, expected) => {
  const guess = guessHospital([course(first, days)])!
  expect(guess.discharge).toBe(discharge)
  expect(nights(`${first}T06:30:00Z`, `${discharge.slice(0, 10)}T08:00:00Z`)).toBe(expected)
})

test('діб — ночей: той самий день — 1, пізній вечір і ранок наступного — 1', () => {
  expect(nights('2027-01-03T06:30:00Z', '2027-01-03T15:00:00Z')).toBe(1)
  // 23:30 → 00:30 за Києвом — одна ніч
  expect(nights('2027-01-03T21:30:00Z', '2027-01-03T22:30:00Z')).toBe(1)
  expect(plannedCost({ admitted_at: '2027-01-03T06:30:00Z', planned_discharge_at: '2027-01-06T08:00:00Z', price_per_day: '450.00' }))
    .toMatch(/^3 доби · 1\s350\s₴$/)
})
