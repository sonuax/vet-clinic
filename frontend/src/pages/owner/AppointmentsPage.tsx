import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import * as api from '../../api/clinic'
import clock from '../../assets/meta-clock.svg?raw'
import stethoscope from '../../assets/meta-steth.svg'
import bell from '../../assets/panel-bell.svg'
import plus from '../../assets/plus.svg'
import chevron from '../../assets/row-chevron.svg'
import summaryVet from '../../assets/summary-service.svg'
import { SidePanel } from '../../components/SidePanel'
import { isCourse } from '../../components/courses/FinishedCourses'
import { PetSwitch } from '../../components/owner/PetSwitch'
import * as remindersApi from '../../api/reminders'
import { visitReminderText } from '../../components/reminders/summary'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import { dayLabel, inDays, joinFilled, longDate, monthLabel, price, timeLabel, visitStatus, bookAgainUrl, existingBooking, weekdayLabel } from './schedule'
import { Icon } from '../../components/Icon'
import { recordFields, visitBrief } from './visitRecord'

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  vets: api.Vet[]
  appointments: api.Appointment[]
  records: api.MedicalRecord[]
  plans: api.TreatmentPlan[]
}

const message = (err: unknown) => (err instanceof Error ? err.message : 'Сталася помилка')

export default function AppointmentsPage() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [tab, setTab] = useState<'upcoming' | 'past'>('upcoming')
  const [asking, setAsking] = useState<number | null>(null)
  const [opened, setOpened] = useState<number | null>(null)
  // «Показати для»: null — усі тварини
  const [selected, setSelected] = useState<number | null>(null)
  const created = (useLocation().state as { message?: string } | null)?.message

  useEffect(() => {
    Promise.all([api.fetchPets(), api.fetchServices(), api.fetchVetNames(), api.fetchAppointments(), api.fetchRecords(), api.fetchPlans()])
      .then(([pets, services, vets, appointments, records, plans]) => setData({ pets, services, vets, appointments, records, plans }))
      .catch((err) => setError(message(err)))
  }, [])

  const reload = useCallback(async () => {
    const appointments = await api.fetchAppointments()
    setData((current) => current && { ...current, appointments })
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>

  const now = new Date()
  const isUpcoming = (item: api.Appointment) => item.status === 'SCHEDULED' && new Date(item.starts_at) > now
  const shown = data.appointments.filter((item) => selected === null || item.pet_id === selected)
  const upcoming = shown.filter(isUpcoming)
  const past = shown.filter((item) => !isUpcoming(item)).reverse()
  const petOf = (item: api.Appointment) => data.pets.find((pet) => pet.id === item.pet_id)!
  // неактивні послуги власник не отримує, тому назва й ціна можуть бути невідомі
  const serviceOf = (item: api.Appointment) => data.services.find((service) => service.id === item.service_id)
  const vetName = (id: number) => {
    const vet = data.vets.find((entry) => entry.id === id)
    return vet ? joinFilled([vet.full_name, vet.specialization], ', ') : 'Лікар'
  }
  const next = data.appointments.find(isUpcoming)
  // «Курс лікування» веде на сторінку тварини, де курс видно: активний або завершений, не скасований
  const courseOf = (record: api.MedicalRecord) =>
    data.plans.find((plan) => plan.medical_record_id === record.id && plan.status !== 'CANCELLED' && isCourse(plan))

  async function cancel(id: number) {
    setAsking(null)
    setActionError('')
    try {
      await api.cancelAppointment(id)
    } catch (err) {
      setActionError(message(err))
    }
    await reload().catch((err) => setActionError(message(err)))
  }

  const dateBox = (date: Date, future: boolean) => (
    <span className={future ? 'date-chip' : 'date-chip past-date'}>
      <span className="display">{dayLabel(date)}</span>
      {monthLabel(date)}
      {future && ` · ${weekdayLabel(date)}`}
    </span>
  )

  const upcomingRow = (item: api.Appointment) => {
    const start = new Date(item.starts_at)
    const pet = petOf(item)
    const service = serviceOf(item)
    return (
      <li key={item.id} className="row visit">
        {dateBox(start, true)}
        <PetPhoto pet={pet} size={48} />
        <span className="row-body">
          <strong>{service?.name ?? 'Прийом'}</strong>
          <span className="meta small muted">
            <span>{pet.name}</span>
            <span><img src={stethoscope} alt="" />{vetName(item.vet_id)}</span>
            <span><Icon svg={clock} />{timeLabel(start)} – {timeLabel(new Date(item.ends_at))}</span>
          </span>
        </span>
        <span className="visit-side">
          {service && <strong className="visit-price">{price(service.price)}</strong>}
          <span className="status-tag">Заплановано</span>
          {asking === item.id ? (
            <span className="confirm">
              <button className="btn btn-accent" onClick={() => cancel(item.id)}>Так, скасувати</button>
              <button className="btn btn-secondary" onClick={() => setAsking(null)}>Ні</button>
            </span>
          ) : (
            <button className="text-button danger" onClick={() => setAsking(item.id)}>Скасувати</button>
          )}
        </span>
      </li>
    )
  }

  const pastRow = (item: api.Appointment) => {
    const start = new Date(item.starts_at)
    const pet = petOf(item)
    const record = data.records.find((entry) => entry.appointment_id === item.id)
    const course = record && courseOf(record)
    const fields = record ? recordFields(record, item.reason) : []
    return (
      <li key={item.id}>
        <div className="row">
          {dateBox(start, false)}
          <PetPhoto pet={pet} size={40} />
          <span className="row-body">
            <span className="small muted">
              {serviceOf(item)?.name ?? 'Прийом'} · {pet.name} · {vetName(item.vet_id)}
            </span>
            <span className="visit-result">{record ? visitBrief(record) : visitStatus(item)}</span>
          </span>
          {item.status === 'CANCELLED_BY_CLINIC' && (
            <span className="past-actions">
              {existingBooking(data.appointments, item.pet_id, item.service_id) ? (
                <span className="small muted">Ви вже записалися</span>
              ) : (
                <Link className="text-button" to={bookAgainUrl(item.pet_id, item.service_id)}>Обрати інший час</Link>
              )}
            </span>
          )}
          {record && (
            <span className="past-actions">
              <a
                className="text-button"
                href={`/owner/visits/${record.id}/print`}
                target="_blank"
                aria-label={`Виписка (PDF): ${pet.name}, ${longDate(start)}`}
              >
                Виписка (PDF)
              </a>
              <button
                className="text-button link"
                aria-expanded={opened === item.id}
                aria-controls={`record-${record.id}`}
                onClick={() => setOpened(opened === item.id ? null : item.id)}
              >
                {record.record_type === 'EXAM' ? 'Висновок' : 'Деталі'}
                <img src={chevron} alt="" />
              </button>
            </span>
          )}
        </div>
        {record && opened === item.id && (
          <div className="conclusion small" id={`record-${record.id}`}>
            {fields.length > 0 ? (
              <dl className="record-fields">
                {fields.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="muted">Лікар не додав подробиць.</p>
            )}
            {course && (
              <p className="record-course">
                <Link className="text-button" to={`/owner/pets/${pet.id}#course-${course.id}`}>Курс лікування</Link>
                <span className="muted"> · {course.title}</span>
              </p>
            )}
          </div>
        )}
      </li>
    )
  }

  return (
    <div className="split visits-page">
      <div className="column">
        <div className="page-head">
          <h1 className="display page-title">Мої записи</h1>
          <Link className="btn btn-accent" to="/owner/appointments/new">
            <img src={plus} alt="" />
            Записатися
          </Link>
        </div>
        {created && <p className="notice small" role="status">{created}</p>}
        {data.pets.length > 1 && <PetSwitch pets={data.pets} selected={selected} onSelect={setSelected} />}
        {actionError && <p className="error" role="alert">{actionError}</p>}
        <div className="segmented tabs-switch">
          <button aria-pressed={tab === 'upcoming'} onClick={() => setTab('upcoming')}>Майбутні · {upcoming.length}</button>
          <button aria-pressed={tab === 'past'} onClick={() => setTab('past')}>Минулі · {past.length}</button>
        </div>

        {tab === 'upcoming' && (
          <section className="upcoming">
            {upcoming.length === 0 && <p className="muted">Запланованих прийомів немає.</p>}
            <ul className="lined">{upcoming.map(upcomingRow)}</ul>
          </section>
        )}
        {(tab === 'past' || past.length > 0) && (
          <section className="past">
            {tab === 'upcoming' && <h2 className="block-title">Минулі</h2>}
            {past.length === 0 && <p className="muted">Поки порожньо.</p>}
            <ul className="past-list">{(tab === 'past' ? past : past.slice(0, 2)).map(pastRow)}</ul>
          </section>
        )}
      </div>

      <SidePanel className="summary next-visit">
        <strong className="panel-label">Наступний візит</strong>
        {next ? (
          <>
            <p className="display">{inDays(new Date(next.starts_at))}</p>
            <div className="summary-pet">
              <PetPhoto pet={petOf(next)} size={56} radius={16} />
              <span className="row-body">
                <strong>{serviceOf(next)?.name ?? 'Прийом'}</strong>
                {/* частини рядка не розриваються всередині: «Луна ·», «пн, 28 грудня ·», «17:15» */}
                <span className="small muted">
                  <span>{petOf(next).name} ·</span> <span>{weekdayLabel(new Date(next.starts_at))}, {longDate(new Date(next.starts_at))} ·</span>{' '}
                  <span>{timeLabel(new Date(next.starts_at))}</span>
                </span>
              </span>
            </div>
            <div className="summary-line">
              <span><img src={summaryVet} alt="" /></span>
              <div>
                <small>Лікар</small>
                <strong>{vetName(next.vet_id)}</strong>
              </div>
            </div>
            <VisitReminders appointment={next} />
          </>
        ) : (
          <p>Запланованих візитів немає.</p>
        )}
      </SidePanel>
    </div>
  )
}

/** «Наступний візит»: коли прийдуть нагадування саме про цей прийом або що їх уже надіслано. */
function VisitReminders({ appointment }: { appointment: api.Appointment }) {
  const [items, setItems] = useState<remindersApi.Reminder[] | null>(null)
  useEffect(() => {
    let current = true
    setItems(null)
    remindersApi.fetchAppointmentReminders(appointment.id).then((result) => current && setItems(result)).catch(() => current && setItems([]))
    return () => {
      current = false
    }
  }, [appointment.id, appointment.starts_at])
  const text = items && visitReminderText(items, new Date(appointment.starts_at))
  if (!text) return null
  return (
    <p className="summary-note small">
      <img src={bell} alt="" />
      {text}
    </p>
  )
}
