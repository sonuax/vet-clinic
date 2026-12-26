import { describe, expect, it } from 'vitest'
import { change, documentTitle, isFullMonth, parseSource, periodName, previousRange, seriesFrom } from './reportData'

describe('друкований звіт: період', () => {
  it('читає період з адреси й відкидає неправильний', () => {
    expect(parseSource(new URLSearchParams('period=month'))).toEqual({ period: 'month' })
    expect(parseSource(new URLSearchParams('from=2026-12-01&to=2026-12-26'))).toEqual({ from: '2026-12-01', to: '2026-12-26' })
    expect(parseSource(new URLSearchParams('from=2026-12-26&to=2026-12-01'))).toBeNull()
    expect(parseSource(new URLSearchParams('period=day'))).toBeNull()
  })

  it('попередній період: місяць, рік, тиждень і довільні дати', () => {
    expect(previousRange('2026-12-01', '2026-12-31')).toEqual(['2026-11-01', '2026-11-30'])
    expect(previousRange('2026-03-01', '2026-03-31')).toEqual(['2026-02-01', '2026-02-28'])
    expect(previousRange('2026-01-01', '2026-01-31')).toEqual(['2025-12-01', '2025-12-31'])
    expect(previousRange('2026-01-01', '2026-12-31')).toEqual(['2025-01-01', '2025-12-31'])
    expect(previousRange('2026-12-21', '2026-12-27')).toEqual(['2026-12-14', '2026-12-20'])
    expect(previousRange('2026-12-01', '2026-12-26')).toEqual(['2026-11-05', '2026-11-30'])
  })

  it('назва періоду й файлу', () => {
    expect(isFullMonth('2026-02-01', '2026-02-28')).toBe(true)
    expect(periodName('2026-12-01', '2026-12-31')).toBe('грудень 2026')
    expect(periodName('2026-01-01', '2026-12-31')).toBe('2026 рік')
    expect(periodName('2026-12-21', '2026-12-27')).toBe('21.12 – 27.12.2026')
    expect(periodName('2025-12-29', '2026-01-04')).toBe('29.12.2025 – 04.01.2026')
    expect(documentTitle('2026-12-01', '2026-12-31')).toBe('Звіт VetConnect 2026-12')
    expect(documentTitle('2026-01-01', '2026-12-31')).toBe('Звіт VetConnect 2026')
  })

  it('зміна у відсотках, як на бекенді', () => {
    expect(change(12, 10)).toBe(20)
    expect(change(1, 3)).toBe(-66.7)
    expect(change(5, 0)).toBeNull()
  })
})

describe('друкований звіт: прийоми по днях і місяцях', () => {
  const visit = (starts_at: string, status: 'COMPLETED' | 'CANCELLED' | 'CANCELLED_BY_CLINIC' | 'NO_SHOW' = 'COMPLETED') => ({ starts_at, status })

  it('рахує дні за часом клініки й без скасованих', () => {
    const { series, granularity } = seriesFrom(
      [visit('2026-12-01T22:30:00Z'), visit('2026-12-02T08:00:00Z', 'NO_SHOW'), visit('2026-12-02T09:00:00Z', 'CANCELLED'), visit('2026-12-03T09:00:00Z', 'CANCELLED_BY_CLINIC')],
      '2026-12-01',
      '2026-12-03',
    )
    expect(granularity).toBe('day')
    // 22:30 UTC 1 грудня — це вже 2 грудня в Києві
    expect(series).toEqual([
      { date: '2026-12-01', appointments: 0 },
      { date: '2026-12-02', appointments: 2 },
      { date: '2026-12-03', appointments: 0 },
    ])
  })

  it('понад 62 дні — по місяцях', () => {
    const { series, granularity } = seriesFrom([visit('2026-02-10T09:00:00Z'), visit('2026-03-10T09:00:00Z')], '2026-01-01', '2026-03-31')
    expect(granularity).toBe('month')
    expect(series.map((point) => point.appointments)).toEqual([0, 1, 1])
  })
})
