import { useState } from 'react'
import * as api from '../../api/clinic'
import { unmarkedRule } from './unmarkedRule'

const PLACES = api.PLACE_LABELS

interface Props {
  plan: api.TreatmentPlan
  procedures: api.Procedure[]
  onChanged: () => Promise<void>
}

/**
 * «Де виконується» для кожного призначення. Змінити можна, доки є невідмічені майбутні процедури;
 * змінюються лише невідмічені, виконані й пропущені лишаються як були.
 */
export function PlaceSettings({ plan, procedures, onChanged }: Props) {
  const [saving, setSaving] = useState<number | null>(null)
  const [error, setError] = useState('')
  const now = new Date()
  const active = plan.status === 'ACTIVE'

  async function change(prescription: api.Prescription, place: api.Place) {
    setSaving(prescription.id)
    setError('')
    try {
      await api.setPrescriptionPlace(plan.id, prescription.id, place)
      await onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити місце')
    } finally {
      setSaving(null)
    }
  }

  return (
    <section className="place-settings">
      <h2 className="block-title">Де виконується</h2>
      {active && plan.hospital_stay?.status === 'ACTIVE' && (
        <p className="small muted">«У стаціонарі» — тварина в клініці, процедури відмічає лікар. Якщо перевести всі призначення «вдома», тварину буде виписано зі стаціонару з підрахунком на цей момент.</p>
      )}
      {error && <p className="small error" role="alert">{error}</p>}
      <ul className="lined">
        {plan.prescriptions.map((item) => {
          const open = procedures.some(
            (entry) => entry.prescription_id === item.id && entry.status === 'PLANNED' && new Date(entry.scheduled_at) > now,
          )
          return (
            <li key={item.id} className="place-row">
              <span className="row-body">
                <strong>{item.name}</strong>
                {item.interval_hours && <span className="small muted">якщо пропущено: {api.MISSED[item.on_missed]}</span>}
                {unmarkedRule(item) && <span className="small muted">{unmarkedRule(item)}</span>}
              </span>
              {item.kind === 'VACCINATION' ? (
                <span className="small muted">{api.VACCINATION_PLACE} · відмічає лікар</span>
              ) : active && open ? (
                <span className="segmented" role="group" aria-label={`Де виконується: ${item.name}`}>
                  {(['HOME', 'CLINIC'] as const).map((value) => (
                    <button
                      type="button"
                      key={value}
                      aria-pressed={item.place === value}
                      disabled={saving === item.id}
                      onClick={() => item.place !== value && change(item, value)}
                    >
                      {PLACES[value]}
                    </button>
                  ))}
                </span>
              ) : (
                <span className="small muted">{PLACES[item.place]}{active ? ' · невідмічених майбутніх процедур немає' : ''}</span>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
