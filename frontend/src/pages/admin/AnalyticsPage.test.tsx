// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type * as api from '../../api/admin'
import AnalyticsPage, { presets } from './AnalyticsPage'

const totals = (appointments: number, revenue: string, extra: Partial<api.Totals> = {}): api.Totals => ({
  appointments,
  scheduled: 1,
  completed: appointments - 1,
  no_show: 0,
  cancelled: 2,
  revenue,
  hospital_revenue: '0.00',
  no_show_rate: 0,
  ...extra,
})
const vet = (full_name: string, appointments: number): api.VetRow => ({
  vet_id: appointments,
  full_name,
  appointments,
  completed: appointments,
  no_show: 0,
  revenue: String(appointments * 100),
  no_show_rate: 0,
})

/** Звіти за періодами: грудень — 30 прийомів у двох лікарів, листопад — 7 в одного */
const SUMMARIES: Record<string, api.Summary> = {
  '2026-12-01|2026-12-31': {
    date_from: '2026-12-01',
    date_to: '2026-12-31',
    totals: totals(30, '9900.00', { hospital_revenue: '900.00' }),
    vets: [vet('Андрій Мельник', 18), vet('Ірина Бойко', 12)],
    services: [
      { service_id: 1, name: 'Огляд', appointments: 30, revenue: '9000.00', share: 100 },
      { service_id: 9, name: 'Стаціонар (доба)', appointments: 0, revenue: '900.00', share: 0, days: 2 },
    ],
  },
  '2026-11-01|2026-11-30': {
    date_from: '2026-11-01',
    date_to: '2026-11-30',
    totals: totals(7, '2100.00'),
    vets: [vet('Ольга Савчук', 7)],
    services: [{ service_id: 2, name: 'Щеплення', appointments: 7, revenue: '2100.00', share: 100 }],
  },
}
const empty = (from: string, to: string): api.Summary => ({ date_from: from, date_to: to, totals: totals(0, '0.00', { scheduled: 0, completed: 0, cancelled: 0, no_show_rate: null }), vets: [], services: [] })

function dashboard(period: api.Period, from: string, to: string): api.Dashboard {
  const summary = SUMMARIES[`${from}|${to}`] ?? empty(from, to)
  return {
    period,
    date_from: from,
    date_to: to,
    today_appointments: 4,
    totals: summary.totals,
    appointments_change: null,
    revenue_change: null,
    new_patients: 3,
    reminders_sent: 11,
    reminders_failed: 1,
    reminders_change: null,
    hospital_now: 1,
    granularity: period === 'year' ? 'month' : 'day',
    series: [],
    // на дашборді (графік «Популярні послуги») рядка стаціонару немає, як на бекенді
    services: summary.services.filter((service) => service.days == null),
    vets: summary.vets,
    recent: [],
  }
}

let calls: string[] = []

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-12-15T10:00:00Z'))
  calls = []
  vi.stubGlobal('fetch', (input: string) => {
    const url = new URL(input, 'http://test')
    calls.push(url.pathname + url.search)
    const q = url.searchParams
    let body: unknown
    if (url.pathname === '/api/reports/dashboard') {
      const period = q.get('period') as api.Period
      body = period === 'month' ? dashboard('month', '2026-12-01', '2026-12-31') : dashboard(period, '2026-12-14', '2026-12-20')
    } else if (url.pathname === '/api/reports/summary') {
      const key = `${q.get('date_from')}|${q.get('date_to')}`
      body = SUMMARIES[key] ?? empty(q.get('date_from')!, q.get('date_to')!)
    } else if (url.pathname === '/api/reports/appointments') {
      body = { items: [], total: 0 }
    }
    return Promise.resolve(new Response(JSON.stringify(body ?? {})))
  })
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function Where() {
  return <output data-testid="where">{useLocation().search}</output>
}

const open = (search = '') =>
  render(
    <MemoryRouter initialEntries={[`/admin/analytics${search}`]}>
      <Routes>
        <Route path="/admin/analytics" element={<><AnalyticsPage /><Where /></>} />
      </Routes>
    </MemoryRouter>,
  )

/** число на картці за її підписом */
const card = (label: string) => screen.getByText(label, { selector: '.a-kpi strong' }).closest('.a-kpi')!.querySelector('.a-kpi-value')!.textContent
const vetNames = () => within(screen.getByRole('heading', { name: 'Лікарі' }).closest('section')!).getAllByRole('listitem').map((li) => li.querySelector('strong')!.textContent)

