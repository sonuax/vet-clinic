import { useState, type FormEvent } from 'react'
import * as api from '../../api/admin'
import { longDate, plural } from '../../pages/owner/schedule'
import { Drawer } from './Drawer'

/** Запити власників на видалення даних; «Знеособити» має два кроки, бо повернути дані не можна. */
export function DeletionRequests({ items, onDone }: { items: api.DeletionRequest[]; onDone: (message: string) => void }) {
  const [chosen, setChosen] = useState<api.DeletionRequest | null>(null)
  if (items.length === 0) return null
  return (
    <section className="affected-panel" aria-label="Запити на видалення даних">
      <h2 className="block-title">Запити на видалення даних · {items.length}</h2>
      <ul className="lined affected">
        {items.map((item) => (
          <li key={item.id} className="affected-row">
            <div className="affected-main">
              <strong>{item.user.full_name}</strong>
              <span className="small">{item.user.email}</span>
              <span className="small muted">запит від {longDate(new Date(item.created_at))}</span>
              {item.future_visits > 0 && <span className="small affected-cause">Має {visits(item.future_visits)}</span>}
            </div>
            <button className="btn btn-secondary a-small" onClick={() => setChosen(item)}>Знеособити</button>
          </li>
        ))}
      </ul>
      {chosen && (
        <Drawer title="Знеособити акаунт?" onClose={() => setChosen(null)}>
          {(close) => <Confirm item={chosen} close={close} onDone={() => (close(), onDone(`Акаунт знеособлено: тепер це «Видалений користувач #${chosen.user.id}».`))} />}
        </Drawer>
      )}
    </section>
  )
}

const visits = (count: number) => `${count} ${plural(count, 'запланований прийом', 'заплановані прийоми', 'запланованих прийомів')}`

function Confirm({ item, close, onDone }: { item: api.DeletionRequest; close: () => void; onDone: () => void }) {
  const [step, setStep] = useState<1 | 2>(1)
  const [email, setEmail] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (step === 1) return setStep(2)
    setSaving(true)
    setError('')
    try {
      await api.anonymize(item.id, email.trim())
      onDone()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося знеособити акаунт')
      setSaving(false)
    }
  }

  return (
    <form className="column" onSubmit={submit}>
      {step === 1 ? (
        <>
          <p><strong>{item.user.full_name}</strong> ({item.user.email})</p>
          <p>Буде стерто ім’я, email, телефон, Telegram і пароль. Тварини, прийоми, медичні записи, плани й звіти не зміняться.</p>
          {item.future_visits > 0 && (
            <p className="small error">Власник має {visits(item.future_visits)}. Вони лишаться в розкладі, а зв’язатися з власником уже не вийде.</p>
          )}
        </>
      ) : (
        <>
          <p><strong>Повернути дані буде неможливо.</strong> Для підтвердження введіть email власника: {item.user.email}</p>
          <label className="field">
            Email власника
            <input type="email" required autoFocus autoComplete="off" value={email} onChange={(e) => (setEmail(e.target.value), setError(''))} />
          </label>
        </>
      )}
      {error && <p className="small error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="btn btn-secondary" onClick={close}>Не знеособлювати</button>
        {step === 1
          ? <button key="next" className="btn btn-primary">Продовжити</button>
          : <button key="final" className="btn btn-accent" disabled={saving || email.trim().toLowerCase() !== item.user.email}>Знеособити назавжди</button>}
      </div>
    </form>
  )
}
