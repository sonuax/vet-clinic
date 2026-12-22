import { useState } from 'react'
import type { Procedure } from '../../api/clinic'
import { canChangeMark } from '../../pages/owner/schedule'

interface Props {
  dose: Procedure
  saving: boolean
  onDone: (id: number, status: 'DONE' | 'SKIPPED' | 'PLANNED') => void
}

/** «Змінити» біля відміченої процедури вдома: виконано ↔ пропущено або скасувати, поки це дозволено (до 23:59 наступного дня). */
export function MarkChange({ dose, saving, onDone }: Props) {
  const [editing, setEditing] = useState(false)
  if (!canChangeMark(dose)) return null
  const apply = (status: 'DONE' | 'SKIPPED' | 'PLANNED') => {
    setEditing(false)
    onDone(dose.id, status)
  }
  if (!editing) return <button className="text-button small" onClick={() => setEditing(true)}>Змінити</button>
  return (
    <span className="mark-edit">
      <button className="dose-done" disabled={saving} onClick={() => apply(dose.status === 'DONE' ? 'SKIPPED' : 'DONE')}>
        {dose.status === 'DONE' ? 'Пропущено' : 'Виконано'}
      </button>
      <button className="text-button small" disabled={saving} onClick={() => apply('PLANNED')}>Скасувати відмітку</button>
      <button className="text-button small" onClick={() => setEditing(false)}>Закрити</button>
    </span>
  )
}
