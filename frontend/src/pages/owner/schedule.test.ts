import { expect, test } from 'vitest'
import { courseStatus } from './schedule'

test('статус курсу: короткий — «день N з M», довший за 30 днів — «до …»', () => {
  expect(courseStatus({ day: 3, total: 7, end: '2027-06-25' })).toBe('На лікуванні · день 3 з 7')
  expect(courseStatus({ day: 12, total: 30, end: '2027-06-25' })).toBe('На лікуванні · день 12 з 30')
  expect(courseStatus({ day: 12, total: 31, end: '2027-06-25' })).toBe('На лікуванні · до 25 червня')
})
