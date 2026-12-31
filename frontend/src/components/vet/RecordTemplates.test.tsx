// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useRef } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import type { RecordTemplate } from '../../api/clinic'
import { RecordTemplates } from './RecordTemplates'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const HEALTHY: RecordTemplate = {
  id: 1, name: 'Клінічно здорова', service_id: 6, service_name: 'Профілактичний огляд',
  fields: { complaints: 'Скарг немає', examination: 'Без відхилень', diagnosis: 'Клінічно здорова', recommendations: 'Огляд через рік' },
  needs_treatment_plan: false, plan_template_id: null, plan_template_name: null,
  created_by_id: 2, created_by_name: 'Андрій Мельник', created_at: '2026-12-01T10:00:00Z', is_active: true,
}
const CLEANING: RecordTemplate = { ...HEALTHY, id: 2, name: 'Чистка без ускладнень', fields: { diagnosis: 'Без ускладнень' }, needs_treatment_plan: true, plan_template_id: 7, plan_template_name: 'Догляд' }

const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))

/** Форма огляду, як у «Завершити прийом» (некеровані поля з defaultValue) */
function Form({ onApply = () => {} }: { onApply?: (template: RecordTemplate) => void }) {
  const form = useRef<HTMLFormElement>(null)
  return (
    <form ref={form}>
      <RecordTemplates form={form} type="EXAM" serviceId={6} needsPlan={false} onApply={onApply} />
      <label>Скарги<textarea name="complaints" defaultValue="Кульгає на ліву лапу" /></label>
      <label>Огляд<textarea name="examination" defaultValue="" /></label>
      <label>Діагноз<input name="diagnosis" defaultValue="" /></label>
      <label>Рекомендації<textarea name="recommendations" defaultValue="Огляд через рік" /></label>
      <label>Вага<input name="weight" defaultValue="5.2" /></label>
    </form>
  )
}
const value = (name: string) => (screen.getByLabelText(name) as HTMLInputElement).value

test('чип заповнює лише порожні поля й питає про заміну заповнених', async () => {
  const fetch = vi.fn(() => reply([HEALTHY, CLEANING]))
  vi.stubGlobal('fetch', fetch)
  render(<Form />)
  fireEvent.click(await screen.findByRole('button', { name: 'Клінічно здорова' }))
  expect(String((fetch.mock.calls[0] as unknown as [string])[0])).toBe('/api/record-templates?service_id=6')

  // порожні — одразу з шаблону; той самий текст — без питання; вага не змінюється
  expect(value('Огляд')).toBe('Без відхилень')
  expect(value('Діагноз')).toBe('Клінічно здорова')
  expect(value('Вага')).toBe('5.2')
  // заповнене іншим текстом — лише після відповіді
  expect(value('Скарги')).toBe('Кульгає на ліву лапу')
  const question = screen.getByRole('alert')
  expect(question.textContent).toContain('Замінити текст? Ці поля вже заповнені: Скарги.')
  fireEvent.click(screen.getByRole('button', { name: 'Залишити мій текст' }))
  expect(value('Скарги')).toBe('Кульгає на ліву лапу')
  expect(screen.queryByRole('alert')).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: 'Клінічно здорова' }))
  fireEvent.click(screen.getByRole('button', { name: 'Замінити' }))
  expect(value('Скарги')).toBe('Скарг немає')
  expect(screen.getByRole('status').textContent).toBe('Шаблон «Клінічно здорова» застосовано')
})

test('шаблон з планом передає «Потрібен план лікування» і шаблон плану', async () => {
  vi.stubGlobal('fetch', vi.fn(() => reply([HEALTHY, CLEANING])))
  const onApply = vi.fn()
  render(<Form onApply={onApply} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Чистка без ускладнень' }))
  expect(onApply).toHaveBeenCalledWith(CLEANING)
  expect(value('Діагноз')).toBe('Без ускладнень')
})

test('«Зберегти як шаблон»: назва і поточні значення полів без ваги', async () => {
  const fetch = vi.fn((_url: string, init?: RequestInit) => (init?.method === 'POST' ? reply({ ...HEALTHY, id: 9, name: 'Кульгавість' }, 201) : reply([])))
  vi.stubGlobal('fetch', fetch)
  render(<Form />)
  fireEvent.click(await screen.findByRole('button', { name: 'Зберегти як шаблон' }))
  fireEvent.click(screen.getByRole('button', { name: 'Зберегти шаблон' }))
  expect(screen.getByRole('alert').textContent).toBe('Вкажіть назву шаблону')
  fireEvent.change(screen.getByLabelText('Назва шаблону'), { target: { value: 'Кульгавість' } })
  // Enter у назві зберігає шаблон, а не надсилає форму запису
  fireEvent.keyDown(screen.getByLabelText('Назва шаблону'), { key: 'Enter' })
  expect(await screen.findByRole('button', { name: 'Кульгавість' })).toBeTruthy()
  const [url, init] = fetch.mock.calls.find(([, init]) => init?.method === 'POST')!
  expect(url).toBe('/api/record-templates')
  expect(JSON.parse(String(init!.body))).toEqual({
    name: 'Кульгавість', service_id: 6, needs_treatment_plan: false,
    fields: { complaints: 'Кульгає на ліву лапу', recommendations: 'Огляд через рік' },
  })
})
