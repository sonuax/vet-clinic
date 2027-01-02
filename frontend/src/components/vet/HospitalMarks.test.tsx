// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Procedure } from '../../api/clinic'
import { HospitalMarks, layoutMarks, MARK_HEIGHT } from './HospitalMarks'

const procedure = (changes: Partial<Procedure>): Procedure => ({
  id: 1, plan_id: 3, prescription_id: 9, dose_mg: null, pet_id: 2, name: 'Інфузія', dosage: '200 мл', dose_formula: null,
  scheduled_at: '2027-01-10T07:00:00Z', status: 'PLANNED', replaces_id: null, rescheduled: false, place: 'CLINIC', kind: 'PROCEDURE',
  completed_at: null, completed_by_name: null, completed_by_role: null, plan_closed: false, ...changes,
})

let sent: { url: string; body: unknown }[] = []
beforeEach(() => {
  sent = []
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2027-01-10T12:00:00Z'))
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => {
    const body = init?.body ? JSON.parse(String(init.body)) : null
    sent.push({ url, body })
    return Promise.resolve(new Response(JSON.stringify(procedure({ id: 1, status: body?.status ?? 'DONE' }))))
  })
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const names: Record<number, string> = { 2: 'Луна', 5: 'Мурчик' }
const top = (at: Date) => (at.getUTCHours() - 7) * 72

test('позначки: час · кличка · препарат і доза; кнопки лише на сьогодні й у відкритому плані', () => {
  const onChange = vi.fn()
  render(
    <HospitalMarks
      procedures={[
        procedure({ id: 1 }),
        procedure({ id: 2, pet_id: 5, name: 'Цефтріаксон', dosage: null, dose_mg: '2.5', scheduled_at: '2027-01-10T09:00:00Z' }),
        procedure({ id: 3, name: 'Крапельниця', scheduled_at: '2027-01-11T07:00:00Z' }),
        procedure({ id: 4, name: 'Огляд', plan_closed: true, scheduled_at: '2027-01-10T10:00:00Z' }),
        procedure({ id: 5, name: 'Промивання', status: 'DONE', scheduled_at: '2027-01-10T11:00:00Z' }),
      ]}
      petName={(id) => names[id]}
      top={top}
      onChange={onChange}
    />,
  )
  const lane = screen.getByRole('region', { name: 'Процедури у стаціонарі' })
  const items = within(lane).getAllByRole('listitem')
  expect(items.map((li) => li.querySelector('.stay-mark-text')!.textContent)).toEqual([
    '09:00 · Луна · Інфузія 200 мл',
    '11:00 · Мурчик · Цефтріаксон 2,5 мг',
    '09:00 · Луна · Крапельниця 200 мл',
    '12:00 · Луна · Огляд 200 мл',
    '13:00 · Луна · Промивання 200 мл',
  ])
  // сьогодні й план відкритий — «Виконано» / «Пропущено»
  expect(within(items[0]).getByRole('button', { name: /^Виконано/ })).toBeTruthy()
  expect(within(items[0]).getByRole('button', { name: /^Пропущено/ })).toBeTruthy()
  // завтрашню наперед не відмічають, у закритому плані — лише статус
  for (const item of [items[2], items[3]]) {
    expect(within(item).queryByRole('button')).toBeNull()
    expect(within(item).getByText('заплановано')).toBeTruthy()
  }
  // відмічена — статус і «Скасувати»
  expect(within(items[4]).getByText('виконано')).toBeTruthy()
  expect(within(items[4]).getByRole('button', { name: /^Скасувати відмітку/ })).toBeTruthy()
})

test('«Виконано» відмічає через той самий PATCH, що й сторінка плану', async () => {
  const onChange = vi.fn()
  render(<HospitalMarks procedures={[procedure({})]} petName={(id) => names[id]} top={top} onChange={onChange} />)
  fireEvent.click(screen.getByRole('button', { name: /^Виконано/ }))
  await waitFor(() => expect(onChange).toHaveBeenCalled())
  expect(sent).toEqual([{ url: '/api/treatment-procedures/1', body: { status: 'DONE' } }])
})

test('позначки в один час не накладаються: наступна під попередньою', () => {
  const same = [procedure({ id: 1 }), procedure({ id: 2 }), procedure({ id: 3, scheduled_at: '2027-01-10T11:00:00Z' })]
  expect(layoutMarks(same, top).map(({ top: at }) => at)).toEqual([0, MARK_HEIGHT + 4, 4 * 72])
})
