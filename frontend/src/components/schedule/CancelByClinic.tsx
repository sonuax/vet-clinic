import { useId, useState, type FormEvent } from 'react'
import { cancelByClinic } from '../../api/schedule'

interface Props {
  appointmentId: number
  /** підставлена причина: її побачить власник */
  reason?: string
  onDone: () => void
  onClose: () => void
}

/** Скасування прийому клінікою: причина обов'язкова й одразу надсилається власнику. */
export function CancelByClinic({ appointmentId, reason = '', onDone, onClose }: Props) {
  const id = useId()
  const [text, setText] = useState(reason)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await cancelByClinic(appointmentId, text.trim())
      onDone()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося скасувати прийом')
      setSaving(false)
    }
  }

  return (
    <form className="clinic-cancel" onSubmit={submit}>
      <label className="field" htmlFor={id}>Причина скасування (її побачить власник)</label>
      <input id={id} required autoFocus maxLength={255} pattern=".*\S.*" value={text} onChange={(e) => setText(e.target.value)} />
      {error && <p className="small error" role="alert">{error}</p>}
      <span className="confirm">
        <button className="btn btn-accent a-small" disabled={saving}>Скасувати прийом</button>
        <button type="button" className="btn btn-secondary a-small" disabled={saving} onClick={onClose}>Не скасовувати</button>
      </span>
    </form>
  )
}
