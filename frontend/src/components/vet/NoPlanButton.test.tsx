// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { NoPlanButton } from './NoPlanButton'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const QUESTION = 'Позначити, що план лікування не потрібен?'
const trigger = () => screen.getByRole('button', { name: 'План не потрібен: Луна' })

test('спершу питає підтвердження; «Ні» нічого не надсилає й повертає фокус', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  render(<NoPlanButton recordId={5} petName="Луна" />)
  expect(screen.queryByText(QUESTION)).toBeNull()
  fireEvent.click(trigger())
  expect(screen.getByText(QUESTION)).toBeTruthy()
  expect(document.activeElement?.textContent).toBe('Ні')
  fireEvent.click(screen.getByRole('button', { name: 'Ні' }))
  expect(screen.queryByText(QUESTION)).toBeNull()
  expect(document.activeElement).toBe(trigger())
  expect(fetch).not.toHaveBeenCalled()
})

test('«Так» надсилає PATCH no-plan і оновлює список і лічильники', async () => {
  const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ id: 5, needs_treatment_plan: false }))))
  vi.stubGlobal('fetch', fetch)
  const changed = vi.fn()
  window.addEventListener('attention:changed', changed)
  render(<NoPlanButton recordId={5} petName="Луна" />)
  fireEvent.click(trigger())
  fireEvent.click(screen.getByRole('button', { name: 'Так' }))
  await waitFor(() => expect(changed).toHaveBeenCalledTimes(1))
  const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
  expect(url).toBe('/api/medical-records/5/no-plan')
  expect(init.method).toBe('PATCH')
  window.removeEventListener('attention:changed', changed)
})

test('помилку сервера показує в рядку', async () => {
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify({ detail: 'За цим записом уже створено план лікування' }), { status: 409 })))
  render(<NoPlanButton recordId={5} petName="Луна" />)
  fireEvent.click(trigger())
  fireEvent.click(screen.getByRole('button', { name: 'Так' }))
  expect((await screen.findByRole('alert')).textContent).toBe('За цим записом уже створено план лікування')
  expect((screen.getByRole('button', { name: 'Так' }) as HTMLButtonElement).disabled).toBe(false)
})
