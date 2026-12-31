import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import * as api from '../../api/clinic'
import { notifyAttentionChanged } from '../useAttention'
import { RecordTemplates } from './RecordTemplates'
import '../../styles/pages.css'

interface Props {
  pet: api.Pet
  /** прийом, який запис завершує: запис створюється лише так */
  appointment: api.Appointment
  services: api.Service[]
  /** редагування власного запису замість створення */
  record?: api.MedicalRecord
  onClose: () => void
  onSaved: () => void
}

/** Дні за часом клініки (YYYY-MM-DD): раніша дата наступного щеплення бекендом відхиляється */
const clinicDay = (date: Date) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Kyiv' }).format(date)
/** Найраніша дата наступного щеплення: завтра, але не раніше дня після прийому */
const earliestNext = (iso: string) => {
  const tomorrow = clinicDay(new Date(Date.now() + 24 * 3_600_000))
  const afterVisit = clinicDay(new Date(new Date(iso).getTime() + 24 * 3_600_000))
  return tomorrow > afterVisit ? tomorrow : afterVisit
}
/** Збережена раніше дата лишається дозволеною, навіть якщо вона вже сьогодні */
const minDate = (iso: string, saved?: string | null) => (saved && saved < earliestNext(iso) ? saved : earliestNext(iso))

/** Попередження з'являється внизу довгої форми: прокручуємо до його кнопок */
const reveal = (box: HTMLDivElement | null) => box?.scrollIntoView({ block: 'end' })

/**
 * Бічна панель «Завершити прийом»: медичний запис. Якщо вибрано «Потрібен план лікування», після збереження
 * пропонує призначити лікування. З `record` — редагування власного запису (до 23:59 наступного дня).
 */
