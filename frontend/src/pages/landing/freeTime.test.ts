import { describe, expect, it } from 'vitest'
import { freeTimeLabel } from './freeTime'

// 2026-12-24 — четвер; за Києвом UTC+2
const now = new Date('2026-12-24T11:00:00Z')

describe('найближчий вільний час на лендингу', () => {
  it('сьогодні, завтра, день тижня, дата', () => {
    expect(freeTimeLabel('2026-12-24T13:30:00Z', now)).toBe('сьогодні з 15:30')
    expect(freeTimeLabel('2026-12-25T07:00:00Z', now)).toBe('завтра з 9:00')
    expect(freeTimeLabel('2026-12-28T07:00:00Z', now)).toBe('у понеділок з 9:00')
    expect(freeTimeLabel('2026-12-30T08:15:00Z', now)).toBe('у середу з 10:15')
    expect(freeTimeLabel('2026-12-31T07:00:00Z', now)).toBe('31 грудня з 9:00')
    expect(freeTimeLabel('2027-01-04T07:00:00Z', now)).toBe('4 січня з 9:00')
  })
  it('день — за часом клініки, не UTC', () => {
    // 23:30 UTC 24.12 — уже 25 грудня, 01:30 за Києвом
    expect(freeTimeLabel('2026-12-24T23:30:00Z', now)).toBe('завтра з 1:30')
  })
  it('вільного часу немає', () => {
    expect(freeTimeLabel(null, now)).toBeNull()
  })
})
