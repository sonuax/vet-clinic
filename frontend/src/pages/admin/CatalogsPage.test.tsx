// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import CatalogsPage from './CatalogsPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function Where() {
  return <span data-testid="where">{useLocation().search}</span>
}

test('«Довідники»: перемикач «Препарати | Шаблони» показує потрібний розділ і пам\u2019ятає його в адресі', async () => {
  const fetch = vi.fn(() => Promise.resolve(new Response('[]')))
  vi.stubGlobal('fetch', fetch)
  render(
    <MemoryRouter initialEntries={['/admin/catalogs']}>
      <Routes><Route path="/admin/catalogs" element={<><CatalogsPage /><Where /></>} /></Routes>
    </MemoryRouter>,
  )
  const drugs = screen.getByRole('button', { name: 'Препарати' })
  const templates = screen.getByRole('button', { name: 'Шаблони' })
  expect(drugs.getAttribute('aria-pressed')).toBe('true')
  expect(await screen.findByRole('heading', { name: 'Препарати' })).toBeTruthy()
  expect(String((fetch.mock.calls[0] as unknown as [string])[0])).toBe('/api/drugs?include_inactive=true')

  fireEvent.click(templates)
  expect(templates.getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByTestId('where').textContent).toBe('?view=templates')
  expect(await screen.findByText('Шаблонів ще немає.')).toBeTruthy()
  expect((fetch.mock.calls as unknown as [string][]).map(([url]) => url)).toEqual(
    expect.arrayContaining(['/api/record-templates?include_inactive=true', '/api/plan-templates?include_inactive=true']),
  )
})
