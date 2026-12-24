import { useCallback, useEffect, useState } from 'react'
import * as api from '../../api/schedule'
import { Drawer } from '../admin/Drawer'
import { AbsenceForm, AbsenceList } from '../schedule/Absences'
import { AffectedList } from '../schedule/AffectedList'
import '../../styles/schedule.css'

/** «Моя відсутність» лікаря: дні, коли до нього не можна записатися, і вже записані на ці дні прийоми. */
export function MyAbsence({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const [absences, setAbsences] = useState<api.Absence[] | null>(null)
  const [affected, setAffected] = useState<api.Affected[]>([])
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(
    () =>
      Promise.all([api.fetchAbsences(), api.fetchAffected()])
        .then(([mine, items]) => (setAbsences(mine), setAffected(items)))
        .catch((err) => setError(err.message)),
    [],
  )
  useEffect(() => {
    load()
  }, [load])

  async function remove(id: number) {
    setBusy(true)
    setError('')
    try {
      await api.deleteAbsence(id)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося видалити')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Drawer title="Моя відсутність" onClose={onClose}>
      {error && <p className="small error" role="alert">{error}</p>}
      {message && <p className="notice small" role="status">{message}</p>}
      {affected.length > 0 && (
        <section>
          <h3 className="block-title">Записані на ці дні · {affected.length}</h3>
          <p className="small muted">Адміністратор може передати їх іншому лікарю. Ви можете скасувати прийом із причиною.</p>
          <AffectedList items={affected} canTransfer={false} onChanged={(text) => (setMessage(text), load(), onChanged())} />
        </section>
      )}
      <AbsenceForm onCreated={() => (setMessage('Відсутність додано: записатися до вас на ці дні не можна.'), load())} />
      {absences && <AbsenceList items={absences} busy={busy} onDelete={remove} />}
    </Drawer>
  )
}
