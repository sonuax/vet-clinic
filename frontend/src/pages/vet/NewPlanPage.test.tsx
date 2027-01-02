// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import NewPlanPage from './NewPlanPage'
import { addDays } from '../owner/schedule'

const record = { id: 1, pet_id: 4, diagnosis: 'Отит', vaccine_name: null, created_at: '2027-01-10T08:00:00Z' }
const pet = { id: 4, name: 'Барсик', weight_kg: '4.5', allergies: [], species: 'Кіт', species_group: 'CAT', photo_url: null }

beforeEach(() => {
  vi.stubGlobal('fetch', (url: string) => {
    const body = url.startsWith('/api/medical-records/1') ? record : url.startsWith('/api/pets') ? { items: [pet], total: 1, limit: 100, offset: 0 } : null
    return body ? Promise.resolve(new Response(JSON.stringify(body))) : new Promise(() => {})
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function open() {
  render(
    <MemoryRouter initialEntries={['/vet/plans/new?record=1']}>
      <Routes><Route path="/vet/plans/new" element={<NewPlanPage />} /></Routes>
    </MemoryRouter>,
  )
  await screen.findByText('Призначення')
}

const toggle = () => screen.queryByRole('switch', { name: 'Нагадати власнику, якщо не відмічає' })
const hospitalBlock = () => screen.queryByRole('region', { name: 'Стаціонар' })
const threshold = () => screen.getByRole('combobox', { name: 'Коли нагадати власнику' }) as HTMLSelectElement

test('препарат вдома: правило за замовчуванням увімкнене, поріг — 2 дози', async () => {
  await open()
  expect(toggle()?.getAttribute('aria-checked')).toBe('true')
  expect(threshold().value).toBe('2')
  expect([...threshold().options].map((option) => option.text)).toEqual([
    'після 1 невідміченої дози', 'після 2 невідмічених доз поспіль', 'після 3 невідмічених доз поспіль',
  ])
  fireEvent.click(toggle()!)
  expect(toggle()?.getAttribute('aria-checked')).toBe('false')
  expect(threshold().disabled).toBe(true)
})

test('процедура: вдома за замовчуванням, правило вимкнене; у стаціонарі перемикача немає', async () => {
  await open()
  fireEvent.click(screen.getByRole('button', { name: 'Процедура' }))
  expect(screen.getByRole('button', { name: 'вдома' }).getAttribute('aria-pressed')).toBe('true')
  expect(toggle()?.getAttribute('aria-checked')).toBe('false')
  fireEvent.click(screen.getByRole('button', { name: 'у стаціонарі' }))
  expect(toggle()).toBeNull()
})

test('нове призначення будь-якого типу — «вдома» за замовчуванням', async () => {
  await open()
  for (const kind of ['Препарат', 'Процедура']) {
    fireEvent.click(screen.getByRole('button', { name: kind }))
    expect(screen.getByRole('button', { name: 'вдома' }).getAttribute('aria-pressed')).toBe('true')
  }
  // навіть після «у стаціонарі» інший тип починає з «вдома»
  fireEvent.click(screen.getByRole('button', { name: 'у стаціонарі' }))
  fireEvent.click(screen.getByRole('button', { name: 'Препарат' }))
  expect(screen.getByRole('button', { name: 'вдома' }).getAttribute('aria-pressed')).toBe('true')
})

test('вакцинація: місце не обирається, правила невідмічених і блоку «Стаціонар» немає', async () => {
  await open()
  fireEvent.click(screen.getByRole('button', { name: 'Процедура' }))
  fireEvent.click(screen.getByRole('button', { name: 'у стаціонарі' }))
  fireEvent.click(screen.getByRole('button', { name: 'Вакцинація' }))
  expect(screen.queryByRole('button', { name: 'вдома' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'у стаціонарі' })).toBeNull()
  expect(toggle()).toBeNull()
  expect(screen.getByText(/Щеплення робить і відмічає лікар/)).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Назва вакцини'), { target: { value: 'Сказ' } })
  expect(hospitalBlock()).toBeNull()
})


test('блок «Стаціонар» з’являється лише з призначенням «у стаціонарі», дати можна змінити', async () => {
  await open()
  // препарат за замовчуванням «вдома» — блоку немає
  fireEvent.change(screen.getByRole('combobox', { name: 'Назва препарату' }), { target: { value: 'Паста' } })
  expect(hospitalBlock()).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'у стаціонарі' }))
  expect(hospitalBlock()).not.toBeNull()
  const admitted = screen.getByLabelText('Госпіталізація') as HTMLInputElement
  const discharge = screen.getByLabelText('Орієнтовна виписка') as HTMLInputElement
  // перша доза завтра о 09:00: госпіталізація о 08:30, виписка наступного дня о 10:00
  expect(admitted.value).toMatch(/T08:30$/)
  expect(discharge.value).toMatch(/T10:00$/)
  expect(discharge.value.slice(0, 10)).toBe(addDays(admitted.value.slice(0, 10), 1))
  fireEvent.change(discharge, { target: { value: `${discharge.value.slice(0, 10)}T18:00` } })
  expect(discharge.value).toMatch(/T18:00$/)
  expect(screen.getByRole('button', { name: 'Повернути типові дати' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'вдома' }))
  expect(hospitalBlock()).toBeNull()
})
