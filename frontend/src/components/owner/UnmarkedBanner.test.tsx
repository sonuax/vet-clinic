// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test } from 'vitest'
import { UnmarkedBanner } from './UnmarkedBanner'

afterEach(cleanup)

const alert = { pet_id: 4, pet_name: 'Барсик', plan_id: 9, prescription_id: 12, name: 'Паста', count: 2, procedure_ids: [31, 30] }

test('банер з кількістю доз і кнопкою «Відмітити» до календаря курсу', () => {
  render(<MemoryRouter><UnmarkedBanner alerts={[alert]} /></MemoryRouter>)
  expect(screen.getByRole('status').textContent).toContain('Барсик: 2 дози «Паста» без відмітки')
  expect(screen.getByRole('link', { name: 'Відмітити' }).getAttribute('href')).toBe('/owner/pets/4#course-9')
})

test('немає серій — немає банера', () => {
  const { container } = render(<MemoryRouter><UnmarkedBanner alerts={[]} /></MemoryRouter>)
  expect(container.innerHTML).toBe('')
})
