import { useState } from 'react'
import * as api from '../../api/clinic'
import { dayKey, number, timeLabel } from '../../pages/owner/schedule'
import { notifyAttentionChanged } from '../useAttention'

/** Висота позначки на шкалі, px: два рядки (текст і кнопки) */
export const MARK_HEIGHT = 56
const GAP = 4

const STATUS = { DONE: 'виконано', SKIPPED: 'пропущено', PLANNED: 'заплановано', CANCELLED: 'скасовано' }

/** Доза для позначки: «2,5 мг» з розрахунку або текстом з призначення */
const dose = (item: api.Procedure) => (item.dose_mg ? `${number(item.dose_mg)} мг` : item.dosage)

/** Місця позначок на шкалі: за часом, але не накладаються — наступна під попередньою. */
export function layoutMarks(procedures: api.Procedure[], top: (at: Date) => number) {
  let bottom = -Infinity
  return procedures.map((item) => {
    const at = Math.max(top(new Date(item.scheduled_at)), bottom + GAP)
    bottom = at + MARK_HEIGHT
    return { item, top: at }
  })
}

interface Props {
  procedures: api.Procedure[]
  petName: (petId: number) => string | undefined
  /** відступ від верху шкали для моменту часу */
  top: (at: Date) => number
  onChange: (procedure: api.Procedure) => void
}

/**
 * Процедури «у стаціонарі» пацієнтів на обраний день — окрема доріжка шкали розкладу. Слотів для запису вони не
 * займають. «Виконано» / «Пропущено» — ті самі перевірки, що на сторінці плану (бекенд): лише лікар, у якого
 * тварина пацієнт, не наперед і не в закритому плані.
 */
export function HospitalMarks({ procedures, petName, top, onChange }: Props) {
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
    <section className="stay-lane" aria-label="Процедури у стаціонарі">
      <h2 className="stay-lane-title small">Процедури у стаціонарі</h2>
      {error && <p className="small error" role="alert">{error}</p>}
      <ol>
        {layoutMarks(procedures, top).map(({ item, top: offset }) => {
          const at = new Date(item.scheduled_at)
          const text = [timeLabel(at), petName(item.pet_id), [item.name, dose(item)].filter(Boolean).join(' ')].filter(Boolean).join(' · ')
          const open = !item.plan_closed && dayKey(at) <= today
          return (
            <li key={item.id} className={`stay-mark st-${item.status}`} style={{ top: offset }}>
              <span className="stay-mark-text" title={text}>{text}</span>
              <span className="stay-mark-actions">
                {item.status === 'PLANNED' && !open ? (
                  <span className="status-tag">{STATUS.PLANNED}</span>
                ) : item.status === 'PLANNED' ? (
                  (
                    <>
                      <button className="dose-done" disabled={saving === item.id} aria-label={`Виконано: ${text}`} onClick={() => mark(item.id, 'DONE')}>Виконано</button>
                      <button className="text-button danger small" disabled={saving === item.id} aria-label={`Пропущено: ${text}`} onClick={() => mark(item.id, 'SKIPPED')}>Пропущено</button>
                    </>
                  )
                ) : (
                  <>
                    <span className={item.status === 'SKIPPED' ? 'status-tag missed' : 'status-tag'}>{STATUS[item.status]}</span>
                    {!item.plan_closed && (
                      <button className="text-button small" disabled={saving === item.id} aria-label={`Скасувати відмітку: ${text}`} onClick={() => mark(item.id, 'PLANNED')}>Скасувати</button>
                    )}
                  </>
                )}
              </span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
