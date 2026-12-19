import { useState } from 'react'
import { Link } from 'react-router-dom'
import bellLarge from '../../assets/bell-large.svg'
import buttonPaw from '../../assets/button-paw.svg'
import chevron from '../../assets/chevron.svg'
import plus from '../../assets/plus.svg'
import { DoseRow } from '../../components/owner/DoseRow'
import { PetSwitch } from '../../components/owner/PetSwitch'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import { PetPhoto } from './PetPhoto'
import { dayKey, dayLabel, daysBetween, longDate, monthLabel, plural, timeLabel } from './schedule'
import { useMarkDone } from './useMarkDone'
import { useOwnerData, type OwnerData } from './useOwnerData'

/** Кличний відмінок для поширених закінчень імен; інші імена лишаються як є. */
function vocative(name: string) {
  const endings: [RegExp, string][] = [[/ія$/, 'іє'], [/я$/, 'ю'], [/а$/, 'о'], [/[йь]$/, 'ю'], [/ко$/, 'ку'], [/ро$/, 'ре']]
  const rule = endings.find(([ending]) => ending.test(name))
  return rule ? name.replace(...rule) : name
}

export default function OwnerDashboard() {
  const { data, error } = useOwnerData()
  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>
  return <Home data={data} />
}

function Home({ data }: { data: OwnerData }) {
  const { user } = useAuth()
  const [selected, setSelected] = useState<number | null>(null)
  const { procedures, saving, markError, complete } = useMarkDone(data.procedures)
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
          <h1 className="display page-title">Привіт, {vocative(user?.full_name.trim().split(/\s+/)[0] ?? '')}!</h1>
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
