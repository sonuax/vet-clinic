import { useState } from 'react'
import { Link } from 'react-router-dom'
import allPaw from '../../assets/all-pets-paw.svg'
import bellLarge from '../../assets/bell-large.svg'
import buttonPaw from '../../assets/button-paw.svg'
import chevron from '../../assets/chevron.svg'
import clockNow from '../../assets/clock-now.svg'
import clock from '../../assets/clock.svg'
import plus from '../../assets/plus.svg'
import { markDone, type Procedure } from '../../api/clinic'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import { PetPhoto } from './PetPhoto'
import { dayKey, dayLabel, daysBetween, longDate, monthLabel, plural, timeLabel } from './schedule'
import { useOwnerData, type OwnerData } from './useOwnerData'

export default function OwnerDashboard() {
  const { data, error } = useOwnerData()
  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>
  return <Home data={data} />
}

function Home({ data }: { data: OwnerData }) {
  const { user } = useAuth()
  const [selected, setSelected] = useState<number | null>(null)
  const [procedures, setProcedures] = useState<Procedure[]>(data.procedures)
  const [saving, setSaving] = useState<number[]>([])
  const [markError, setMarkError] = useState('')
  const now = new Date()
  const today = dayKey(now)

  const petById = new Map(data.pets.map((pet) => [pet.id, pet]))
  const visible = (petId: number) => petById.has(petId) && (selected === null || petId === selected)
  const plans = data.plans.filter((plan) => visible(plan.pet_id))
  const prescriptions = plans.flatMap((plan) =>
    plan.prescriptions.map((item) => ({ item, plan, pet: petById.get(plan.pet_id)! })),
  )

  const doses = procedures.filter((dose) => visible(dose.pet_id))
  const planned = doses.filter((dose) => dose.status === 'PLANNED')
  const next = planned.find((dose) => new Date(dose.scheduled_at) >= now)
  // прострочені теж ще треба виконати
  const remaining = planned.length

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

  const upcoming = prescriptions
    .map((entry) => ({ ...entry, date: new Date(entry.item.first_dose_at) }))
    .filter((entry) => dayKey(entry.date) > today)
    .sort((a, b) => a.date.getTime() - b.date.getTime())
    .slice(0, 3)

  const appointments = data.appointments.filter((item) => visible(item.pet_id)).slice(0, 3)
  const serviceName = (id: number | null) => data.services.find((s) => s.id === id)?.name ?? 'Прийом'
  const vetName = (id: number) => data.vets.find((v) => v.id === id)?.full_name ?? 'Лікар'
  const inDays = (date: Date) => {
    const days = daysBetween(today, dayKey(date))
    return `через ${days} ${plural(days, 'день', 'дні', 'днів')}`
  }

  const summary = [
    remaining
      ? `Сьогодні ще ${remaining} ${plural(remaining, 'процедура', 'процедури', 'процедур')}.`
      : 'На сьогодні більше процедур немає.',
    appointments[0] &&
      `Найближчий прийом — ${longDate(new Date(appointments[0].starts_at))} о ${timeLabel(new Date(appointments[0].starts_at))}.`,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className="home">
      <div className="home-head">
        <div className="home-intro">
          <h1 className="display page-title">Привіт, {user?.full_name.split(' ')[0]}!</h1>
          <p className="home-summary muted">{data.pets.length ? summary : 'Додайте першу тварину, щоб записатися на прийом.'}</p>
          <div className="home-actions">
            <Link className="btn btn-accent" to="/owner/appointments">
              <img src={plus} alt="" />
              Записатися на прийом
            </Link>
            <Link className="btn btn-secondary" to="/owner/pets">
              <img src={buttonPaw} alt="" />
              Мої тварини
            </Link>
          </div>
        </div>

        {data.pets.length > 0 && (
          <div className="pet-switch">
            <span className="small muted">Показати для</span>
            <div className="pet-list">
              <button className="pet-option" aria-pressed={selected === null} onClick={() => setSelected(null)}>
                <span className="pet-ring">
                  <span className="pet-all">
                    <img src={allPaw} alt="" />
                  </span>
                </span>
                Усі
              </button>
              {data.pets.map((pet) => (
                <button key={pet.id} className="pet-option" aria-pressed={selected === pet.id} onClick={() => setSelected(pet.id)}>
                  <span className="pet-ring">
                    <PetPhoto pet={pet} size={58} />
                  </span>
                  {pet.name}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="home-columns">
        <section className="appear">
          <h2 className="section-title">Сьогодні</h2>
          {doses.length === 0 && <p className="muted">Призначень на сьогодні немає.</p>}
          {markError && <p className="small error" role="alert">{markError}</p>}
          <ul className="rows">
            {doses.map((dose) => {
              const time = new Date(dose.scheduled_at)
              const state = dose === next ? 'next' : dose.status !== 'PLANNED' || time < now ? 'past' : ''
              return (
                <li key={dose.id} className={`dose ${state}`}>
                  <span className="dose-mark">
                    {dose.status === 'DONE' ? '✓' : <img src={state === 'next' ? clockNow : clock} alt="" />}
                  </span>
                  <span className="dose-time">{timeLabel(time)}</span>
                  <span className="dose-name">
                    {dose.name} {dose.dosage}
                    {selected === null && <span className="small muted"> · {petById.get(dose.pet_id)?.name}</span>}
                    {dose.dose_formula && <span className="dose-note small muted">{dose.dose_formula}</span>}
                    {dose.rescheduled && <span className="dose-note small muted">перенесено з нічних годин</span>}
                  </span>
                  {dose.status === 'PLANNED' && (
                    <button className="dose-done" disabled={saving.includes(dose.id)} onClick={() => complete(dose.id)}>
                      Виконано
                    </button>
                  )}
                  {dose.status === 'SKIPPED' && <span className="small muted">пропущено</span>}
                </li>
              )
            })}
          </ul>
        </section>

        <section className="appear" style={{ '--dot': 'var(--soft)' } as React.CSSProperties}>
          <h2 className="section-title">Найближчі прийоми</h2>
          {appointments.length === 0 && <p className="muted">Запланованих прийомів немає.</p>}
          <ul className="rows">
            {appointments.map((appointment) => {
              const start = new Date(appointment.starts_at)
              return (
                <li key={appointment.id} className="row">
                  <span className="date-chip">
                    <span className="display">{dayLabel(start)}</span>
                    {monthLabel(start)}
                  </span>
                  <span className="row-body">
                    <strong>{serviceName(appointment.service_id)}</strong>
                    <span className="small muted">
                      {vetName(appointment.vet_id)} · {timeLabel(start)}
                    </span>
                  </span>
                  <PetPhoto pet={petById.get(appointment.pet_id)!} size={40} />
                </li>
              )
            })}
          </ul>
          <Link className="more-link" to="/owner/appointments">
            Усі записи
            <img src={chevron} alt="" />
          </Link>
        </section>

        <section className="appear" style={{ '--dot': 'var(--accent)' } as React.CSSProperties}>
          <h2 className="section-title">Не забудьте</h2>
          <ul className="rows">
            {upcoming.map(({ item, pet, date }) => (
              <li key={item.id} className="row">
                <PetPhoto pet={pet} size={56} radius={16} />
                <span className="row-body">
                  <strong>
                    {pet.name}: {item.name}
                  </strong>
                  <span className={daysBetween(today, dayKey(date)) <= 7 ? 'small soon' : 'small muted'}>
                    {inDays(date)} · {longDate(date)}
                  </span>
                </span>
              </li>
            ))}
            <li className="row">
              <span className="pet-photo" style={{ width: 56, height: 56, borderRadius: 16 }}>
                <img src={bellLarge} alt="" />
              </span>
              <span className="row-body">
                <strong>Нагадування</strong>
                <span className="small muted">автоматичне надсилання з’явиться згодом</span>
              </span>
            </li>
          </ul>
        </section>
      </div>
    </div>
  )
}
