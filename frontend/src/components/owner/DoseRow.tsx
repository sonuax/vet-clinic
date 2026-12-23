import type { Procedure } from '../../api/clinic'
import clockNow from '../../assets/clock-now.svg'
import clock from '../../assets/clock.svg'
import { MarkChange } from './MarkChange'
import { markedBy, timeLabel } from '../../pages/owner/schedule'

interface Props {
  dose: Procedure
  isNext?: boolean
  petName?: string
  saving: boolean
  /** без onDone кнопки немає (майбутні дні) */
  onDone?: (id: number, status?: 'DONE' | 'SKIPPED' | 'PLANNED') => void
}

export function DoseRow({ dose, isNext, petName, saving, onDone }: Props) {
  const time = new Date(dose.scheduled_at)
  const state = isNext ? 'next' : dose.status !== 'PLANNED' || time < new Date() ? 'past' : ''
  return (
    <li className={`dose ${state}`}>
      <span className="dose-mark">{dose.status === 'DONE' ? '✓' : <img src={isNext ? clockNow : clock} alt="" />}</span>
      <span className="dose-time">{timeLabel(time)}</span>
      <span className="dose-name">
        {dose.name} {dose.dosage}
        {petName && <span className="small muted"> · {petName}</span>}
        {dose.dose_formula && <span className="dose-note small muted">{dose.dose_formula}</span>}
        {dose.rescheduled && <span className="dose-note small muted">перенесено з нічних годин</span>}
        {markedBy(dose) && <span className="dose-note small muted">{markedBy(dose)}</span>}
      </span>
      {dose.status === 'PLANNED' && dose.place === 'CLINIC' && <span className="status-tag">у клініці</span>}
      {onDone && dose.status === 'PLANNED' && dose.place === 'HOME' && (
        <span className="dose-actions">
          <button className="dose-done" disabled={saving} onClick={() => onDone(dose.id, 'DONE')}>
            Виконано
          </button>
          <button className="dose-done dose-skip" disabled={saving} onClick={() => onDone(dose.id, 'SKIPPED')}>
            Пропущено
          </button>
        </span>
      )}
      {dose.status === 'SKIPPED' && <span className="small muted">пропущено</span>}
      {onDone && <MarkChange dose={dose} saving={saving} onDone={onDone} />}
    </li>
  )
}
