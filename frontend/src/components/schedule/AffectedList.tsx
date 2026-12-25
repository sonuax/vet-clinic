import { useState } from 'react'
import * as api from '../../api/schedule'
import { fullDate, joinFilled, timeLabel, weekdayLabel } from '../../pages/owner/schedule'
import { CancelByClinic } from './CancelByClinic'

interface Props {
  items: api.Affected[]
  /** передає прийом лише адміністратор, лікар може тільки скасувати свій */
  canTransfer: boolean
  onChanged: (message: string) => void
}

const CAUSE = { CLOSURE: 'Клініка зачинена', ABSENCE: 'Лікар відсутній', BLOCKED: 'Лікар не приймає' }

/** Прийоми на закриту дату, відсутність лікаря чи до заблокованого лікаря: кожен треба передати або скасувати. */
export function AffectedList({ items, canTransfer, onChanged }: Props) {
  return (
    <ul className="lined affected">
      {items.map((item) => <Row key={item.id} item={item} canTransfer={canTransfer} onChanged={onChanged} />)}
    </ul>
  )
}

function Row({ item, canTransfer, onChanged }: { item: api.Affected } & Omit<Props, 'items'>) {
  const [vetId, setVetId] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const start = new Date(item.starts_at)
  const chosen = item.candidates.find((vet) => String(vet.id) === vetId)

  async function transfer() {
    if (!chosen) return
    setSaving(true)
    setError('')
    try {
      await api.transferAppointment(item.id, chosen.id)
      onChanged(`Прийом (${item.pet_name}) передано: ${chosen.full_name}. Власника повідомлено.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося передати прийом')
      setSaving(false)
    }
  }

  return (
    <li className="affected-row">
      <div className="affected-main">
        <strong>{weekdayLabel(start)}, {fullDate(start)} · {timeLabel(start)}</strong>
        <span className="small">{joinFilled([`${item.pet_name} (${item.pet_species})`, item.service_name, item.vet_name])}</span>
        <span className="small muted">{joinFilled([`власник: ${item.owner_name}`, item.owner_phone])}</span>
        <span className="small affected-cause">{CAUSE[item.cause]}: {item.cause_reason}</span>
      </div>
      {cancelling ? (
        <CancelByClinic
          appointmentId={item.id}
          // причину відсутності чи блокування лікаря власнику не розкриваємо
          reason={item.cause === 'CLOSURE' ? `Клініка не працює: ${item.cause_reason}`.slice(0, 255) : item.cause === 'BLOCKED' ? 'Лікар більше не приймає' : 'Лікар відсутній'}
          onDone={() => onChanged(`Прийом (${item.pet_name}) скасовано. Власника повідомлено.`)}
          onClose={() => setCancelling(false)}
        />
      ) : (
        <div className="affected-actions">
          {canTransfer && item.candidates.length > 0 && (
            <>
              <select aria-label={`Передати лікарю: ${item.pet_name}`} value={vetId} onChange={(e) => setVetId(e.target.value)}>
                <option value="">Передати лікарю…</option>
                {item.candidates.map((vet) => (
                  <option key={vet.id} value={vet.id}>{joinFilled([vet.full_name, vet.specialization], ', ')}</option>
                ))}
              </select>
              <button className="btn btn-primary a-small" disabled={!chosen || saving} onClick={transfer}>Передати</button>
            </>
          )}
          {canTransfer && item.candidates.length === 0 && (
            <span className="small muted">
              {item.cause === 'CLOSURE' ? 'У цей день клініка зачинена, передати не можна.' : 'Немає іншого лікаря, вільного в цей час.'}
            </span>
          )}
          <button className="btn btn-secondary a-small" disabled={saving} onClick={() => setCancelling(true)}>Скасувати</button>
        </div>
      )}
      {error && <p className="small error" role="alert">{error}</p>}
    </li>
  )
}
