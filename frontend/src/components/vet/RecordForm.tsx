import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import * as api from '../../api/clinic'
import { notifyAttentionChanged } from '../useAttention'
import '../../styles/pages.css'

interface Props {
  pet: api.Pet
  /** прийом, який запис завершує: запис створюється лише так */
  appointment: api.Appointment
  services: api.Service[]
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

/** Бічна панель «Завершити прийом»: медичний запис. Після збереження можна одразу призначити лікування. */
export function RecordForm({ pet, appointment, services, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState<api.MedicalRecord | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  const close = () => dialog.current?.close()

  const service = services.find((item) => item.id === appointment.service_id)
  // тип визначає послуга; прийом без послуги — звичайний огляд
  const type: api.RecordType = service?.record_type ?? 'EXAM'
  // діагноз обов'язковий лише для послуг, де власник описує скаргу («Прийом при захворюванні»)
  const diagnosisRequired = type === 'EXAM' && (!service || service.requires_reason)
  const [needsPlan, setNeedsPlan] = useState(false)
  const [nextDate, setNextDate] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim() || undefined
    const weight = text('weight')
    const data: api.RecordInput = {
      appointment_id: appointment.id,
      weight_kg: weight ? Number(weight) : undefined,
    }
    if (type === 'EXAM') {
      Object.assign(data, { complaints: text('complaints'), examination: text('examination'), diagnosis: text('diagnosis'), recommendations: text('recommendations') })
    } else if (type === 'VACCINATION') {
      Object.assign(data, { vaccine_name: text('vaccine_name'), vaccine_batch: text('vaccine_batch'), notes: text('notes'), next_vaccination_date: text('next_vaccination_date') })
    } else {
      Object.assign(data, { diagnosis: text('diagnosis'), recommendations: text('recommendations') })
    }
    if (type !== 'VACCINATION') data.needs_treatment_plan = needsPlan
    setSaving(true)
    setError('')
    try {
      const record = await api.createRecord(data)
      notifyAttentionChanged()
      onSaved()
      setSaved(record)
      setSaving(false)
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
            <button type="button" className="btn btn-primary" onClick={() => navigate(`/vet/plans/new?record=${saved.id}`)}>
              Призначити лікування
            </button>
          </div>
        </div>
      ) : (
      <form className="pet-form" onSubmit={submit}>
        <div className="drawer-head">
          <h2>Завершити прийом: {pet.name}</h2>
          <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
        </div>
        {pet.allergies.length > 0 && <p className="allergy-pill">Алергія: {pet.allergies.join(', ')}</p>}
        {service && <p className="small muted">{service.name}</p>}
        {type === 'EXAM' && (
          <>
            <label className="field">
              Скарги
              <textarea name="complaints" rows={2} maxLength={5000} defaultValue={appointment.reason ?? ''} />
            </label>
            <label className="field">
              Огляд
              <textarea name="examination" rows={3} maxLength={5000} />
            </label>
            <label className="field">
              Діагноз{diagnosisRequired ? '' : ' (необов’язково)'}
              <input name="diagnosis" required={diagnosisRequired} maxLength={500} pattern={diagnosisRequired ? '.*\\S.*' : undefined} />
            </label>
          </>
        )}
        {type === 'VACCINATION' && (
          <>
            <label className="field">
              Вакцина
              <input name="vaccine_name" required maxLength={255} pattern=".*\S.*" />
            </label>
            <label className="field">
              Серія (необов’язково)
              <input name="vaccine_batch" maxLength={100} />
            </label>
          </>
        )}
        {type === 'PROCEDURE' && (
          <label className="field">
            Результат або висновок
            <textarea name="diagnosis" required rows={3} maxLength={500} />
          </label>
        )}
        <label className="field">
          Вага, кг
          <input name="weight" type="number" min="0.01" max="999.99" step="0.01" defaultValue={pet.weight_kg ?? ''} />
        </label>
        {type === 'VACCINATION' ? (
          <>
            <label className="field">
              Реакція (необов’язково)
              <textarea name="notes" rows={2} maxLength={5000} />
            </label>
            <label className="field">
              Дата наступного щеплення (необов’язково)
              <input
                name="next_vaccination_date"
                type="date"
                min={earliestNext(appointment.starts_at)}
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
              <textarea name="recommendations" rows={3} maxLength={5000} />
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
        <div className="form-actions">
          <button type="button" className="btn btn-secondary" onClick={close}>Скасувати</button>
          <button className="btn btn-primary" disabled={saving}>Зберегти й завершити</button>
        </div>
      </form>
      )}
    </dialog>
  )
}
