// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import NewPlanPage from './NewPlanPage'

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

test('процедура: у клініці перемикача немає, вдома — вимкнений за замовчуванням', async () => {
  await open()
  fireEvent.click(screen.getByRole('button', { name: 'Процедура' }))
  expect(toggle()).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'вдома' }))
  expect(toggle()?.getAttribute('aria-checked')).toBe('false')
})
