// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Drug } from '../../api/clinic'
import { DrugsSection } from './DrugsSection'

const drug = (id: number, name: string, changes: Partial<Drug> = {}): Drug => ({
  id, name, active_substance: 'речовина', excipients: null, allergen_groups: [], instruction_url: null, is_active: true,
  verified: true, created_by_id: 1, created_by_name: 'Ірина Бондар', created_at: '2026-12-01T10:00:00Z', matches: [], ...changes,
})

let items: Drug[] = []
let sent: { method: string; url: string; body: Record<string, unknown> }[] = []
let conflict = false

beforeEach(() => {
  items = [drug(1, 'Омепразол'), drug(2, 'Фуросемід', { verified: false, created_by_name: 'Андрій Мельник' })]
  sent = []
  conflict = false
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false
    this.dispatchEvent(new Event('close'))
  }
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET') return Promise.resolve(new Response(JSON.stringify(items)))
    const body = JSON.parse(String(init?.body))
    sent.push({ method, url, body })
    if (method === 'POST') {
      if (conflict) return Promise.resolve(new Response(JSON.stringify({ detail: 'Препарат з такою назвою вже є в довіднику' }), { status: 409 }))
      const created = drug(3, body.name, body)
      items = [...items, created]
      return Promise.resolve(new Response(JSON.stringify(created), { status: 201 }))
    }
    const id = Number(url.split('/').pop())
    items = items.map((item) => (item.id === id ? { ...item, ...body } : item))
    return Promise.resolve(new Response(JSON.stringify(items.find((item) => item.id === id))))
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const row = (name: string) => screen.getByText(name, { selector: 'strong' }).closest('li') as HTMLElement

test('колонка «Перевірено», фільтр «Потребують перевірки» і «Підтвердити»', async () => {
  render(<DrugsSection />)
  await screen.findByText('Омепразол')
  expect(within(row('Омепразол')).getByText('Так')).toBeTruthy()
  expect(within(row('Фуросемід')).getByText('Не перевірено')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Потребують перевірки · 1' }))
  expect(screen.queryByText('Омепразол')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Підтвердити склад: Фуросемід' }))
  await screen.findByText('Усі препарати перевірено.')
  expect(sent).toEqual([{ method: 'PATCH', url: '/api/drugs/2', body: { verified: true } }])
  expect(screen.getByRole('button', { name: 'Потребують перевірки · 0' })).toBeTruthy()
})

test('«Додати препарат» відкриває порожню форму, збереження створює препарат і він з’являється в таблиці', async () => {
  render(<DrugsSection />)
  await screen.findByText('Омепразол')
  fireEvent.click(screen.getByRole('button', { name: 'Додати препарат' }))
  const dialog = screen.getByRole('dialog', { name: 'Додати препарат' })
  const name = within(dialog).getByLabelText('Назва') as HTMLInputElement
  expect(name.value).toBe('')
  expect((within(dialog).getByLabelText('Діюча речовина') as HTMLInputElement).value).toBe('')
  expect(within(dialog).getAllByRole('checkbox').every((box) => !(box as HTMLInputElement).checked)).toBe(true)
  fireEvent.change(name, { target: { value: 'Мелоксикам' } })
  fireEvent.change(within(dialog).getByLabelText('Діюча речовина'), { target: { value: 'мелоксикам' } })
  fireEvent.click(within(dialog).getByLabelText('НПЗЗ'))
  fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))
  await waitFor(() => expect(screen.getByText('Мелоксикам', { selector: 'strong' })).toBeTruthy())
  expect(sent).toEqual([{
    method: 'POST', url: '/api/drugs',
    body: { name: 'Мелоксикам', active_substance: 'мелоксикам', excipients: null, allergen_groups: ['NSAIDS'], instruction_url: null },
  }])
})

test('дубль назви (409) — помилка біля поля «Назва»', async () => {
  conflict = true
  render(<DrugsSection />)
  await screen.findByText('Омепразол')
  fireEvent.click(screen.getByRole('button', { name: 'Додати препарат' }))
  const dialog = screen.getByRole('dialog', { name: 'Додати препарат' })
  const name = within(dialog).getByLabelText('Назва')
  fireEvent.change(name, { target: { value: 'омепразол' } })
  fireEvent.change(within(dialog).getByLabelText('Діюча речовина'), { target: { value: 'омепразол' } })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Зберегти' }))
  const error = await within(dialog).findByText('Препарат з такою назвою вже є в довіднику')
  expect(name.getAttribute('aria-invalid')).toBe('true')
  expect(name.getAttribute('aria-describedby')).toBe(error.id)
})
