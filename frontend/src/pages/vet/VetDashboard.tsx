import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/clinic'
import alert from '../../assets/health-alert.svg'
import check from '../../assets/confirm-check.svg'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from '../owner/PetPhoto'
import { addDays, age, dayKey, dayLabel, fromKey, isSunday, longDate, monday, number, plural, timeLabel, weekdayLabel } from '../owner/schedule'

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  appointments: api.Appointment[]
}

const weekday = new Intl.DateTimeFormat('uk-UA', { weekday: 'long', timeZone: 'Europe/Kyiv' })

/** «Розклад» лікаря за макетом «04». */
export default function VetDashboard() {
  const userId = useAuth().user?.id
  const today = dayKey(new Date())
  const [day, setDay] = useState(today)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    Promise.all([api.fetchPets(), api.fetchServices(), api.fetchAppointments()])
      .then(([pets, services, appointments]) => setData({ pets, services, appointments }))
      .catch((err) => setError(err.message))
    // «зараз на прийомі» має змінюватися без перезавантаження сторінки
    const timer = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(timer)
  }, [])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const mine = data.appointments.filter((item) => item.vet_id === userId && item.status !== 'CANCELLED')
  const shown = mine.filter((item) => dayKey(new Date(item.starts_at)) === day)
  const todays = mine.filter((item) => dayKey(new Date(item.starts_at)) === today && item.status === 'SCHEDULED')
  const current = todays.find((item) => new Date(item.starts_at) <= now && now < new Date(item.ends_at))
  const next = todays.find((item) => new Date(item.starts_at) > now)
  const petOf = (item: api.Appointment) => data.pets.find((pet) => pet.id === item.pet_id)
  const serviceOf = (item: api.Appointment) => data.services.find((service) => service.id === item.service_id)?.name ?? 'Прийом'
  const pet = current && petOf(current)
  const days = Array.from({ length: 6 }, (_, index) => addDays(monday(day), index))

  async function finish(id: number) {
    setSaving(true)
    setError('')
    try {
      const updated = await api.completeAppointment(id)
      setData((value) => value && { ...value, appointments: value.appointments.map((item) => (item.id === id ? updated : item)) })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося завершити прийом')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="split vet-day">
      <div className="column">
        <div className="page-head">
          <h1 className="display booking-title">
            {weekday.format(fromKey(day))}, {longDate(fromKey(day))}
          </h1>
          <div className="week-picker">
            <button className="round" aria-label="Попередній тиждень" onClick={() => setDay(addDays(day, -7))}>‹</button>
            {days.map((item) => (
              <button key={item} className="day-pill" aria-pressed={item === day} onClick={() => setDay(item)}>
                {weekdayLabel(fromKey(item))} {dayLabel(fromKey(item))}
              </button>
            ))}
            <button className="round" aria-label="Наступний тиждень" onClick={() => setDay(addDays(day, 7))}>›</button>
          </div>
        </div>
        <p className="small muted">
          {shown.length} {plural(shown.length, 'прийом', 'прийоми', 'прийомів')}
        </p>
        {shown.length === 0 && <p className="muted">{isSunday(day) ? 'Вихідний.' : 'На цей день записів немає.'}</p>}
        <ul className="day-list">
          {shown.map((item) => (
            <li key={item.id} className={item === current ? 'current' : ''}>
              <span className="small muted">{timeLabel(new Date(item.starts_at))}</span>
              <Link to={`/vet/records/${item.pet_id}`}>
                <strong>{petOf(item)?.name}</strong>
                <span className="small muted">
                  {serviceOf(item)} · {petOf(item)?.owner.full_name}
                </span>
                {item.reason && <span className="small">Скарга: {item.reason}</span>}
              </Link>
              <span className="small">
                {item === current ? 'зараз' : item.status === 'COMPLETED' ? '✓ завершено' : item.status === 'NO_SHOW' ? 'не з’явились' : ''}
              </span>
            </li>
          ))}
        </ul>
      </div>

      <aside className="column">
        {error && <p className="small error" role="alert">{error}</p>}
        <section className="now-panel" aria-label="Зараз на прийомі">
          <div className="drawer-head">
            <h2 className="block-title">Зараз на прийомі</h2>
            {current && <span className="allergy-pill">{timeLabel(new Date(current.starts_at))}</span>}
          </div>
          {current && pet ? (
            <>
              <PetPhoto pet={pet} size={180} radius={20} />
              <h3 className="display now-name">{pet.name}</h3>
              <p className="small">
                {[pet.species, pet.birth_date && age(pet.birth_date), pet.weight_kg && `${number(pet.weight_kg)} кг`, `власник: ${pet.owner.full_name}`]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
              {pet.allergies.length > 0 && (
                <p className="pet-state urgent">
                  <img src={alert} alt="" />
                  Алергія: {pet.allergies.join(', ')}
                </p>
              )}
              {pet.chronic_conditions && <p className="small"><strong>Хронічні:</strong> {pet.chronic_conditions}</p>}
              {pet.notes && <p className="small"><strong>Особливості:</strong> {pet.notes}</p>}
              {current.reason && <p className="small"><strong>Скарга:</strong> {current.reason}</p>}
              <div className="form-actions">
                <Link className="btn btn-secondary" to={`/vet/records/${pet.id}`}>Медкартка</Link>
                <button className="btn btn-primary" disabled={saving} onClick={() => finish(current.id)}>
                  <img src={check} alt="" />
                  Завершити
                </button>
              </div>
            </>
          ) : (
            <p>Зараз прийому немає.</p>
          )}
        </section>
        {next && (
          <p>
            <span className="small muted">Далі</span>
            <br />
            <strong>{timeLabel(new Date(next.starts_at))}</strong> {petOf(next)?.name} · {serviceOf(next)}
          </p>
        )}
      </aside>
    </div>
  )
}
