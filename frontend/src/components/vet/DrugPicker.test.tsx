// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Drug } from '../../api/clinic'
import { DrugPicker } from './DrugPicker'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const PROBIOTIC: Drug = {
  id: 9,
  name: 'Пробіотик (Пробіо-Вет)',
  active_substance: 'Enterococcus faecium',
  excipients: 'крохмаль (пшениця), молочна сироватка, декстроза',
  allergen_groups: ['CEREALS', 'DAIRY'],
  instruction_url: 'https://example.com/probio',
  is_active: true,
  verified: true,
  created_by_id: 1,
  created_by_name: 'Ірина Бондар',
  created_at: '2026-12-01T10:00:00Z',
  matches: [{ allergy: 'злаки', reason: 'група алергенів препарату', found: 'злаки' }],
}

const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))

/** Поле в стані, як у формі плану */
function Harness({ onPick }: { onPick?: (name: string, drug: Drug | null) => void }) {
  const [state, setState] = useState<{ name: string; drug: Drug | null }>({ name: '', drug: null })
  return (
    <DrugPicker
      label="Назва препарату"
      name={state.name}
      drug={state.drug}
      petId={10}
      onChange={(name, drug) => (setState({ name, drug }), onPick?.(name, drug))}
    />
  )
}

const input = () => screen.getByRole('combobox', { name: 'Назва препарату' })

test('вибір з довідника показує «Склад» і червоний рядок збігу з алергією', async () => {
  const fetch = vi.fn((url: string) => reply(String(url).startsWith('/api/drugs?') ? [PROBIOTIC] : []))
  vi.stubGlobal('fetch', fetch)
  render(<Harness />)
  fireEvent.change(input(), { target: { value: 'пробіо' } })
  const option = await screen.findByRole('option', { name: /Пробіотик/ })
  expect(String(fetch.mock.calls[0][0])).toBe('/api/drugs?query=%D0%BF%D1%80%D0%BE%D0%B1%D1%96%D0%BE&pet_id=10')
  fireEvent.mouseDown(option)

  expect((input() as HTMLInputElement).value).toBe(PROBIOTIC.name)
  const card = screen.getByRole('group', { name: `Склад: ${PROBIOTIC.name}` })
  expect(card.textContent).toContain('Enterococcus faecium')
  expect(card.textContent).not.toContain('не перевірено')
  expect(card.textContent).toContain('крохмаль (пшениця), молочна сироватка, декстроза')
  expect(card.textContent).toContain('злаки, молочні (лактоза)')
  expect(screen.getByRole('link', { name: /Інструкція/ }).getAttribute('href')).toBe('https://example.com/probio')
  const match = screen.getByText('⚠ Містить: злаки — алергія тварини: злаки')
  expect(match.className).toBe('drug-match')
  // знайдено в довіднику — додавати нічого
  expect(screen.queryByRole('button', { name: /Додати в довідник/ })).toBeNull()

  // інша назва — препарат уже не вибрано, склад зникає
  fireEvent.change(input(), { target: { value: 'Пробіотик' } })
  expect(screen.queryByRole('group', { name: /Склад/ })).toBeNull()
})

test('клавіатура: ↓ і Enter обирають препарат, не надсилаючи форму', async () => {
  vi.stubGlobal('fetch', vi.fn(() => reply([PROBIOTIC])))
  const onPick = vi.fn()
  render(<Harness onPick={onPick} />)
  fireEvent.change(input(), { target: { value: 'пробіо' } })
  await screen.findByRole('option')
  fireEvent.keyDown(input(), { key: 'ArrowDown' })
  expect(input().getAttribute('aria-activedescendant')).toMatch(/option-0$/)
  const enter = fireEvent.keyDown(input(), { key: 'Enter' })
  expect(enter).toBe(false) // preventDefault
  expect(onPick).toHaveBeenLastCalledWith(PROBIOTIC.name, PROBIOTIC)
})

test('«Додати в довідник»: нова назва зберігається й одразу обрана', async () => {
  const created = { ...PROBIOTIC, id: 21, name: 'Фуросемід', active_substance: 'фуросемід', excipients: null, allergen_groups: ['DAIRY'], instruction_url: null, matches: [] }
  const fetch = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return reply(created, 201)
    // пошук після збереження — зі збігами для тварини
    return reply(String(url).includes('%D0%A4%D1%83%D1%80') ? [created] : [])
  })
  vi.stubGlobal('fetch', fetch)
  const onPick = vi.fn()
  render(<Harness onPick={onPick} />)
  fireEvent.change(input(), { target: { value: 'фуросемід' } })
  fireEvent.click(await screen.findByRole('button', { name: '+ Додати в довідник' }))

  const form = screen.getByRole('group', { name: 'Новий препарат у довіднику' })
  expect((screen.getByLabelText('Назва') as HTMLInputElement).value).toBe('фуросемід')
  // без діючої речовини не надсилає
  fireEvent.click(screen.getByRole('button', { name: 'Зберегти в довідник' }))
  expect(screen.getByRole('alert').textContent).toBe('Вкажіть назву й діючу речовину')
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

  fireEvent.change(screen.getByLabelText('Назва'), { target: { value: 'Фуросемід' } })
  fireEvent.change(screen.getByLabelText('Діюча речовина'), { target: { value: 'фуросемід' } })
  fireEvent.click(screen.getByRole('checkbox', { name: 'молочні (лактоза)' }))
  expect(form.querySelectorAll('input[type=checkbox]')).toHaveLength(12)
  fireEvent.click(screen.getByRole('button', { name: 'Зберегти в довідник' }))

  await waitFor(() => expect(onPick).toHaveBeenLastCalledWith('Фуросемід', created))
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST')!
  expect(post[0]).toBe('/api/drugs')
  expect(JSON.parse(String(post[1]!.body))).toEqual({
    name: 'Фуросемід', active_substance: 'фуросемід', excipients: null, allergen_groups: ['DAIRY'], instruction_url: null,
  })
  expect(screen.queryByRole('group', { name: 'Новий препарат у довіднику' })).toBeNull()
  expect(screen.getByRole('group', { name: 'Склад: Фуросемід' })).toBeTruthy()
})

test('помилка довідника (дубль назви) показується у формі', async () => {
  const fetch = vi.fn((_url: string, init?: RequestInit) =>
    init?.method === 'POST' ? reply({ detail: 'Препарат з такою назвою вже є в довіднику' }, 409) : reply([]),
  )
  vi.stubGlobal('fetch', fetch)
  render(<Harness />)
  fireEvent.change(input(), { target: { value: 'Омепразол' } })
  fireEvent.click(await screen.findByRole('button', { name: '+ Додати в довідник' }))
  fireEvent.change(screen.getByLabelText('Діюча речовина'), { target: { value: 'омепразол' } })
  fireEvent.keyDown(screen.getByLabelText('Діюча речовина'), { key: 'Enter' })
  expect(await screen.findByText('Препарат з такою назвою вже є в довіднику')).toBeTruthy()
})

test('непідтверджений препарат: біля складу плашка «склад не перевірено адміністратором»', async () => {
  const added = { ...PROBIOTIC, id: 10, name: 'Фуросемід', verified: false, matches: [] }
  vi.stubGlobal('fetch', vi.fn(() => reply([added])))
  render(<Harness />)
  fireEvent.change(input(), { target: { value: 'фуро' } })
  fireEvent.mouseDown(await screen.findByRole('option', { name: /Фуросемід/ }))
  const card = screen.getByRole('group', { name: 'Склад: Фуросемід' })
  expect(card.querySelector('.status-tag')?.textContent).toBe('склад не перевірено адміністратором')
})
