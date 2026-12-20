import { useCallback, useEffect, useState } from 'react'
import { fetchUnread } from '../api/reminders'

const EVENT = 'reminders:changed'

/** Повідомляє дзвіночок, що власник прочитав нагадування. */
export const notifyRemindersChanged = () => window.dispatchEvent(new Event(EVENT))

/** Кількість непрочитаних сповіщень на сайті; оновлюється щохвилини, при поверненні на вкладку й після «Прочитано». */
export function useUnread(enabled: boolean) {
  const [count, setCount] = useState(0)
  const refresh = useCallback(() => {
    if (enabled) fetchUnread().then((result) => setCount(result.count)).catch(() => undefined)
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
