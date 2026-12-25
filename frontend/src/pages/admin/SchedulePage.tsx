import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { fetchVets } from '../../api/clinic'
import * as api from '../../api/schedule'
import { AbsenceForm, AbsenceList } from '../../components/schedule/Absences'
import { AffectedList } from '../../components/schedule/AffectedList'
import { notifyAffectedChanged } from '../../components/useAffectedCount'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/schedule.css'
import { dayKey, fromKey, fullDate, weekdayLabel } from '../owner/schedule'

interface Data {
  closures: api.Closure[]
  absences: api.Absence[]
  affected: api.Affected[]
}

/** «Розклад клініки»: закриті дати, відсутність лікарів і прийоми, які вони зачіпають. */
export default function SchedulePage() {
  const [data, setData] = useState<Data | null>(null)
  const [vets, setVets] = useState<api.VetName[]>([])
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(
    () =>
      Promise.all([api.fetchClosures(), api.fetchAbsences(), api.fetchAffected()])
        .then(([closures, absences, affected]) => (setData({ closures, absences, affected }), notifyAffectedChanged()))
        .catch((err) => setError(err.message)),
    [],
  )
  useEffect(() => {
    load()
    fetchVets().then(setVets).catch(() => undefined)
  }, [load])

  async function remove(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await action()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося видалити')
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  return (
    <div className="page">
      <h1 className="display page-title">Розклад клініки</h1>
      {error && <p className="small error" role="alert">{error}</p>}
      {message && <p className="notice small" role="status">{message}</p>}
      {data.affected.length > 0 && (
        <section className="affected-panel" aria-label="Прийоми, що потребують рішення">
          <h2 className="block-title">Прийоми, що потребують рішення · {data.affected.length}</h2>
          <p className="small muted">Передайте прийом іншому лікарю на той самий час або скасуйте з причиною. Власник отримає повідомлення одразу.</p>
          <AffectedList items={data.affected} canTransfer onChanged={(text) => (setMessage(text), load())} />
        </section>
      )}
      <div className="a-two">
        <section className="a-section">
          <h2 className="block-title">Закриті дати</h2>
          <p className="small muted">Неділя — постійний вихідний, її додавати не треба.</p>
          <ClosureForm onCreated={(date) => (setMessage(`${fullDate(fromKey(date))} закрито: записатися на цю дату не можна.`), load())} />
          {data.closures.length === 0 && <p className="small muted">Закритих дат немає.</p>}
          <ul className="lined">
            {data.closures.map((item) => (
              <li key={item.id} className="schedule-row">
                <span className="row-body">
                  <strong>{weekdayLabel(fromKey(item.date))}, {fullDate(fromKey(item.date))}</strong>
                  <span className="small muted">{item.reason}</span>
                </span>
                <button className="text-button danger" disabled={busy} aria-label={`Видалити закриту дату ${fullDate(fromKey(item.date))}`} onClick={() => remove(() => api.deleteClosure(item.id))}>
                  Видалити
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section className="a-section">
          <h2 className="block-title">Відсутність лікарів</h2>
          <p className="small muted">Лікар також може додати свою відсутність у «Розкладі».</p>
          <AbsenceForm vets={vets} onCreated={() => (setMessage('Відсутність додано: записатися до лікаря на ці дні не можна.'), load())} />
          <AbsenceList items={data.absences} withVet busy={busy} onDelete={(id) => remove(() => api.deleteAbsence(id))} />
        </section>
      </div>
    </div>
  )
}

function ClosureForm({ onCreated }: { onCreated: (date: string) => void }) {
  const [date, setDate] = useState('')
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api.createClosure({ date, reason: reason.trim() })
      setDate('')
      setReason('')
      onCreated(date)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося закрити дату')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="schedule-form" onSubmit={submit}>
      <label className="field">
        Дата
        <input type="date" required min={dayKey(new Date())} value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <label className="field">
        Причина (її побачать власники)
        <input required maxLength={255} pattern=".*\S.*" placeholder="Наприклад, державне свято" value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      {error && <p className="small error" role="alert">{error}</p>}
      <button className="btn btn-primary" disabled={saving}>Закрити дату</button>
    </form>
  )
}
