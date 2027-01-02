// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { HospitalStay } from '../../api/clinic'
import { HospitalNote, stayLine } from '../owner/HospitalNote'
import { DischargeDialog } from './HospitalStay'

const stay = (changes: Partial<HospitalStay> = {}): HospitalStay => ({
  id: 7,
  plan_id: 3,
  plan_title: 'Лікування гастриту',
  pet_id: 4,
  pet_name: 'Луна',
  vet_id: 2,
  vet_name: 'Андрій Мельник',
  price_per_day: '450.00',
  admitted_at: '2027-01-10T07:30:00Z',
  planned_discharge_at: '2027-01-13T08:00:00Z', // процедури 10–12.01 → 13.01 о 10:00 (Київ)
  discharged_at: null,
  days: null,
  total: null,
  status: 'ACTIVE',
  current_days: 2,
  current_total: '900.00',
  overdue: false,
  remaining: 0,
  ...changes,
})

let sent: { url: string; body: unknown }[] = []

beforeEach(() => {
  sent = []
  // jsdom не вміє модальних <dialog>
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.setAttribute('open', '')
  }
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.removeAttribute('open')
    this.dispatchEvent(new Event('close'))
  }
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => {
    sent.push({ url, body: init?.body ? JSON.parse(String(init.body)) : null })
    return Promise.resolve(new Response(JSON.stringify(stay({ status: 'DISCHARGED', days: 2, total: '900.00', discharged_at: '2027-01-11T09:00:00Z' }))))
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('власник: плашка «У стаціонарі» з орієнтовною випискою й поточною вартістю', () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2027-01-11T12:00:00Z'))
  render(<HospitalNote stay={stay()} />)
  vi.useRealTimers()
  const note = screen.getByRole('status')
  expect(note.textContent).toContain('У стаціонарі з 10 січня, 09:30')
  expect(note.textContent).toContain('Орієнтовна виписка — 13 січня, 10:00')
  expect(note.textContent).toMatch(/2 доби · 900\s₴/)
  expect(note.textContent).toMatch(/450\s₴ за добу/)
})

test('рядок в історії курсу після виписки: доби й сума', () => {
  expect(stayLine(stay({ status: 'DISCHARGED', days: 3, total: '1350.00' }))).toMatch(/^Стаціонар: 3 доби · 1\s350\s₴$/)
  expect(stayLine(stay({ status: 'DISCHARGED', days: 0, total: '0.00' }))).toBe('Госпіталізацію скасовано — оплати немає')
  expect(stayLine(null)).toBeNull()
})

test('діалог виписки: з рештою процедур — вибір «вдома» чи «скасувати»', async () => {
  const done = vi.fn()
  render(<DischargeDialog stay={stay({ remaining: 2 })} onClose={() => {}} onDone={done} />)
  expect(screen.getByRole('heading', { name: 'Виписати: Луна' })).toBeTruthy()
  const home = screen.getByRole('radio', { name: /Перевести «вдома»/ }) as HTMLInputElement
  const cancel = screen.getByRole('radio', { name: /Скасувати/ }) as HTMLInputElement
  expect(home.checked).toBe(true)
  expect(screen.getByRole('group').textContent).toContain('2 невідмічені процедури')
  fireEvent.click(cancel)
  fireEvent.click(screen.getByRole('button', { name: 'Виписати' }))
  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(sent).toEqual([{ url: '/api/hospital-stays/7/discharge', body: { remaining: 'cancel' } }])
})

test('діалог виписки без решти процедур: вибору немає, тіло запиту порожнє', async () => {
  const done = vi.fn()
  render(<DischargeDialog stay={stay()} onClose={() => {}} onDone={done} />)
  expect(screen.queryByRole('radio')).toBeNull()
  expect(screen.getByText('Невідмічених процедур «у стаціонарі» після виписки немає.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Виписати' }))
  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(sent[0].body).toEqual({})
})

test('до початку госпіталізації — орієнтовна вартість до виписки, а не «0 діб»', () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2027-01-09T12:00:00Z'))
  render(<HospitalNote stay={stay({ current_days: 0, current_total: '0.00' })} />)
  const note = screen.getByRole('status').textContent!
  vi.useRealTimers()
  expect(note).toContain('Госпіталізація — 10 січня, 09:30')
  // діб = ночей: 10.01 → 13.01 — 3 доби
  expect(note).toMatch(/Орієнтовна вартість: 3 доби · 1\s350\s₴/)
  expect(note).not.toContain('0 діб')
})
