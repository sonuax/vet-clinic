import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/clinic'
import check from '../../assets/confirm-check.svg'
import missed from '../../assets/dose-alert.svg'
import alert from '../../assets/health-alert.svg'
import chevron from '../../assets/row-chevron.svg'
import done from '../../assets/slot-done.svg'
import now_ from '../../assets/slot-now.svg'
import { RecordForm } from '../../components/vet/RecordForm'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { addDays, age, dayKey, dayLabel, fromKey, isSunday, longDate, monday, number, plural, timeLabel, weekdayLabel } from '../owner/schedule'

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  appointments: api.Appointment[]
  procedures: api.Procedure[]
}

const weekday = new Intl.DateTimeFormat('uk-UA', { weekday: 'long', timeZone: 'Europe/Kyiv' })
/** пікселів на хвилину в часовій сітці */
const SCALE = 1.2
const minutes = (date: Date) => {
  const [hours, rest] = timeLabel(date).split(':').map(Number)
  return hours * 60 + rest
}

/** Колір смужки за типом послуги, як у легенді макета */
const kindOf = (service: string) => (/вакцин/i.test(service) ? 'vaccine' : /огляд|прийом/i.test(service) ? 'exam' : 'care')

/** «Розклад» лікаря за макетом «04». */
export default function VetDashboard() {
  const userId = useAuth().user?.id
  const today = dayKey(new Date())
  const [day, setDay] = useState(today)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [now, setNow] = useState(() => new Date())
  const [selected, setSelected] = useState<number | null>(null)
  const [finishing, setFinishing] = useState<api.Appointment | null>(null)

  const load = useCallback(() => {
    Promise.all([api.fetchPets(), api.fetchServices(), api.fetchAppointments(), api.fetchProcedures(dayKey(new Date()))])
      .then(([pets, services, appointments, procedures]) => setData({ pets, services, appointments, procedures }))
      .catch((err) => setError(err.message))
  }, [])

  useEffect(() => {
    load()
    // «зараз на прийомі» має змінюватися без перезавантаження сторінки
    const timer = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(timer)
  }, [load])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const mine = data.appointments.filter((item) => item.vet_id === userId && item.status !== 'CANCELLED')
  const shown = mine.filter((item) => dayKey(new Date(item.starts_at)) === day)
  const todays = mine.filter((item) => dayKey(new Date(item.starts_at)) === today && item.status === 'SCHEDULED')
  const isNow = (item: api.Appointment) =>
    item.status === 'SCHEDULED' && new Date(item.starts_at) <= now && now < new Date(item.ends_at)
  const current = todays.find(isNow)
  const next = todays.find((item) => new Date(item.starts_at) > now)
  // обраний у сітці прийом показується в панелі замість поточного
  const active = shown.find((item) => item.id === selected) ?? current
  const petOf = (item: api.Appointment) => data.pets.find((pet) => pet.id === item.pet_id)
  const serviceOf = (item: api.Appointment) => data.services.find((service) => service.id === item.service_id)?.name ?? 'Прийом'
  const pet = active && petOf(active)
  const days = Array.from({ length: 6 }, (_, index) => addDays(monday(day), index))
  const open = Math.min(9, ...shown.map((item) => Math.floor(minutes(new Date(item.starts_at)) / 60)))
  const close = Math.max(18, ...shown.map((item) => Math.ceil(minutes(new Date(item.ends_at)) / 60)))
  const hours = Array.from({ length: close - open + 1 }, (_, index) => open + index)
  const procedures = data.procedures.filter((item) => item.status === 'PLANNED').length
  const started = active && new Date(active.starts_at) <= now

  function choose(next_: string) {
    setDay(next_)
    setSelected(null)
  }

  async function noShow(id: number, undo = false) {
    setSaving(true)
    setError('')
    try {
      await (undo ? api.undoNoShow(id) : api.markNoShow(id))
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося змінити позначку')
    } finally {
      setSaving(false)
    }
  }

  const status = (item: api.Appointment) => {
    if (item.status === 'COMPLETED') return <span className="slot-mark" title="завершено"><img src={done} alt="завершено" /></span>
    if (item.status === 'NO_SHOW') return <span className="slot-mark missed" title="не з’явилися"><img src={missed} alt="не з’явилися" /></span>
    if (isNow(item)) return <span className="slot-mark now" title="зараз"><img src={now_} alt="зараз" /></span>
    return null
  }

  return (
    <div className="split vet-day">
      <div className="column">
        <div className="page-head">
          <h1 className="display booking-title">
            {weekday.format(fromKey(day))}, {longDate(fromKey(day))}
          </h1>
          <div className="week-picker">
            <button className="round" aria-label="Попередній тиждень" onClick={() => choose(addDays(day, -7))}>‹</button>
            {days.map((item) => (
              <button key={item} className="day-pill" aria-pressed={item === day} onClick={() => choose(item)}>
                {weekdayLabel(fromKey(item))} {dayLabel(fromKey(item))}
              </button>
            ))}
            <button className="round" aria-label="Наступний тиждень" onClick={() => choose(addDays(day, 7))}>›</button>
          </div>
        </div>
        <p className="kinds small muted">
          <span>{shown.length} {plural(shown.length, 'прийом', 'прийоми', 'прийомів')}</span>
          <span className="kind exam">огляд</span>
          <span className="kind care">процедура</span>
          <span className="kind vaccine">вакцинація</span>
        </p>
        {shown.length === 0 && <p className="muted">{isSunday(day) ? 'Вихідний.' : 'На цей день записів немає.'}</p>}
        <div className="timeline" style={{ height: (close - open) * 60 * SCALE + 18 }}>
          {hours.map((hour) => (
            <div key={hour} className="hour small muted" style={{ top: (hour - open) * 60 * SCALE }}>
              {String(hour).padStart(2, '0')}:00
            </div>
          ))}
          <ul>
            {shown.map((item) => {
              const start = new Date(item.starts_at)
              const length = minutes(new Date(item.ends_at)) - minutes(start)
              return (
                <li key={item.id} style={{ top: (minutes(start) - open * 60) * SCALE, height: Math.max(20, length * SCALE - 2) }}>
                  <button
                    className={`event ${kindOf(serviceOf(item))}${isNow(item) ? ' current' : ''}`}
                    aria-pressed={item.id === active?.id}
                    onClick={() => setSelected(item.id)}
                  >
                    <span className="event-time">{timeLabel(start)}</span>
                    <strong>{petOf(item)?.name}</strong>
                    <span className="event-text muted">{serviceOf(item)} · {petOf(item)?.owner.full_name}</span>
                    {status(item)}
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
        <p className="kinds small muted">
          <span><span className="slot-mark"><img src={done} alt="" /></span> завершено</span>
          <span><span className="slot-mark now"><img src={now_} alt="" /></span> зараз</span>
          <span><span className="slot-mark missed"><img src={missed} alt="" /></span> неявка</span>
        </p>
      </div>

      <aside className="column">
        {error && <p className="small error" role="alert">{error}</p>}
        <section className="now-panel" aria-label="Зараз на прийомі">
          <div className="drawer-head">
            <h2 className="block-title">{!active || active === current ? 'Зараз на прийомі' : 'Обраний прийом'}</h2>
            {active && <span className="allergy-pill">{timeLabel(new Date(active.starts_at))}</span>}
          </div>
          {active && pet ? (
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
              {active.reason && <p className="small"><strong>Скарга:</strong> {active.reason}</p>}
              <div className="form-actions">
                <Link className="btn btn-secondary" to={`/vet/records/${pet.id}`}>Медкартка</Link>
                {active.status === 'SCHEDULED' && started && (
                  <button className="btn btn-primary" onClick={() => setFinishing(active)}>
                    <img src={check} alt="" />
                    Завершити
                  </button>
                )}
              </div>
              {active.status === 'SCHEDULED' && started && (
                <button className="text-button danger" disabled={saving} onClick={() => noShow(active.id)}>
                  Не з’явилися (неявка)
                </button>
              )}
              {active.status === 'NO_SHOW' && (
                <p className="small">
                  <strong>Відмічено неявку.</strong>{' '}
                  {dayKey(new Date(active.starts_at)) >= today ? (
                    <button className="text-button" disabled={saving} onClick={() => noShow(active.id, true)}>
                      Повернути в розклад
                    </button>
                  ) : (
                    <span className="muted">День прийому минув, зміна неможлива.</span>
                  )}
                </p>
              )}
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
        {procedures > 0 && (
          <Link className="today-link small" to="/vet/plans">
            <strong>Сьогодні {procedures} {plural(procedures, 'процедура', 'процедури', 'процедур')} за планами лікування</strong>
            <img src={chevron} alt="" />
          </Link>
        )}
      </aside>
      {finishing && petOf(finishing) && (
        <RecordForm pet={petOf(finishing)!} appointment={finishing} onClose={() => setFinishing(null)} onSaved={load} />
      )}
    </div>
  )
}
