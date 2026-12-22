import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import * as api from '../../api/clinic'
import '../../styles/pages.css'

interface Props {
  pet: api.Pet
  /** прийом, який запис завершує: запис створюється лише так */
  appointment: api.Appointment
  onClose: () => void
  onSaved: () => void
}

/** Бічна панель «Завершити прийом»: медичний запис. Після збереження можна одразу призначити лікування. */
export function RecordForm({ pet, appointment, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState<api.MedicalRecord | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  const close = () => dialog.current?.close()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim() || undefined
    const weight = text('weight')
    setSaving(true)
    setError('')
    try {
      const record = await api.createRecord({
        appointment_id: appointment.id,
        diagnosis: text('diagnosis') ?? '',
        complaints: text('complaints'),
        examination: text('examination'),
        recommendations: text('recommendations'),
        weight_kg: weight ? Number(weight) : undefined,
      })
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
        <label className="field">
          Скарги
          <textarea name="complaints" rows={2} maxLength={5000} defaultValue={appointment.reason ?? ''} />
        </label>
        <label className="field">
          Огляд
          <textarea name="examination" rows={3} maxLength={5000} />
        </label>
        <label className="field">
          Діагноз
          <input name="diagnosis" required maxLength={500} pattern=".*\S.*" />
        </label>
        <label className="field">
          Вага, кг
          <input name="weight" type="number" min="0.01" max="999.99" step="0.01" defaultValue={pet.weight_kg ?? ''} />
        </label>
        <label className="field">
          Рекомендації
          <textarea name="recommendations" rows={3} maxLength={5000} />
        </label>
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
