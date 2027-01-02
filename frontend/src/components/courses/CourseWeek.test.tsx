// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import type { Procedure } from '../../api/clinic'
import { dayKey } from '../../pages/owner/schedule'
import { CourseWeek } from './CourseWeek'

const dose = (id: number, name: string, place: 'HOME' | 'CLINIC') =>
  ({
    id, plan_id: 1, prescription_id: id, pet_id: 1, name, dosage: '', kind: 'MEDICATION', place, status: 'PLANNED',
    scheduled_at: new Date().toISOString(), completed_at: null, completed_by_name: null, completed_by_role: null,
    dose_formula: null, dose_mg: null, rescheduled: false, plan_closed: false, replaces_id: null,
  }) as unknown as Procedure

afterEach(cleanup)

test('сьогодні: «у стаціонарі» лишається в календарі курсу, але без «Виконано / Пропущено» — відмічає лікар', () => {
  render(<CourseWeek doses={[dose(1, 'Байтрил', 'CLINIC'), dose(2, 'Пробіотик', 'HOME')]} focus={dayKey(new Date())} onMark={() => {}} />)
  const clinic = screen.getByTitle('Байтрил').closest('.cell') as HTMLElement
  expect(within(clinic).getByText('у стаціонарі')).toBeTruthy()
  expect(within(clinic).queryByRole('button')).toBeNull()
  const home = screen.getByTitle('Пробіотик').closest('.cell') as HTMLElement
  expect(within(home).getAllByRole('button').length).toBe(2)
})
