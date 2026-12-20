import { useEffect, useState } from 'react'
import * as api from '../../api/reminders'
import { ReminderGroups } from '../../components/reminders/ReminderList'
import '../../styles/pages.css'

/** Лікар бачить нагадування своїх пацієнтів і їхні статуси; нічого не змінює. */
export default function VetRemindersPage() {
  const [tab, setTab] = useState<'upcoming' | 'sent'>('upcoming')
  const [items, setItems] = useState<api.Reminder[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    setItems(null)
    setError('')
    ;(tab === 'upcoming' ? api.fetchUpcoming() : api.fetchSent())
      .then((result) => current && setItems(result))
      .catch((err) => current && setError(err.message))
    return () => {
      current = false
    }
  }, [tab])

  const events = items ? api.groupEvents(items) : []
  return (
    <div className="column reminders-vet">
      <div className="page-head">
        <h1 className="display page-title">Нагадування</h1>
        <div className="segmented tabs-switch">
          <button aria-pressed={tab === 'upcoming'} onClick={() => setTab('upcoming')}>Майбутні</button>
          <button aria-pressed={tab === 'sent'} onClick={() => setTab('sent')}>Надіслані</button>
        </div>
      </div>
      <p className="notice small">Лише перегляд: нагадування надсилаються власникам автоматично — про прийоми, процедури й щеплення ваших пацієнтів.</p>
      {error && <p className="small error" role="alert">{error}</p>}
      {items === null && !error && <p className="muted">Завантаження…</p>}
      {items !== null && events.length === 0 && (
        <p className="muted">{tab === 'upcoming' ? 'Найближчими днями нагадувань немає.' : 'За останній місяць нічого не надсилалось.'}</p>
      )}
      {events.length > 0 && <ReminderGroups events={events} direction={tab} showOwner />}
    </div>
  )
}
