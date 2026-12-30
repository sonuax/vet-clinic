// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import AppointmentsPage from './AppointmentsPage'

const pet = (id: number, name: string) => ({
  id, name, species_group: 'CAT', species: 'Кіт', breed: null, sex: 'FEMALE', microchip: null, birth_date: null, weight_kg: '4',
  photo_url: null, allergies: [], chronic_conditions: null, notes: null, owner: { full_name: 'Олена', email: null, phone: null },
})
const visit = (id: number, petId: number, startsAt: string, status = 'COMPLETED') => ({
  id, pet_id: petId, vet_id: 7, service_id: 1, starts_at: startsAt, ends_at: startsAt.replace(':00:00Z', ':30:00Z'),
  status, reason: 'Блює після їжі', cancel_reason: null,
})
const record = {
  id: 50, pet_id: 1, vet_id: 7, appointment_id: 11, record_type: 'EXAM', diagnosis: 'Гастрит', vaccine_name: null, vaccine_batch: null,
  next_vaccination_date: null, follow_up_date: null, needs_treatment_plan: true, complaints: null, examination: ' ',
  recommendations: 'Дієта 2 тижні', weight_kg: null, created_at: '2026-12-10T10:20:00Z',
}
const plan = { id: 31, pet_id: 1, vet_id: 7, medical_record_id: 50, status: 'COMPLETED', close_reason: null, title: 'Лікування гастриту',
  description: null, start_date: '2026-12-11', end_date: '2026-12-13', prescriptions: [{ id: 1, kind: 'MEDICATION' }] }
const page = (items: unknown[]) => ({ items, total: items.length, limit: 100, offset: 0 })

function open(pets: { id: number }[]) {
  const ids = pets.map((item) => item.id)
  const all = [
    visit(11, 1, '2026-12-10T10:00:00Z'), visit(12, 2, '2026-12-12T10:00:00Z'),
    visit(13, 1, '2099-01-10T10:00:00Z', 'SCHEDULED'), visit(14, 2, '2099-01-11T10:00:00Z', 'SCHEDULED'),
  ]
  const bodies: Record<string, unknown> = {
    '/pets': page(pets),
    '/services': page([{ id: 1, name: 'Профілактичний огляд', price: '400' }]),
    '/users/vets': page([{ id: 7, full_name: 'Ігор Дмитренко', specialization: 'Терапевт' }]),
    '/appointments': page(all.filter((item) => ids.includes(item.pet_id))),
    '/medical-records': page([record]),
    '/treatment-plans': page([plan]),
  }
  // бічна панель стежить за розміром, у jsdom ResizeObserver немає
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  vi.stubGlobal('fetch', (url: string) => {
    const path = url.replace(/^\/api/, '').split('?')[0]
    return path in bodies ? Promise.resolve(new Response(JSON.stringify(bodies[path]))) : new Promise(() => {})
  })
  render(<MemoryRouter><AppointmentsPage /></MemoryRouter>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const tab = (name: RegExp) => screen.getByRole('button', { name })

test('«Показати для» фільтрує й найближчі, й минулі прийоми', async () => {
  open([pet(1, 'Луна'), pet(2, 'Бобік')])
  await screen.findByText('Мої записи')
  expect(tab(/Майбутні · 2/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Бобік/ }))
  expect(tab(/Майбутні · 1/)).toBeTruthy()
  expect(tab(/Минулі · 1/)).toBeTruthy()
  const upcoming = document.querySelector('.upcoming') as HTMLElement
  expect(within(upcoming).getByText('Бобік')).toBeTruthy()
  expect(within(upcoming).queryByText('Луна')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Усі' }))
  expect(tab(/Майбутні · 2/)).toBeTruthy()
})

test('одна тварина — перемикача немає', async () => {
  open([pet(1, 'Луна')])
  await screen.findByText('Мої записи')
  expect(screen.queryByText('Показати для')).toBeNull()
})

test('повний запис: порожні поля й примітки приховано, є «Курс лікування» і виписка', async () => {
  open([pet(1, 'Луна'), pet(2, 'Бобік')])
  await screen.findByText('Мої записи')
  fireEvent.click(tab(/Минулі/))
  expect(screen.getByRole('link', { name: /Виписка \(PDF\): Луна/ }).getAttribute('href')).toBe('/owner/visits/50/print')
  fireEvent.click(screen.getByRole('button', { name: /Висновок/ }))
  const details = document.getElementById('record-50') as HTMLElement
  const labels = [...details.querySelectorAll('dt')].map((item) => item.textContent)
  expect(labels).toEqual(['Причина звернення', 'Діагноз', 'Рекомендації'])
  expect(within(details).queryByText('Огляд')).toBeNull()
  expect(within(details).getByRole('link', { name: 'Курс лікування' }).getAttribute('href')).toBe('/owner/pets/1#course-31')
})
