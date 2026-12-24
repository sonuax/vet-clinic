import { useCallback, useEffect, useState } from 'react'
import { fetchAffectedCount } from '../api/schedule'

const EVENT = 'affected:changed'
export const notifyAffectedChanged = () => window.dispatchEvent(new Event(EVENT))

/** Скільки прийомів адміністратор має передати чи скасувати (відсутність міг додати й сам лікар). */
export function useAffectedCount(enabled: boolean) {
  const [count, setCount] = useState(0)
  const refresh = useCallback(() => {
    if (enabled) fetchAffectedCount().then(setCount).catch(() => undefined)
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

  return enabled ? count : 0
}
