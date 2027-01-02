import { PLACE_LABELS, placeLabel, type MedicalRecord, type Place, type Prescription, type Procedure, type TreatmentPlan } from '../../api/clinic'
import { clip, firstSentence } from '../../components/vet/recordTitle'
import { durationLabel, fromKey, fullDate, intervalLabel, joinFilled, number, visitSummary } from './schedule'

export type Field = readonly [label: string, value: string]

export const PLACE_LABEL: Record<Place, string> = PLACE_LABELS

/**
 * Поля медичного запису для власника — у «Записах» і у виписці. Порожні не показуються, примітки лікаря
 * (`notes`) — ніколи: це внутрішнє поле клініки, API власнику його й не віддає.
 * `reason` — що власник написав під час запису («Що турбує?»): показується, якщо лікар не заповнив скарги.
 */
export function recordFields(record: MedicalRecord, reason?: string | null): Field[] {
  const day = (key: string | null) => key && fullDate(fromKey(key))
  const rows: [string, string | null | undefined][] = [
    record.complaints ? ['Скарги', record.complaints] : ['Причина звернення', reason],
    ['Огляд', record.examination],
    ['Діагноз', record.diagnosis],
    ['Вакцина', record.vaccine_name],
    ['Серія', record.vaccine_batch],
    ['Вага', record.weight_kg && `${number(record.weight_kg)} кг`],
    ['Рекомендації', record.recommendations],
    ['Повторний огляд', day(record.follow_up_date)],
    ['Наступне щеплення', day(record.next_vaccination_date)],
  ]
  return rows.flatMap(([label, value]) => {
    const text = joinFilled([value?.trim()])
    return text ? [[label, text] as const] : []
  })
}

/** Короткий підсумок згорнутого запису: перше речення висновку до 80 символів; щеплення — як і раніше. */
export function visitBrief(record: MedicalRecord): string {
  if (record.record_type === 'VACCINATION' || !record.diagnosis?.trim()) return visitSummary(record)
  return clip(firstSentence(record.diagnosis))
}

/** Доза в мг так само, як на сервері (`treatment_schedule.dose_for`): менша за 1 мг — до 0,01, інакше до 0,1. */
export function doseFor(weight: number, rate: number): number | null {
  const dose = weight * rate
  const step = dose < 1 ? 100 : 10
  const rounded = Math.round((dose + Number.EPSILON) * step) / step
  return rounded > 0 ? rounded : null
}

/**
 * Рядок «Доза» у виписці. Для дози за вагою — формула «28 кг × 1 мг/кг = 28 мг»: з першої процедури курсу
 * (за вагою, з якою її розраховано), а якщо процедур немає — за вагою на прийомі. Інакше — дозування текстом.
 */
export function doseLine(prescription: Prescription, doses: Procedure[], weightKg?: string | null): string {
  const rate = prescription.dose_mg_per_kg
  if (!rate) return joinFilled([prescription.dosage]) || '—'
  const held = doses.filter((dose) => dose.status !== 'CANCELLED')
  const formula = (held.length ? held : doses).find((dose) => dose.dose_formula)?.dose_formula
  if (formula) return formula
  const dose = weightKg ? doseFor(Number(weightKg), Number(rate)) : null
  if (weightKg && dose) return `${number(weightKg)} кг × ${number(rate)} мг/кг = ${number(String(dose))} мг`
  return `${number(rate)} мг/кг`
}

export interface PrescriptionRow {
  id: number
  name: string
  place: string
  dose: string
  interval: string
  duration: string
  start: string
  end: string
}

/** Таблиця призначень плану: дати — за процедурами, що не скасовані (інакше — за першою дозою). */
export function prescriptionRows(plan: TreatmentPlan, procedures: Procedure[], weightKg?: string | null): PrescriptionRow[] {
  return plan.prescriptions.map((item) => {
    const doses = procedures
      .filter((dose) => dose.prescription_id === item.id)
      .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
    const held = doses.filter((dose) => dose.status !== 'CANCELLED')
    const first = held[0]?.scheduled_at ?? item.first_dose_at
    const last = held[held.length - 1]?.scheduled_at ?? first
    return {
      id: item.id,
      name: item.name,
      place: placeLabel(item),
      dose: doseLine(item, doses, weightKg),
      interval: item.interval_hours ? intervalLabel(item.interval_hours) : 'одноразово',
      duration: item.duration_days ? durationLabel(item.duration_days) : '—',
      start: fullDate(new Date(first)),
      end: fullDate(new Date(last)),
    }
  })
}
