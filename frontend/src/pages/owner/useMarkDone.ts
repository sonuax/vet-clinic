import { useState } from 'react'
import { markDone, type Procedure } from '../../api/clinic'

/** Список процедур і відмітка «виконано». */
export function useMarkDone(initial: Procedure[]) {
  const [procedures, setProcedures] = useState(initial)
  const [saving, setSaving] = useState<number[]>([])
  const [markError, setMarkError] = useState('')

  async function complete(id: number) {
    setSaving((ids) => [...ids, id])
    setMarkError('')
    try {
      const updated = await markDone(id)
      setProcedures((items) => items.map((item) => (item.id === id ? updated : item)))
    } catch (err) {
      setMarkError(err instanceof Error ? err.message : 'Не вдалося зберегти')
    } finally {
      setSaving((ids) => ids.filter((item) => item !== id))
    }
  }

  return { procedures, setProcedures, saving, markError, complete }
}
