import { expect, test } from 'vitest'
import type { MedicalRecord, Prescription, Procedure, TreatmentPlan } from '../../api/clinic'
import { doseFor, doseLine, prescriptionRows, recordFields, visitBrief } from './visitRecord'

const record = (extra: Partial<MedicalRecord>): MedicalRecord => ({
  id: 1, pet_id: 1, vet_id: 2, appointment_id: 3, record_type: 'EXAM', diagnosis: null, vaccine_name: null, vaccine_batch: null,
  next_vaccination_date: null, follow_up_date: null, needs_treatment_plan: false, complaints: null, examination: null,
  recommendations: null, weight_kg: null, created_at: '2026-12-20T10:00:00Z', ...extra,
})
const rx = (extra: Partial<Prescription>): Prescription => ({
  id: 7, kind: 'MEDICATION', name: 'Омепразол', drug_id: null, drug: null, dosage: null, dose_mg_per_kg: null, place: 'HOME', on_missed: 'NONE',
  interval_hours: 24, duration_days: 3, first_dose_at: '2026-12-21T08:00:00Z', unmarked_alert: true, unmarked_threshold: 2, ...extra,
})
const dose = (extra: Partial<Procedure>): Procedure => ({
  id: 1, plan_id: 5, prescription_id: 7, dose_mg: null, pet_id: 1, name: 'Омепразол', dosage: null, dose_formula: null,
  scheduled_at: '2026-12-21T08:00:00Z', status: 'PLANNED', replaces_id: null, rescheduled: false, place: 'HOME', kind: 'MEDICATION',
  completed_at: null, completed_by_name: null, completed_by_role: null, plan_closed: false, ...extra,
})

test('поля запису: порожні й «-» приховано, примітки лікаря не показуються', () => {
  const fields = recordFields(record({
    complaints: 'Блювання', examination: '  ', diagnosis: 'Гастрит', recommendations: '-', weight_kg: '28.40',
    follow_up_date: '2027-01-05', notes: 'внутрішня примітка',
  }))
  expect(fields).toEqual([['Скарги', 'Блювання'], ['Діагноз', 'Гастрит'], ['Вага', '28,4 кг'], ['Повторний огляд', '05.01.2027']])
})

test('без скарг — причина звернення з запису на прийом; без неї — нічого', () => {
  expect(recordFields(record({ diagnosis: 'Отит' }), 'Чухає вухо')).toEqual([['Причина звернення', 'Чухає вухо'], ['Діагноз', 'Отит']])
  expect(recordFields(record({}), null)).toEqual([])
})

test('щеплення: вакцина, серія, наступне щеплення', () => {
  const fields = recordFields(record({ record_type: 'VACCINATION', vaccine_name: 'Нобівак', vaccine_batch: 'A123', next_vaccination_date: '2027-12-20' }))
  expect(fields).toEqual([['Вакцина', 'Нобівак'], ['Серія', 'A123'], ['Наступне щеплення', '20.12.2027']])
})

test('доза за вагою — формула з процедури курсу', () => {
  const doses = [dose({ status: 'CANCELLED', dose_formula: '30 кг × 1 мг/кг = 30 мг' }), dose({ dose_formula: '28 кг × 1 мг/кг = 28 мг' })]
  expect(doseLine(rx({ dose_mg_per_kg: '1.000' }), doses, '30')).toBe('28 кг × 1 мг/кг = 28 мг')
})

test('доза за вагою без процедур — рахується від ваги на прийомі, як на сервері', () => {
  expect(doseLine(rx({ dose_mg_per_kg: '1.000' }), [], '28.00')).toBe('28 кг × 1 мг/кг = 28 мг')
  expect(doseLine(rx({ dose_mg_per_kg: '0.100' }), [], '4.25')).toBe('4,25 кг × 0,1 мг/кг = 0,43 мг')
  expect(doseLine(rx({ dose_mg_per_kg: '2.500' }), [], null)).toBe('2,5 мг/кг')
  expect(doseFor(3.33, 1.5)).toBe(5)
})

test('доза текстом або «—»', () => {
  expect(doseLine(rx({ dosage: '1 таблетка' }), [])).toBe('1 таблетка')
  expect(doseLine(rx({}), [])).toBe('—')
})

test('рядки призначень: місце, інтервал, тривалість і дати за нескасованими процедурами', () => {
  const plan = { id: 5, prescriptions: [rx({ dose_mg_per_kg: '1.000' }), rx({ id: 8, kind: 'VACCINATION', name: 'Сказ', place: 'CLINIC', interval_hours: null, duration_days: null })] } as TreatmentPlan
  const doses = [
    dose({ id: 1, scheduled_at: '2026-12-21T08:00:00Z', dose_formula: '28 кг × 1 мг/кг = 28 мг' }),
    dose({ id: 2, scheduled_at: '2026-12-22T08:00:00Z' }),
    dose({ id: 3, scheduled_at: '2026-12-23T08:00:00Z', status: 'CANCELLED' }),
  ]
  expect(prescriptionRows(plan, doses)).toEqual([
    { id: 7, name: 'Омепразол', place: 'вдома', dose: '28 кг × 1 мг/кг = 28 мг', interval: 'щодня', duration: '3 дні', start: '21.12.2026', end: '22.12.2026' },
    // вакцинація «у стаціонарі» не буває, навіть зі старим CLINIC у БД
    { id: 8, name: 'Сказ', place: 'щеплення в клініці', dose: '—', interval: 'одноразово', duration: '—', start: '21.12.2026', end: '21.12.2026' },
  ])
})

test('короткий підсумок: перше речення висновку, не довше 80 символів', () => {
  const long = 'УЗД черевної порожнини: стінка шлунка потовщена до 6 мм, шаруватість збережена, печінка без змін. Далі.'
  const brief = visitBrief(record({ diagnosis: long }))
  expect(brief.length).toBeLessThanOrEqual(80)
  expect(brief.endsWith('…')).toBe(true)
  expect(visitBrief(record({ diagnosis: 'Гастрит. Дієта.' }))).toBe('Гастрит')
  expect(visitBrief(record({}))).toBe('Огляд')
  expect(visitBrief(record({ record_type: 'VACCINATION', vaccine_name: 'Нобівак' }))).toBe('Нобівак')
})
