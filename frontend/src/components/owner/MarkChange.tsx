import { useState } from 'react'
import type { Procedure } from '../../api/clinic'
import { MarkIcon } from './MarkIcon'
import { canChangeMark } from '../../pages/owner/schedule'

interface Props {
  dose: Procedure
  saving: boolean
  /** у вузькій картці тижня — іконки замість тексту */
  compact?: boolean
  onDone: (id: number, status: 'DONE' | 'SKIPPED' | 'PLANNED') => void
}

/** «Змінити» біля відміченої процедури вдома: виконано ↔ пропущено або скасувати, поки це дозволено (до 23:59 наступного дня). */
export function MarkChange({ dose, saving, compact, onDone }: Props) {
  const [editing, setEditing] = useState(false)
  if (!canChangeMark(dose)) return null
  const apply = (status: 'DONE' | 'SKIPPED' | 'PLANNED') => {
    setEditing(false)
    onDone(dose.id, status)
  }
  if (!editing) return <button className="text-button small" onClick={() => setEditing(true)}>Змінити</button>
  const other = dose.status === 'DONE' ? 'SKIPPED' : 'DONE'
  if (compact) {
    return (
      <span className="mark-icons">
        <MarkIcon kind={other === 'DONE' ? 'done' : 'skip'} label={other === 'DONE' ? 'Виконано' : 'Пропущено'} disabled={saving} onClick={() => apply(other)} />
        <MarkIcon kind="undo" label="Скасувати відмітку" disabled={saving} onClick={() => apply('PLANNED')} />
      </span>
    )
  }
  return (
    <span className="mark-edit">
      <button className="dose-done" disabled={saving} onClick={() => apply(other)}>
        {dose.status === 'DONE' ? 'Пропущено' : 'Виконано'}
      </button>
      <button className="text-button small" disabled={saving} onClick={() => apply('PLANNED')}>Скасувати відмітку</button>
      <button className="text-button small" onClick={() => setEditing(false)}>Закрити</button>
    </span>
  )
}
