// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { PlanTemplate } from '../../api/clinic'
import NewPlanPage from './NewPlanPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const PET = {
  id: 10, name: 'Мурка', species_group: 'CAT', species: 'Кіт', breed: null, sex: 'FEMALE', microchip: null, birth_date: null,
  weight_kg: '3.40', photo_url: null, allergies: [], chronic_conditions: null, notes: null,
  owner: { full_name: 'Олена Коваль', email: null, phone: null },
}
const RECORD = { id: 5, pet_id: 10, vet_id: 2, appointment_id: 3, record_type: 'PROCEDURE', diagnosis: 'Чистка без ускладнень', created_at: '2026-12-30T10:00:00Z' }
const template = (id: number, name: string, service_id: number | null, service_name: string | null): PlanTemplate => ({
  id, name, title: name, service_id, service_name, created_by_id: 2, created_by_name: 'Андрій Мельник',
  created_at: '2026-12-01T10:00:00Z', is_active: true, items: [],
})
const TEMPLATES = [template(1, 'Аа інша послуга', 4, 'УЗД'), template(2, 'Загальний', null, null), template(3, 'Догляд після чистки зубів', 9, 'Чистка зубів')]
const APPLIED = {
  title: 'Догляд після чистки зубів',
  prescriptions: [
    {
      kind: 'MEDICATION', name: 'Мелоксикам (Метакам для котів)', drug_id: null, drug: null, dosage: null, dose_mg_per_kg: '0.050',
      place: 'HOME', on_missed: 'NONE', interval_hours: 24, duration_days: 3, first_dose_at: '2027-01-01T07:00:00Z', notes: null,
      unmarked_alert: true, unmarked_threshold: 1, dose_mg: '0.17', shifted: false,
    },
    {
      kind: 'MEDICATION', name: 'Гель для ясен «Стоматодин»', drug_id: null, drug: null, dosage: '0,5 см пасти', dose_mg_per_kg: null,
      place: 'HOME', on_missed: 'NONE', interval_hours: 12, duration_days: 5, first_dose_at: '2027-01-01T07:30:00Z', notes: null,
      unmarked_alert: true, unmarked_threshold: 2, dose_mg: null, shifted: true,
    },
  ],
}

const reply = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body)))
function stub() {
  const fetch = vi.fn((url: string, init?: RequestInit) => {
    const path = String(url)
    if (path.startsWith('/api/medical-records/5')) return reply(RECORD)
    if (path.startsWith('/api/pets')) return reply({ items: [PET], total: 1, limit: 100, offset: 0 })
    if (path === '/api/appointments/3') return reply({ id: 3, service_id: 9 })
    if (path === '/api/plan-templates') return reply(TEMPLATES)
    if (path === '/api/plan-templates/3/apply' && init?.method === 'POST') return reply(APPLIED)
    return reply([])
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

const page = (query = '?record=5') =>
  render(
    <MemoryRouter initialEntries={[`/vet/plans/new${query}`]}>
      <Routes><Route path="/vet/plans/new" element={<NewPlanPage />} /></Routes>
    </MemoryRouter>,
  )

test('«З шаблону»: спершу шаблони послуги запису; вибір заповнює назву плану й призначення', async () => {
  const fetch = stub()
  page()
  fireEvent.click(await screen.findByRole('button', { name: 'З шаблону' }))
  const options = await screen.findAllByRole('button', { name: /Догляд після чистки зубів|Загальний|Аа інша послуга/ })
  expect(options.map((option) => option.querySelector('strong')?.textContent)).toEqual(['Догляд після чистки зубів', 'Загальний', 'Аа інша послуга'])
  fireEvent.click(options[0])

  expect(await screen.findByText('Мелоксикам (Метакам для котів)')).toBeTruthy()
  expect(screen.getByText('Гель для ясен «Стоматодин»')).toBeTruthy()
  expect((screen.getByLabelText('Назва плану') as HTMLInputElement).value).toBe('Догляд після чистки зубів')
  const notice = screen.getByRole('status')
  expect(notice.textContent).toContain('Заповнено з шаблону: 2 призначення')
  expect(notice.textContent).toContain('перенесено на наступний день: Гель для ясен «Стоматодин»')
  const apply = fetch.mock.calls.find(([url]) => String(url).endsWith('/apply'))!
  expect(JSON.parse(String(apply[1]!.body))).toEqual({ pet_id: 10 })
  // план сам не створюється: лише попередній перегляд і збереження вручну
  expect(fetch.mock.calls.some(([url, init]) => url === '/api/treatment-plans' && init?.method === 'POST')).toBe(false)

  // «Змінити» повертає призначення у форму з нормою мг/кг
  const row = screen.getByText('Мелоксикам (Метакам для котів)').closest('li')!
  fireEvent.click(within(row).getByRole('button', { name: 'Змінити' }))
  expect((screen.getByLabelText('Норма, мг/кг') as HTMLInputElement).value).toBe('0.05')
  expect(screen.getByText(/3,4 кг × 0,05 мг\/кг =/).textContent).toContain('0,17 мг')
})

test('з ?template= форма одразу заповнюється шаблоном (після «Призначити лікування»)', async () => {
  stub()
  page('?record=5&template=3')
  expect(await screen.findByText('Мелоксикам (Метакам для котів)')).toBeTruthy()
  expect((screen.getByLabelText('Назва плану') as HTMLInputElement).value).toBe('Догляд після чистки зубів')
})
