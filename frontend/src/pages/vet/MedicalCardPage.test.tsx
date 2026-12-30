// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import MedicalCardPage from './MedicalCardPage'

vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: { id: 7, role: 'VET', full_name: 'Ігор' } }) }))

const pet = {
  id: 4, name: 'Луна', species_group: 'CAT', species: 'Кіт', breed: null, sex: 'FEMALE', microchip: null, birth_date: null,
  weight_kg: '4.2', photo_url: null, allergies: [], chronic_conditions: null, notes: null,
  owner: { full_name: 'Олена', email: null, phone: null },
}
const record = (id: number, extra: object) => ({
  id, pet_id: 4, vet_id: 7, appointment_id: id, record_type: 'EXAMINATION', diagnosis: null, vaccine_name: null,
  vaccine_batch: null, next_vaccination_date: null, follow_up_date: null, needs_treatment_plan: false, notes: null,
  complaints: null, examination: null, recommendations: null, weight_kg: null, created_at: `2026-12-0${id}T10:00:00Z`, ...extra,
})
const visit = (id: number) => ({
  id, pet_id: 4, vet_id: 7, service_id: 1, starts_at: `2026-12-0${id}T09:30:00Z`, ends_at: `2026-12-0${id}T10:00:00Z`,
  status: 'COMPLETED', reason: null, cancel_reason: null,
})
const records = [
  record(1, { needs_treatment_plan: true, diagnosis: 'Гастрит легкого ступеня. Рекомендовано дієту на 2 тижні.' }),
  record(2, { needs_treatment_plan: true, diagnosis: 'Отит' }),
  record(3, { needs_treatment_plan: true, diagnosis: 'Дерматит', vet_id: 8 }),
  record(4, { diagnosis: 'Здорова' }),
]
const plans = [{
  id: 31, pet_id: 4, vet_id: 7, medical_record_id: 1, status: 'COMPLETED', close_reason: null, title: 'Лікування гастриту',
  description: null, start_date: '2026-12-01', end_date: '2026-12-03', prescriptions: [],
}]
const page = (items: unknown[]) => ({ items, total: items.length, limit: 100, offset: 0 })

beforeEach(() => {
  vi.stubGlobal('fetch', (url: string) => {
    const path = url.replace(/^\/api/, '').split('?')[0]
    const bodies: Record<string, unknown> = {
      '/pets': page([pet]),
      '/treatment-plans': page(plans),
      '/medical-records': page(records),
      '/users/vets': page([{ id: 7, full_name: 'Ігор' }, { id: 8, full_name: 'Марія' }]),
      '/appointments': page([1, 2, 3, 4].map(visit)),
      '/services': page([{ id: 1, name: 'Терапевтичний огляд' }]),
      '/treatment-procedures': page([]),
    }
    return path in bodies ? Promise.resolve(new Response(JSON.stringify(bodies[path]))) : new Promise(() => {})
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function open() {
  render(
    <MemoryRouter initialEntries={['/vet/patients/4']}>
      <Routes><Route path="/vet/patients/:petId" element={<MedicalCardPage />} /></Routes>
    </MemoryRouter>,
  )
  await screen.findByText('Історія звернень')
}

const entry = (title: string) => screen.getByText(title, { selector: 'strong' }).closest('li') as HTMLElement

test('заголовок — послуга й перше речення висновку, повний висновок під ним', async () => {
  await open()
  const item = entry('Терапевтичний огляд: Гастрит легкого ступеня')
  expect(within(item).getByText('Гастрит легкого ступеня. Рекомендовано дієту на 2 тижні.')).toBeTruthy()
  // висновок з одного речення не повторюється під заголовком
  const short = entry('Терапевтичний огляд: Отит')
  expect(within(short).queryAllByText('Отит')).toHaveLength(0)
})

test('є план — «Відкрити план» замість «Призначити лікування»', async () => {
  await open()
  const item = entry('Терапевтичний огляд: Гастрит легкого ступеня')
  expect(within(item).getByRole('link', { name: 'Відкрити план' }).getAttribute('href')).toBe('/vet/plans/31')
  expect(within(item).queryByRole('link', { name: 'Призначити лікування' })).toBeNull()
})

test('«Призначити лікування» — лише для свого запису, що потребує плану, без плану', async () => {
  await open()
  expect(within(entry('Терапевтичний огляд: Отит')).getByRole('link', { name: 'Призначити лікування' }).getAttribute('href'))
    .toBe('/vet/plans/new?record=2')
  expect(within(entry('Терапевтичний огляд: Дерматит')).queryByRole('link', { name: 'Призначити лікування' })).toBeNull()
  expect(within(entry('Терапевтичний огляд: Здорова')).queryByRole('link', { name: 'Призначити лікування' })).toBeNull()
})
