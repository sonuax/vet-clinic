import { useEffect, useRef, useState, type FormEvent } from 'react'
import * as api from '../../api/clinic'
import '../../styles/pages.css'

interface Props {
  pet: api.Pet
  /** прийом, який запис завершує; без нього — окремий запис у картці */
  appointment?: api.Appointment
  onClose: () => void
  onSaved: () => void
}

/** Бічна панель нового медичного запису. */
export function RecordForm({ pet, appointment, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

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
      await api.createRecord({
        pet_id: pet.id,
        appointment_id: appointment?.id,
        diagnosis: text('diagnosis') ?? '',
        complaints: text('complaints'),
        examination: text('examination'),
        recommendations: text('recommendations'),
        weight_kg: weight ? Number(weight) : undefined,
      })
      onSaved()
      close()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти запис')
      setSaving(false)
    }
  }

  return (
    <dialog className="drawer" ref={dialog} onClose={onClose}>
      <form className="pet-form" onSubmit={submit}>
        <div className="drawer-head">
          <h2>{appointment ? 'Завершити прийом' : 'Новий запис'}: {pet.name}</h2>
          <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
        </div>
        {pet.allergies.length > 0 && <p className="allergy-pill">Алергія: {pet.allergies.join(', ')}</p>}
        <label className="field">
          Скарги
          <textarea name="complaints" rows={2} maxLength={5000} defaultValue={appointment?.reason ?? ''} />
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
          <button className="btn btn-primary" disabled={saving}>{appointment ? 'Зберегти й завершити' : 'Зберегти запис'}</button>
        </div>
      </form>
    </dialog>
  )
}
