import { useState, type FormEvent } from 'react'
import * as api from '../../api/schedule'
import { dayKey, fromKey, fullDate, joinFilled } from '../../pages/owner/schedule'

const range = (item: api.Absence) =>
  item.date_from === item.date_to
    ? fullDate(fromKey(item.date_from))
    : `${fullDate(fromKey(item.date_from))} – ${fullDate(fromKey(item.date_to))}`

/** Форма відсутності: адміністратор обирає лікаря (`vets`), лікар вказує лише свою. */
export function AbsenceForm({ vets, onCreated }: { vets?: api.VetName[]; onCreated: () => void }) {
  const today = dayKey(new Date())
  const [vetId, setVetId] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api.createAbsence({ ...(vets && { vet_id: Number(vetId) }), date_from: from, date_to: to, reason: reason.trim() })
      setFrom('')
      setTo('')
      setReason('')
      onCreated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти відсутність')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="schedule-form" onSubmit={submit}>
      {vets && (
        <label className="field">
          Лікар
          <select required value={vetId} onChange={(e) => setVetId(e.target.value)}>
            <option value="">Оберіть лікаря</option>
            {vets.map((vet) => <option key={vet.id} value={vet.id}>{vet.full_name}</option>)}
          </select>
        </label>
      )}
      <div className="field-pair">
        <label className="field">
          З
          <input type="date" required min={today} value={from} onChange={(e) => (setFrom(e.target.value), (!to || to < e.target.value) && setTo(e.target.value))} />
        </label>
        <label className="field">
          По (включно)
          <input type="date" required min={from || today} value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
      </div>
      <label className="field">
        Причина (власники її не бачать)
        <input required maxLength={255} pattern=".*\S.*" placeholder="Наприклад, відпустка" value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <button className="btn btn-primary" disabled={saving}>Додати відсутність</button>
    </form>
  )
}

export function AbsenceList({ items, withVet, onDelete, busy }: { items: api.Absence[]; withVet?: boolean; busy: boolean; onDelete: (id: number) => void }) {
  if (!items.length) return <p className="small muted">Запланованих відсутностей немає.</p>
  return (
    <ul className="lined">
      {items.map((item) => (
        <li key={item.id} className="schedule-row">
          <span className="row-body">
            <strong>{range(item)}</strong>
            <span className="small muted">{joinFilled([withVet && item.vet.full_name, item.reason])}</span>
          </span>
          <button className="text-button danger" disabled={busy} aria-label={`Видалити відсутність ${range(item)}`} onClick={() => onDelete(item.id)}>Видалити</button>
        </li>
      ))}
    </ul>
  )
}
