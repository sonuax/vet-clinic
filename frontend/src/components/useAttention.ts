import { useCallback, useEffect, useState } from 'react'
import { fetchAttention, fetchAttentionItems, type Attention, type AttentionItems } from '../api/clinic'

const EVENT = 'attention:changed'

/** Повідомляє лічильники лікаря, що прийом закрито чи запис створено. */
export const notifyAttentionChanged = () => window.dispatchEvent(new Event(EVENT))

const EMPTY: Attention = { unclosed_appointments: 0, patients_need_plan: 0, missed_procedures: 0, cancelled_visits: 0, overdue_stays: 0, total: 0 }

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

const NO_ITEMS: AttentionItems = { unclosed: [], need_plan: [], missed: [], cancelled: [], overdue_stays: [] }

/** Конкретні справи лікаря (прийоми, записи без плану, пропуски); оновлюються разом з лічильниками. */
export function useAttentionItems(enabled: boolean) {
  const [value, setValue] = useState(NO_ITEMS)
  const refresh = useCallback(() => {
    if (enabled) fetchAttentionItems().then(setValue).catch(() => undefined)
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

  return enabled ? value : NO_ITEMS
}
