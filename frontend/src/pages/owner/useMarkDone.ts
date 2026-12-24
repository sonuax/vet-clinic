import { useState } from 'react'
import { markProcedure, type Procedure } from '../../api/clinic'

/**
 * Список процедур і відмітка «виконано». `reload` перечитує весь список: пропуск може додати процедуру
 * в кінець курсу, а скасування пропуску — прибрати її.
 */
export function useMarkDone(initial: Procedure[], reload?: () => Promise<Procedure[]>) {
  const [procedures, setProcedures] = useState(initial)
  const [saving, setSaving] = useState<number[]>([])
  const [markError, setMarkError] = useState('')

  /** DONE за замовчуванням; SKIPPED, DONE чи PLANNED (скасування) для зміни відмітки */
  async function complete(id: number, status: 'DONE' | 'SKIPPED' | 'PLANNED' = 'DONE') {
    setSaving((ids) => [...ids, id])
    setMarkError('')
    try {
      const updated = await markProcedure(id, status)
      setProcedures((items) => items.map((item) => (item.id === id ? updated : item)))
      if (reload) setProcedures(await reload())
    } catch (err) {
      setMarkError(err instanceof Error ? err.message : 'Не вдалося зберегти')
    } finally {
      setSaving((ids) => ids.filter((item) => item !== id))
    }
  }

  return { procedures, setProcedures, saving, markError, complete }
}
