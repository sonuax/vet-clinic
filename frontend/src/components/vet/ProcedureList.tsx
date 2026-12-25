import { useState } from 'react'
import * as api from '../../api/clinic'
import { notifyAttentionChanged } from '../useAttention'
import { dayKey, markedBy, shortDate, timeLabel } from '../../pages/owner/schedule'

interface Props {
  procedures: api.Procedure[]
  onChange: (procedure: api.Procedure) => void
  /** закритий план: лише перегляд */
  readOnly?: boolean
  /** підпис біля назви, наприклад кличка */
  caption?: (procedure: api.Procedure) => string | undefined
}

const DONE = { DONE: 'виконано', SKIPPED: 'пропущено', PLANNED: 'заплановано', CANCELLED: 'скасовано' }

/**
 * Процедури з відмітками. Лікар відмічає й виправляє лише «у клініці»; «вдома» відмічає власник,
 * тому для них лише статус і «відмітка: Ім'я, час» без кнопок. Майбутні дні відмічати не можна.
 */
export function ProcedureList({ procedures, onChange, readOnly: locked, caption }: Props) {
  const [saving, setSaving] = useState<number | null>(null)
  const [error, setError] = useState('')
  const today = dayKey(new Date())

  async function mark(id: number, status: 'DONE' | 'SKIPPED' | 'PLANNED') {
    setSaving(id)
    setError('')
    try {
      onChange(await api.markProcedure(id, status))
      notifyAttentionChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося відмітити')
    } finally {
      setSaving(null)
    }
  }

  return (
    <>
      {error && <p className="small error" role="alert">{error}</p>}
      <ul className="lined">
        {procedures.map((item) => {
          const at = new Date(item.scheduled_at)
          const readOnly = locked || item.plan_closed
          // «вдома» без відмітки до кінця дня: власник не відмітив
          const unmarked = item.place === 'HOME' && item.status === 'PLANNED' && dayKey(at) < today
          return (
            <li key={item.id} className="procedure">
              <span className="procedure-time">
                <strong>{timeLabel(at)}</strong>
                <span className="small muted">{shortDate(at)}</span>
              </span>
              <span className="row-body">
                <strong>{item.name}</strong>
                <span className="small muted">
                  {[caption?.(item), item.dose_formula ?? item.dosage, item.rescheduled && 'перенесено з ночі', item.replaces_id && 'додано замість пропущеної'].filter(Boolean).join(' · ')}
                </span>
                <span className="small muted">
                  {item.place === 'HOME' ? 'вдома' : 'у клініці'}
                  {markedBy(item) && ` · ${markedBy(item)}`}
                </span>
              </span>
              {!readOnly && item.place === 'CLINIC' && item.status === 'PLANNED' && dayKey(at) <= today ? (
                <span className="procedure-actions">
                  <button className="dose-done" disabled={saving === item.id} onClick={() => mark(item.id, 'DONE')}>Виконано</button>
                  <button className="text-button danger" disabled={saving === item.id} onClick={() => mark(item.id, 'SKIPPED')}>Пропущено</button>
                </span>
              ) : (
                <span className="procedure-actions">
                  <span className={item.status === 'SKIPPED' || unmarked ? 'status-tag missed' : 'status-tag'}>{unmarked ? 'не відмічено' : DONE[item.status]}</span>
                  {/* лікар виправляє або скасовує лише свої відмітки «у клініці» */}
                  {!readOnly && item.place === 'CLINIC' && item.status !== 'PLANNED' && (
                    <>
                      <button className="text-button small" disabled={saving === item.id} onClick={() => mark(item.id, item.status === 'DONE' ? 'SKIPPED' : 'DONE')}>
                        {item.status === 'DONE' ? 'Позначити пропущеною' : 'Позначити виконаною'}
                      </button>
                      <button className="text-button small" disabled={saving === item.id} onClick={() => mark(item.id, 'PLANNED')}>Скасувати відмітку</button>
                    </>
                  )}
                </span>
              )}
            </li>
          )
        })}
      </ul>
    </>
  )
}
