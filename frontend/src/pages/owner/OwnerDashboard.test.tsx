// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { stayText } from '../../components/hospital'
import OwnerDashboard from './OwnerDashboard'

vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: { id: 3, role: 'OWNER', full_name: 'Олена' } }) }))
vi.mock('../../components/useGreeting', () => ({ useGreeting: () => 'Привіт, Олена!' }))

const pet = (id: number, name: string) => ({
  id, name, species_group: 'CAT', species: 'Кіт', breed: null, sex: 'FEMALE', microchip: null, birth_date: null, weight_kg: '4',
  photo_url: null, allergies: [], chronic_conditions: null, notes: null, owner: { full_name: 'Олена', email: null, phone: null },
})
const later = (days: number, hour = 9) => {
  const at = new Date()
  at.setDate(at.getDate() + days)
  at.setHours(hour, 0, 0, 0)
  return at.toISOString()
}
const rx = (id: number, name: string, place: 'HOME' | 'CLINIC', kind = 'MEDICATION') => ({
  id, kind, name, dosage: '', place, first_dose_at: later(2), interval_hours: 24, duration_days: 3, route: null, notes: null,
})
const stay = (id: number, petId: number, admitted: string, discharge: string) => ({
  id, plan_id: id, plan_title: 'Курс', pet_id: petId, pet_name: '', vet_id: 7, vet_name: 'Лікар', price_per_day: '450.00',
  admitted_at: admitted, planned_discharge_at: discharge, discharged_at: null, days: null, total: null, status: 'ACTIVE',
  current_days: 1, current_total: '450.00', overdue: false, remaining: 1,
})
const plan = (id: number, petId: number, prescriptions: unknown[], hospital_stay: unknown = null) => ({
  id, pet_id: petId, vet_id: 7, medical_record_id: 1, status: 'ACTIVE', close_reason: null, title: 'Курс', description: null,
  start_date: '2027-01-01', end_date: null, prescriptions, hospital_stay,
})
const dose = (id: number, petId: number, name: string, place: 'HOME' | 'CLINIC') => ({
  id, plan_id: 1, prescription_id: id, pet_id: petId, name, dosage: '', kind: 'MEDICATION', place, status: 'PLANNED',
  scheduled_at: later(0, 23), completed_at: null, completed_by_name: null, completed_by_role: null, dose_formula: null,
  rescheduled: false, plan_closed: false,
})
const page = (items: unknown[]) => ({ items, total: items.length, limit: 100, offset: 0 })

// Лілі вже в стаціонарі; Бобіку госпіталізація лише призначена
const inside = stay(1, 1, later(-1, 8), later(2, 10))
const ahead = stay(2, 2, later(3, 8), later(5, 10))

function open() {
  const bodies: Record<string, unknown> = {
    '/pets': page([pet(1, 'Лілі'), pet(2, 'Бобік')]),
    '/appointments': page([]),
    '/treatment-plans': page([
      plan(1, 1, [rx(11, 'Байтрил 2,5 %', 'CLINIC'), rx(12, 'Пробіотик', 'HOME')], inside),
      plan(2, 2, [rx(21, 'Капельниця', 'CLINIC', 'PROCEDURE'), rx(22, 'Сказ', 'CLINIC', 'VACCINATION')], ahead),
    ]),
    '/services': page([]),
    '/users/vets': page([]),
    '/treatment-procedures': page([dose(101, 1, 'Байтрил 2,5 %', 'CLINIC'), dose(102, 1, 'Пробіотик', 'HOME')]),
    '/treatment-procedures/unmarked-alerts': [],
    '/reminders': { items: [] },
    '/reminders/channels': { email: false, telegram: false },
  }
  vi.stubGlobal('fetch', (url: string) => {
    const path = url.replace(/^\/api/, '').split('?')[0]
    return path in bodies ? Promise.resolve(new Response(JSON.stringify(bodies[path]))) : new Promise(() => {})
  })
  render(<MemoryRouter><OwnerDashboard /></MemoryRouter>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const section = (title: string) => screen.getByRole('heading', { name: title }).closest('section') as HTMLElement

test('процедури «у стаціонарі» не в «Сьогодні», «Не забудьте» й лічильнику; вакцинація лишається', async () => {
  open()
  await screen.findByText('Не забудьте')
  const today = section('Сьогодні')
  expect(within(today).getByText(/Пробіотик/)).toBeTruthy()
  expect(within(today).queryByText(/Байтрил/)).toBeNull()
  expect(screen.getByText(/Сьогодні ще 1 процедура\./)).toBeTruthy()
  const remember = section('Не забудьте')
  expect(within(remember).queryByText(/Байтрил/)).toBeNull()
  expect(within(remember).queryByText(/Капельниця/)).toBeNull()
  expect(within(remember).getByText('Лілі: Пробіотик')).toBeTruthy()
  // щеплення власник приводить сам — нагадування лишається
  expect(within(remember).getByText('Бобік: Сказ')).toBeTruthy()
})

test('у «Не забудьте» — один пункт на стаціонар з датами й посиланням; «Показати для» діє', async () => {
  open()
  await screen.findByText('Не забудьте')
  const remember = section('Не забудьте')
  const lili = within(remember).getByRole('link', { name: /Лілі: стаціонар/ })
  expect(lili.getAttribute('href')).toBe('/owner/pets/1#hospital')
  expect(lili.textContent).toContain(stayText(inside))
  expect(stayText(inside)).toMatch(/^у стаціонарі з \d+ \S+ · виписка \d+ \S+$/)
  const bobik = within(remember).getByRole('link', { name: /Бобік: стаціонар/ })
  expect(bobik.textContent).toContain(stayText(ahead))
  expect(stayText(ahead)).toMatch(/^госпіталізація \d+ \S+, \d{2}:\d{2} · орієнтовна виписка \d+ \S+$/)
  fireEvent.click(screen.getByRole('button', { name: /Бобік/ }))
  expect(within(remember).queryByText('Лілі: стаціонар')).toBeNull()
  expect(within(remember).getByText('Бобік: стаціонар')).toBeTruthy()
})

test('текст пункту стаціонару: до госпіталізації й під час', () => {
  const s = { admitted_at: '2027-01-10T07:30:00Z', planned_discharge_at: '2027-01-13T08:00:00Z' }
  expect(stayText(s, Date.parse('2027-01-09T12:00:00Z'))).toBe('госпіталізація 10 січня, 09:30 · орієнтовна виписка 13 січня')
  expect(stayText(s, Date.parse('2027-01-11T12:00:00Z'))).toBe('у стаціонарі з 10 січня · виписка 13 січня')
})
