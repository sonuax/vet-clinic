import { useEffect, useRef, useState } from 'react'
import { markNoPlan } from '../../api/clinic'
import { notifyAttentionChanged } from '../useAttention'

/**
 * «План не потрібен» для запису з «потрібен план лікування» (у «Потребують дій» і дзвіночку).
 * Спершу питає підтвердження в самому рядку (як «Так, скасувати / Ні» в записах), потім оновлює
 * список і лічильники лікаря через `notifyAttentionChanged`.
 */
export function NoPlanButton({ recordId, petName }: { recordId: number; petName: string }) {
  const [asking, setAsking] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const trigger = useRef<HTMLButtonElement>(null)
  const wasAsking = useRef(false)

  // «Ні» повертає фокус на кнопку, якою відкрили питання
  useEffect(() => {
    if (wasAsking.current && !asking) trigger.current?.focus()
    wasAsking.current = asking
  }, [asking])

  const confirm = async () => {
    setSaving(true)
    setError('')
    try {
      await markNoPlan(recordId)
      notifyAttentionChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося зберегти')
      setSaving(false)
    }
  }

  if (!asking) {
    return (
      <button ref={trigger} type="button" className="text-button small" aria-label={`План не потрібен: ${petName}`} onClick={() => setAsking(true)}>
        План не потрібен
      </button>
    )
  }
  return (
    <span className="no-plan-ask" role="group" aria-label={`${petName}: план лікування не потрібен?`}>
      <span className="small">Позначити, що план лікування не потрібен?</span>
      <span className="confirm">
        <button type="button" className="btn btn-primary a-small" disabled={saving} onClick={confirm}>Так</button>
        <button type="button" className="btn btn-secondary a-small" disabled={saving} autoFocus onClick={() => setAsking(false)}>Ні</button>
      </span>
      {error && <span className="small error" role="alert">{error}</span>}
    </span>
  )
}