test('швидкий вибір: поточні тиждень, місяць і рік — повністю, як на дашборді', () => {
  expect(presets('2026-12-15').map(({ label, from, to, period }) => [label, from, to, period])).toEqual([
    ['Цей тиждень', '2026-12-14', '2026-12-20', 'week'],
    ['Цей місяць', '2026-12-01', '2026-12-31', 'month'],
    ['Минулий місяць', '2026-11-01', '2026-11-30', undefined],
    ['Цей рік', '2026-01-01', '2026-12-31', 'year'],
  ])
  expect(presets('2027-02-28')[1].to).toBe('2027-02-28')
})

test('за замовчуванням — цей місяць: картки, графіки й таблиці з одного періоду, PDF за ним же', async () => {
  open()
  expect(await screen.findByText('Андрій Мельник', { selector: 'li strong' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Цей місяць' }).getAttribute('aria-pressed')).toBe('true')
  expect(calls).toContain('/api/reports/dashboard?period=month')
  expect(calls).toContain('/api/reports/summary?date_from=2026-12-01&date_to=2026-12-31')
  // порядок: картки → графіки → таблиці
  const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
  expect(headings).toEqual(['Прийоми по днях', 'Популярні послуги', 'Завантаженість лікарів', 'Стаціонар', 'Нагадування', 'Лікарі', 'Послуги', 'Останні прийоми'])
  // стаціонар: картка «зараз», дохід за датою виписки й окремий рядок у таблиці послуг — з добами, а не прийомами
  expect(card('зараз у стаціонарі')).toBe('1')
  expect(card('дохід стаціонару за період')).toBe('900 ₴')
  const hospitalRow = within(screen.getByRole('heading', { name: 'Послуги' }).closest('section')!).getByText('Стаціонар (доба)').closest('.a-row')!
  expect(hospitalRow.textContent).toContain('2 доби')
  expect(card('прийомів сьогодні')).toBe('4')
  expect(card('прийомів за період')).toBe('30')
  expect(card('нових пацієнти')).toBe('3')
  expect(card('нагадувань надіслано')).toBe('11')
  expect(screen.getByRole('link', { name: 'Завантажити PDF' }).getAttribute('href')).toBe('/admin/reports/print?period=month')
})

test('зміна періоду оновлює і картки, і таблиці', async () => {
  open()
  await screen.findByText('Андрій Мельник', { selector: 'li strong' })
  expect(vetNames()).toEqual(['Андрій Мельник', 'Ірина Бойко'])

  fireEvent.click(screen.getByRole('button', { name: 'Минулий місяць' }))
  await waitFor(() => expect(card('прийомів за період')).toBe('7'))
  expect(vetNames()).toEqual(['Ольга Савчук'])
  expect(within(screen.getByRole('heading', { name: 'Послуги' }).closest('section')!).getByText('Щеплення')).toBeTruthy()
  expect(calls).toContain('/api/reports/summary?date_from=2026-11-01&date_to=2026-11-30')
  expect(screen.getByTestId('where').textContent).toBe('?from=2026-11-01&to=2026-11-30')
  // довільний період: нових пацієнтів і нагадувань API не рахує — «—», а не нулі з іншого періоду
  expect(card('нових пацієнтів')).toBe('—')
  expect(card('нагадувань надіслано')).toBe('—')
  // прийоми сьогодні від періоду не залежать
  expect(card('прийомів сьогодні')).toBe('4')
  expect(screen.getByRole('link', { name: 'Завантажити PDF' }).getAttribute('href')).toBe('/admin/reports/print?from=2026-11-01&to=2026-11-30')

  // довільні дати: таблиці й картки за новим періодом
  fireEvent.change(screen.getByLabelText('По'), { target: { value: '2026-11-10' } })
  await waitFor(() => expect(card('прийомів за період')).toBe('0'))
  expect(calls).toContain('/api/reports/summary?date_from=2026-11-01&date_to=2026-11-10')
  expect(within(screen.getByRole('heading', { name: 'Лікарі' }).closest('section')!).getByText('Лікарів немає.')).toBeTruthy()
})

test('сортування таблиці лікарів за колонкою лишилось', async () => {
  open()
  await screen.findByText('Андрій Мельник', { selector: 'li strong' })
  const table = screen.getByRole('heading', { name: 'Лікарі' }).closest('section')!
  const byCount = () => within(table).getByRole('button', { name: /^Прийоми/ })
  fireEvent.click(byCount())
  const first = vetNames()
  fireEvent.click(byCount())
  expect(vetNames()).toEqual([...first].reverse())
})

test('неправильний період: без запитів і з підказкою', async () => {
  open('?from=2026-12-20&to=2026-12-01')
  expect(screen.getByRole('alert').textContent).toBe('Оберіть період: початок не пізніше за кінець.')
  expect(calls).toEqual([])
  expect(screen.getByRole('button', { name: 'Завантажити PDF' }).hasAttribute('disabled')).toBe(true)
})