export function RecordForm({ pet, appointment, services, record, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  // минуло менше половини тривалості: перед збереженням перепитуємо
  const [early, setEarly] = useState<number | null>(null)
  const confirmed = useRef(false)
  const [saved, setSaved] = useState<api.MedicalRecord | null>(null)
  // шаблон плану з останнього застосованого шаблону висновку (з «Потрібен план лікування»)
  const [planTemplateId, setPlanTemplateId] = useState<number | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  const close = () => dialog.current?.close()

  const service = services.find((item) => item.id === appointment.service_id)
  // тип визначає послуга; прийом без послуги — звичайний огляд
  const type: api.RecordType = record?.record_type ?? service?.record_type ?? 'EXAM'
  // діагноз обов'язковий лише для послуг, де власник описує скаргу («Прийом при захворюванні»)
  const diagnosisRequired = type === 'EXAM' && (!service || service.requires_reason)
  const duration = service?.duration_minutes ?? (new Date(appointment.ends_at).getTime() - new Date(appointment.starts_at).getTime()) / 60_000
  const [needsPlan, setNeedsPlan] = useState(record?.needs_treatment_plan ?? false)
  const [nextDate, setNextDate] = useState(record?.next_vaccination_date ?? '')
  const [followUp, setFollowUp] = useState(record?.follow_up_date ?? '')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const passed = Math.max(0, Math.floor((Date.now() - new Date(appointment.starts_at).getTime()) / 60_000))
    if (!record && !confirmed.current && passed < duration / 2) {
      setEarly(passed)
      return
    }
    confirmed.current = false
    const form = new FormData(event.currentTarget)
    // під час редагування порожнє поле очищає збережене значення
    const text = (name: string) => String(form.get(name) ?? '').trim() || (record ? null : undefined)
    const weight = text('weight')
    const data: api.RecordChange = { weight_kg: weight ? Number(weight) : weight === null ? null : undefined }
    if (type === 'EXAM') {
      Object.assign(data, { complaints: text('complaints'), examination: text('examination'), diagnosis: text('diagnosis'), recommendations: text('recommendations') })
    } else if (type === 'VACCINATION') {
      Object.assign(data, { vaccine_name: text('vaccine_name'), vaccine_batch: text('vaccine_batch'), notes: text('notes'), next_vaccination_date: text('next_vaccination_date') })
    } else {
      Object.assign(data, { diagnosis: text('diagnosis'), recommendations: text('recommendations') })
    }
    if (type !== 'VACCINATION') Object.assign(data, { needs_treatment_plan: needsPlan, follow_up_date: text('follow_up_date') })
    setSaving(true)
    setError('')
    try {
      const result = record
        ? await api.updateRecord(record.id, data)
        : await api.createRecord({ ...data, appointment_id: appointment.id } as api.RecordInput)
      notifyAttentionChanged()
      onSaved()
      setSaving(false)
      // «Призначити лікування» пропонуємо лише тоді, коли лікар вибрав «Потрібен план лікування»
      if (!record && result.needs_treatment_plan) setSaved(result)
      else close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти запис')
      setSaving(false)
    }
  }

  return (
    <dialog className="drawer" ref={dialog} onClose={onClose}>
      {saved ? (
        <div className="pet-form">
          <div className="drawer-head">
            <h2>Прийом завершено: {pet.name}</h2>
            <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
          </div>
          <p>Медичний запис збережено. Призначити лікування за цим записом?</p>
          <div className="form-actions">
            <button type="button" className="btn btn-secondary" onClick={close}>Пізніше</button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate(`/vet/plans/new?record=${saved.id}${planTemplateId ? `&template=${planTemplateId}` : ''}`)}
            >
              Призначити лікування
            </button>
          </div>
        </div>
      ) : (
      <form className="pet-form" ref={form} onSubmit={submit}>
        <div className="drawer-head">
          <h2>{record ? 'Редагувати запис' : 'Завершити прийом'}: {pet.name}</h2>
          <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
        </div>
        {pet.allergies.length > 0 && <p className="allergy-pill">Алергія: {pet.allergies.join(', ')}</p>}
        {service && <p className="small muted">{service.name}</p>}
        <RecordTemplates
          form={form}
          type={type}
          serviceId={appointment.service_id}
          needsPlan={needsPlan}
          onApply={(template) => {
            if (template.needs_treatment_plan && type !== 'VACCINATION') setNeedsPlan(true)
            setPlanTemplateId(template.needs_treatment_plan ? template.plan_template_id : null)
          }}
        />
        {type === 'EXAM' && (
          <>
            <label className="field">
              Скарги
              <textarea name="complaints" rows={2} maxLength={5000} defaultValue={(record ? record.complaints : appointment.reason) ?? ''} />
            </label>
            <label className="field">
              Огляд
              <textarea name="examination" rows={3} maxLength={5000} defaultValue={record?.examination ?? ''} />
            </label>
            <label className="field">
              Діагноз{diagnosisRequired ? '' : ' (необов’язково)'}
              <input name="diagnosis" defaultValue={record?.diagnosis ?? ''} required={diagnosisRequired} maxLength={500} pattern={diagnosisRequired ? '.*\\S.*' : undefined} />
            </label>
          </>
        )}
        {type === 'VACCINATION' && (
          <>
            <label className="field">
              Вакцина
              <input name="vaccine_name" defaultValue={record?.vaccine_name ?? ''} required maxLength={255} pattern=".*\S.*" />
            </label>
            <label className="field">
              Серія (необов’язково)
              <input name="vaccine_batch" defaultValue={record?.vaccine_batch ?? ''} maxLength={100} />
            </label>
          </>
        )}
        {type === 'PROCEDURE' && (
          <label className="field">
            Результат або висновок
            <textarea name="diagnosis" defaultValue={record?.diagnosis ?? ''} required rows={3} maxLength={500} />
          </label>
        )}
        <label className="field">
          Вага, кг
          <input name="weight" type="number" min="0.01" max="999.99" step="0.01" defaultValue={(record ? record.weight_kg : pet.weight_kg) ?? ''} />
        </label>
        {type === 'VACCINATION' ? (
          <>
            <label className="field">
              Реакція (необов’язково)
              <textarea name="notes" rows={2} maxLength={5000} defaultValue={record?.notes ?? ''} />
            </label>
            <label className="field">
              Дата наступного щеплення (необов’язково)
              <input
                name="next_vaccination_date"
                type="date"
                min={minDate(appointment.starts_at, record?.next_vaccination_date)}
                value={nextDate}
                onChange={(e) => setNextDate(e.target.value)}
              />
              <span className="small muted">За 3 дні до цієї дати власник отримає нагадування.</span>
            </label>
          </>
        ) : (
          <>
            <label className="field">
              Рекомендації
              <textarea name="recommendations" rows={3} maxLength={5000} defaultValue={record?.recommendations ?? ''} />
            </label>
            <label className="field">
              Повторний огляд: рекомендована дата (необов’язково)
              <input
                name="follow_up_date"
                type="date"
                min={minDate(appointment.starts_at, record?.follow_up_date)}
                value={followUp}
                onChange={(e) => setFollowUp(e.target.value)}
              />
              <span className="small muted">За 3 дні до цієї дати власник отримає нагадування записатися.</span>
            </label>
            <fieldset className="field">
              <legend>Подальші дії</legend>
              <div className="segmented">
                <button type="button" aria-pressed={!needsPlan} onClick={() => setNeedsPlan(false)}>План лікування не потрібен</button>
                <button type="button" aria-pressed={needsPlan} onClick={() => setNeedsPlan(true)}>Потрібен план лікування</button>
              </div>
            </fieldset>
          </>
        )}
        {error && <p className="small error" role="alert">{error}</p>}
        {early !== null ? (
          <div className="early-visit" role="alert" ref={reveal}>
            <p>Прийом почався {early < 1 ? 'щойно' : `${early} хв тому`}, а послуга триває {duration} хв. Завершити зараз?</p>
            <div className="form-actions">
              <button type="button" className="btn btn-secondary" disabled={saving} onClick={() => setEarly(null)}>Повернутися</button>
              <button className="btn btn-primary" disabled={saving} onClick={() => { confirmed.current = true }}>Так, завершити</button>
            </div>
          </div>
        ) : (
          <div className="form-actions">
            <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
            <button className="btn btn-primary" disabled={saving}>{record ? 'Зберегти зміни' : 'Зберегти й завершити'}</button>
          </div>
        )}
      </form>
      )}
    </dialog>
  )
}
