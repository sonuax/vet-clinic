import { useCallback, useEffect, useState } from 'react'
import { fetchAttention, type Attention } from '../api/clinic'

const EVENT = 'attention:changed'

/** Повідомляє лічильники лікаря, що прийом закрито чи запис створено. */
export const notifyAttentionChanged = () => window.dispatchEvent(new Event(EVENT))

const EMPTY: Attention = { unclosed_appointments: 0, patients_need_plan: 0, missed_procedures: 0, total: 0 }

/** Лічильники «потрібні дії» лікаря: оновлюються щохвилини, при поверненні на вкладку й після змін. */
export function useAttention(enabled: boolean) {
  const [value, setValue] = useState(EMPTY)
  const refresh = useCallback(() => {
    if (enabled) fetchAttention().then(setValue).catch(() => undefined)
  }, [enabled])

  useEffect(() => {
    refresh()
    if (!enabled) return
    const timer = setInterval(refresh, 60_000)
    window.addEventListener(EVENT, refresh)
    window.addEventListener('focus', refresh)
    return () => {
      clearInterval(timer)
      window.removeEventListener(EVENT, refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [enabled, refresh])

  return enabled ? value : EMPTY
}
