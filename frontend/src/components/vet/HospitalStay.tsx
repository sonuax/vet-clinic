import { useEffect, useRef, useState, type FormEvent } from 'react'
import * as api from '../../api/clinic'
import { fromClinicInput, plural, price, toClinicInput } from '../../pages/owner/schedule'
import { daysText, plannedCost, started, stayCost, stayMoment } from '../hospital'

const message = (err: unknown) => (err instanceof Error ? err.message : 'Сталася помилка')

interface DischargeProps {
  stay: api.HospitalStay
  onClose: () => void
  onDone: (stay: api.HospitalStay) => void
}

/** «Виписати»: доля невідмічених процедур «у стаціонарі» після виписки — вдома або скасувати. */
export function DischargeDialog({ stay, onClose, onDone }: DischargeProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [choice, setChoice] = useState<'home' | 'cancel'>('home')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal?.()
  }, [])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const done = await api.dischargeHospitalStay(stay.id, stay.remaining > 0 ? choice : null)
      onDone(done)
      dialog.current?.close()
    } catch (err) {
      setError(message(err))
      setBusy(false)
    }
  }

  return (
    <dialog className="drawer" ref={dialog} onClose={onClose} aria-labelledby="discharge-title">
      <form className="pet-form" onSubmit={submit}>
        <div className="drawer-head">
          <h2 id="discharge-title">Виписати: {stay.pet_name}</h2>
          <button type="button" className="drawer-close" aria-label="Закрити" onClick={() => dialog.current?.close()}>✕</button>
        </div>
        {started(stay) ? (
          <p>
            У стаціонарі з {stayMoment(stay.admitted_at)}. На зараз: <strong>{stayCost(stay)}</strong> ({price(stay.price_per_day)} за добу).
            Власник отримає сповіщення, що тварину можна забрати.
          </p>
        ) : (
          <p>
            Госпіталізація ще не почалася ({stayMoment(stay.admitted_at)}): оплати не буде, власник отримає сповіщення, що госпіталізацію скасовано.
          </p>
        )}
        {stay.remaining > 0 ? (
          <fieldset className="discharge-choice">
            <legend>
              Після виписки лишаються {stay.remaining} {plural(stay.remaining, 'невідмічена процедура', 'невідмічені процедури', 'невідмічених процедур')} «у стаціонарі»
            </legend>
            <label>
              <input type="radio" name="remaining" value="home" checked={choice === 'home'} onChange={() => setChoice('home')} />
              <span>
                Перевести «вдома»
                <span className="small muted">власник відмічатиме їх сам і отримуватиме нагадування</span>
              </span>
            </label>
            <label>
              <input type="radio" name="remaining" value="cancel" checked={choice === 'cancel'} onChange={() => setChoice('cancel')} />
              <span>
                Скасувати
                <span className="small muted">процедури лишаться в історії як скасовані</span>
              </span>
            </label>
          </fieldset>
        ) : (
          <p className="small muted">Невідмічених процедур «у стаціонарі» після виписки немає.</p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="form-actions">
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => dialog.current?.close()}>Скасувати</button>
          <button className="btn btn-primary" disabled={busy}>Виписати</button>
        </div>
      </form>
    </dialog>
  )
}

interface PanelProps {
  stay: api.HospitalStay
  /** лікар — автор плану: може змінити орієнтовну виписку */
  author: boolean
  onChanged: () => void
}

/** Блок «Стаціонар» на сторінці плану лікаря. */
export function HospitalPanel({ stay, author, onChanged }: PanelProps) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(toClinicInput(stay.planned_discharge_at))
  const [discharging, setDischarging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = stay.status === 'ACTIVE'

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.updateHospitalStay(stay.id, fromClinicInput(value))
      setEditing(false)
      onChanged()
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={`hospital-panel${stay.overdue ? ' overdue' : ''}`} aria-labelledby="hospital-title">
      <div className="block-head">
        <h2 className="block-title" id="hospital-title">Стаціонар</h2>
        <span className={`status-tag${active ? ' st-SCHEDULED' : ' st-COMPLETED'}`}>{active ? 'У стаціонарі' : 'Виписано'}</span>
      </div>
      <dl className="hospital-facts">
        <div><dt>Госпіталізація</dt><dd>{stayMoment(stay.admitted_at)}</dd></div>
        {active ? (
          <div>
            <dt>Орієнтовна виписка</dt>
            <dd>
              {stayMoment(stay.planned_discharge_at)}
              {stay.overdue && <strong className="pet-state urgent">минула — тварину не виписано</strong>}
            </dd>
          </div>
        ) : (
          <div><dt>Виписка</dt><dd>{stayMoment(stay.discharged_at!)}</dd></div>
        )}
        <div>
          <dt>{!active ? 'Підсумок' : started(stay) ? 'Поточна вартість' : 'Орієнтовно до виписки'}</dt>
          <dd><strong>{active && !started(stay) ? plannedCost(stay) : stayCost(stay)}</strong> <span className="small muted">({price(stay.price_per_day)} за добу)</span></dd>
        </div>
      </dl>
      {active && editing && (
        <form className="hospital-edit" onSubmit={save}>
          <label className="field">
            Нова орієнтовна виписка
            <input type="datetime-local" required min={toClinicInput(stay.admitted_at)} value={value} onChange={(event) => setValue(event.target.value)} autoFocus />
          </label>
          <span className="confirm">
            <button className="btn btn-primary a-small" disabled={busy}>Зберегти</button>
            <button type="button" className="btn btn-secondary a-small" disabled={busy} onClick={() => setEditing(false)}>Скасувати</button>
          </span>
        </form>
      )}
      {active && !editing && (
        <span className="confirm">
          <button className="btn btn-primary a-small" onClick={() => setDischarging(true)}>Виписати</button>
          {author && <button className="btn btn-secondary a-small" onClick={() => (setValue(toClinicInput(stay.planned_discharge_at)), setEditing(true))}>Змінити орієнтовну виписку</button>}
        </span>
      )}
      {!active && <p className="small muted">Перебування: {daysText(stay.days ?? 0)}, {price(stay.total ?? '0')}.</p>}
      {error && <p className="small error" role="alert">{error}</p>}
      {discharging && <DischargeDialog stay={stay} onClose={() => setDischarging(false)} onDone={onChanged} />}
    </section>
  )
}
