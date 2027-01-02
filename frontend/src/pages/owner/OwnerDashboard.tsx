import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import bellLarge from '../../assets/bell-large.svg'
import buttonPaw from '../../assets/button-paw.svg'
import chevron from '../../assets/chevron.svg'
import plus from '../../assets/plus.svg'
import * as clinicApi from '../../api/clinic'
import { DoseRow } from '../../components/owner/DoseRow'
import { stayText } from '../../components/hospital'
import { UnmarkedBanner } from '../../components/owner/UnmarkedBanner'
import { PetSwitch } from '../../components/owner/PetSwitch'
import { useGreeting } from '../../components/useGreeting'
import { useAuth } from '../../context/AuthContext'
import * as remindersApi from '../../api/reminders'
import { channelList, externalChannels, nearestReminder } from '../../components/reminders/summary'
import '../../styles/owner.css'
import { PetPhoto } from './PetPhoto'
import { dayKey, dayLabel, daysBetween, longDate, monthLabel, plural, timeLabel } from './schedule'
import { useMarkDone } from './useMarkDone'
import { useOwnerData, type OwnerData } from './useOwnerData'

export default function OwnerDashboard() {
  const { data, error } = useOwnerData()
  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>
  return <Home data={data} />
}

function Home({ data }: { data: OwnerData }) {
  const { user } = useAuth()
  const greeting = useGreeting(user?.full_name)
  const [selected, setSelected] = useState<number | null>(null)
  const { procedures, saving, markError, complete } = useMarkDone(data.procedures)
  // банер зникає, щойно дози відмічено: оновлюємо після кожної відмітки на головній
  const [unmarked, setUnmarked] = useState<clinicApi.UnmarkedAlert[]>([])
  const marks = procedures.filter((dose) => dose.status !== 'PLANNED').length
  useEffect(() => {
    clinicApi.fetchUnmarkedAlerts().then(setUnmarked).catch(() => setUnmarked([]))
  }, [marks])
  const now = new Date()
  const today = dayKey(now)

  const petById = new Map(data.pets.map((pet) => [pet.id, pet]))
  const visible = (petId: number) => petById.has(petId) && (selected === null || petId === selected)
  const plans = data.plans.filter((plan) => visible(plan.pet_id))
  const prescriptions = plans.flatMap((plan) =>
    plan.prescriptions.map((item) => ({ item, plan, pet: petById.get(plan.pet_id)! })),
  )

  // процедури «у стаціонарі» виконує й відмічає лікар: власнику на головній їх не показуємо
  const doses = procedures.filter((dose) => visible(dose.pet_id) && !clinicApi.inHospital(dose))
  const planned = doses.filter((dose) => dose.status === 'PLANNED')
  const next = planned.find((dose) => new Date(dose.scheduled_at) >= now)
  // прострочені теж ще треба виконати
  const remaining = planned.length

  const upcoming = prescriptions
    .filter((entry) => !clinicApi.inHospital(entry.item))
    .map((entry) => ({ ...entry, date: new Date(entry.item.first_dose_at) }))
    .filter((entry) => dayKey(entry.date) > today)
    .sort((a, b) => a.date.getTime() - b.date.getTime())
    .slice(0, 3)

  // замість процедур — один пункт на кожен активний стаціонар
  const stays = plans.flatMap((plan) =>
    plan.hospital_stay?.status === 'ACTIVE' ? [{ stay: plan.hospital_stay, pet: petById.get(plan.pet_id)! }] : [],
  )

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
          <h1 className="display page-title" style={greeting ? undefined : { visibility: 'hidden' }}>
            {greeting ?? 'Привіт!'}
          </h1>
          <p className="home-summary muted">{data.pets.length ? summary : 'Додайте першу тварину, щоб записатися на прийом.'}</p>
          <div className="home-actions">
            <Link className="btn btn-accent" to="/owner/appointments/new">
              <img src={plus} alt="" />
              Записатися на прийом
            </Link>
            <Link className="btn btn-secondary" to="/owner/pets">
              <img src={buttonPaw} alt="" />
              Мої тварини
            </Link>
          </div>
        </div>

        {data.pets.length > 0 && <PetSwitch pets={data.pets} selected={selected} onSelect={setSelected} />}
      </div>

      <UnmarkedBanner alerts={unmarked.filter((alert) => visible(alert.pet_id))} />

      <div className="home-columns">
        <section className="appear">
          <h2 className="section-title">Сьогодні</h2>
          {doses.length === 0 && <p className="muted">Призначень на сьогодні немає.</p>}
          {markError && <p className="small error" role="alert">{markError}</p>}
          <ul className="rows">
            {doses.map((dose) => (
              <DoseRow
                key={dose.id}
                dose={dose}
                isNext={dose === next}
                petName={selected === null ? petById.get(dose.pet_id)?.name : undefined}
                saving={saving.includes(dose.id)}
                onDone={complete}
              />
            ))}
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
            {stays.map(({ stay, pet }) => (
              <li key={`stay-${stay.id}`}>
                <Link className="row tap" to={`/owner/pets/${pet.id}#hospital`}>
                  <PetPhoto pet={pet} size={56} radius={16} />
                  <span className="row-body">
                    <strong>{pet.name}: стаціонар</strong>
                    <span className="small soon">{stayText(stay)}</span>
                  </span>
                  <img className="chev" src={chevron} alt="" />
                </Link>
              </li>
            ))}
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
            <li>
              <ReminderCard petId={selected} />
            </li>
          </ul>
        </section>
      </div>
    </div>
  )
}

/** Картка «Нагадування»: найближче заплановане для вибраної тварини (або всіх) і канали; веде на сторінку «Нагадування». */
function ReminderCard({ petId }: { petId: number | null }) {
  const { user } = useAuth()
  const [items, setItems] = useState<remindersApi.Reminder[] | null>(null)
  const [server, setServer] = useState<{ email: boolean; telegram: boolean } | null>(null)
  useEffect(() => {
    remindersApi.fetchChannels().then(setServer).catch(() => setServer({ email: false, telegram: false }))
  }, [])
  useEffect(() => {
    let current = true
    remindersApi.fetchNearest(petId).then((result) => current && setItems(result)).catch(() => current && setItems([]))
    return () => {
      current = false
    }
  }, [petId])
  const nearest = items && nearestReminder(items)
  const external = user && server ? externalChannels(user, server) : null
  const connect = external?.length === 0 ? 'Підключіть Telegram або Email' : null
  let lines: string[] = []
  if (nearest) lines = [nearest.title, nearest.channels + (connect ? ` · ${connect}` : '')]
  else if (items && external) lines = [connect ?? `Нових нагадувань немає · надсилаємо в ${channelList(external)}`]
  return (
    <Link className="row tap reminder-card" to="/owner/reminders">
      <span className="pet-photo" style={{ width: 56, height: 56, borderRadius: 16 }}>
        <img src={bellLarge} alt="" />
      </span>
      <span className="row-body">
        <strong>Нагадування</strong>
        {lines.map((line, index) => (
          <span key={index} className={index === 0 && nearest ? 'small' : 'small muted'}>{line}</span>
        ))}
      </span>
      <img className="chev" src={chevron} alt="" />
    </Link>
  )
}
