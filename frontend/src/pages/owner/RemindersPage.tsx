import { useEffect, useState } from 'react'
import * as api from '../../api/clinic'
import bell from '../../assets/ch-bell.svg'
import mail from '../../assets/ch-mail.svg'
import hintSend from '../../assets/hint-send.svg'
import legendBell from '../../assets/legend-bell.svg'
import legendMail from '../../assets/legend-mail.svg'
import legendSend from '../../assets/legend-send.svg'
import clock from '../../assets/meta-clock.svg'
import calendarIcon from '../../assets/rem-calendar.svg'
import pillIcon from '../../assets/rem-pill.svg'
import syringe from '../../assets/rem-syringe.svg'
import setMail from '../../assets/set-mail.svg'
import setSend from '../../assets/set-send.svg'
import summaryBell from '../../assets/summary-bell.svg'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import { addDays, dayKey, shortDate, timeLabel } from './schedule'

const DAY = 24 * 3_600_000
const DEFAULTS = { email: true, day: true, hours: true, dose: true, vaccine: true }
type Settings = typeof DEFAULTS
const TIMING: [keyof Settings, string][] = [
  ['day', 'Прийом: за 24 год'],
  ['hours', 'Прийом: за 2 год'],
  ['dose', 'Ліки й процедури: за 15 хв'],
  ['vaccine', 'Щеплення: за 1 день'],
]

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  vets: api.Vet[]
  plans: api.TreatmentPlan[]
  appointments: api.Appointment[]
  procedures: api.Procedure[]
}

interface Reminder {
  key: string
  at: Date
  petId: number
  icon: string
  title: string
  text: string
}

/** Поки лише інтерфейс: перелік рахується тут, нічого не надсилається. */
function upcomingReminders(data: Data, settings: Settings): Reminder[] {
  const now = Date.now()
  const result: Reminder[] = []
  const petName = (id: number) => data.pets.find((pet) => pet.id === id)?.name ?? ''
  const vaccines = new Set(
    data.plans.flatMap((plan) => plan.prescriptions.filter((item) => item.kind === 'VACCINATION').map((item) => item.id)),
  )
  const add = (key: string, when: number, before: number, rest: Omit<Reminder, 'key' | 'at'>) => {
    const at = when - before
    if (at > now && at < now + 7 * DAY) result.push({ key, at: new Date(at), ...rest })
  }

  for (const item of data.appointments) {
    const start = new Date(item.starts_at)
    const service = data.services.find((entry) => entry.id === item.service_id)?.name ?? 'прийом'
    const vet = data.vets.find((entry) => entry.id === item.vet_id)?.full_name
    const info = {
      petId: item.pet_id,
      icon: calendarIcon,
      title: `${petName(item.pet_id)}: ${service}`,
      text: [`прийом ${shortDate(start)} о ${timeLabel(start)}`, vet].filter(Boolean).join(' · '),
    }
    if (settings.day) add(`a${item.id}-24`, start.getTime(), DAY, info)
    if (settings.hours) add(`a${item.id}-2`, start.getTime(), DAY / 12, info)
  }
  for (const dose of data.procedures) {
    if (dose.status !== 'PLANNED') continue
    const time = new Date(dose.scheduled_at)
    const isVaccine = dose.prescription_id !== null && vaccines.has(dose.prescription_id)
    if (!settings[isVaccine ? 'vaccine' : 'dose']) continue
    add(`p${dose.id}`, time.getTime(), isVaccine ? DAY : 15 * 60_000, {
      petId: dose.pet_id,
      icon: isVaccine ? syringe : pillIcon,
      title: `${petName(dose.pet_id)}: ${dose.name}${dose.dosage ? ` ${dose.dosage}` : ''}`,
      text: isVaccine
        ? `за 1 день до щеплення ${shortDate(time)} о ${timeLabel(time)}`
        : `за 15 хв до процедури о ${timeLabel(time)}`,
    })
  }
  return result.sort((a, b) => a.at.getTime() - b.at.getTime())
}

export default function RemindersPage() {
  const { user } = useAuth()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<'upcoming' | 'sent'>('upcoming')
  const storageKey = `vet_clinic_reminders_${user?.id}`
  const [settings, setSettings] = useState<Settings>(() => {
    try {
      return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(storageKey) ?? '{}') }
    } catch {
      return DEFAULTS
    }
  })

  useEffect(() => {
    const today = dayKey(new Date())
    Promise.all([
      api.fetchPets(),
      api.fetchServices(),
      api.fetchVets(),
      api.fetchActivePlans(),
      api.fetchUpcomingAppointments(new Date()),
      // щеплення нагадуються за добу, тому на день більше за тиждень
      Promise.all(Array.from({ length: 9 }, (_, index) => api.fetchProcedures(addDays(today, index)))),
    ])
      .then(([pets, services, vets, plans, appointments, days]) =>
        setData({ pets, services, vets, plans, appointments, procedures: days.flat() }),
      )
      .catch((err) => setError(err.message))
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>

  function toggle(key: keyof Settings) {
    const next = { ...settings, [key]: !settings[key] }
    setSettings(next)
    localStorage.setItem(storageKey, JSON.stringify(next))
  }

  const reminders = upcomingReminders(data, settings)
  const today = dayKey(new Date())
  const tomorrow = addDays(today, 1)
  const groups = [
    ['Сьогодні', reminders.filter((item) => dayKey(item.at) === today)],
    ['Завтра', reminders.filter((item) => dayKey(item.at) === tomorrow)],
    ['Далі цього тижня', reminders.filter((item) => dayKey(item.at) > tomorrow)],
  ] as const

  return (
    <div className="split reminders">
      <div className="column">
        <div className="page-head">
          <h1 className="display page-title">Нагадування</h1>
          <div className="segmented tabs-switch">
            <button aria-pressed={tab === 'upcoming'} onClick={() => setTab('upcoming')}>Майбутні</button>
            <button aria-pressed={tab === 'sent'} onClick={() => setTab('sent')}>Надіслані</button>
          </div>
        </div>
        <p className="notice small">
          Надсилання ще не працює: це перелік того, про що система нагадуватиме. Налаштування поки зберігаються лише в цьому браузері.
        </p>
        {tab === 'sent' ? (
          <p className="muted">Поки нічого не надсилалось.</p>
        ) : (
          <>
            {reminders.length === 0 && <p className="muted">Найближчими днями нагадувати нема про що.</p>}
            {groups.map(
              ([label, items]) =>
                items.length > 0 && (
                  <section key={label} className="reminder-group">
                    <h2 className="block-title">{label}</h2>
                    <ul>
                      {items.map((item) => (
                        <li key={item.key} className="row reminder">
                          <PetPhoto pet={data.pets.find((pet) => pet.id === item.petId)!} size={44} />
                          <span className="row-body">
                            <strong><img src={item.icon} alt="" />{item.title}</strong>
                            <span className="small muted">{item.text}</span>
                          </span>
                          <span className="reminder-side">
                            <span className="channels">
                              {settings.email && <span title="Email"><img src={mail} alt="Email" /></span>}
                              <span title="На сайті"><img src={bell} alt="На сайті" /></span>
                            </span>
                            <span className="send-time small muted">
                              <img src={clock} alt="" />
                              {dayKey(item.at) > tomorrow && `${shortDate(item.at)} · `}
                              {timeLabel(item.at)}
                            </span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                ),
            )}
            <p className="legend small muted">
              <span><img src={legendSend} alt="" /> Telegram</span>
              <span><img src={legendMail} alt="" /> Email</span>
              <span><img src={legendBell} alt="" /> на сайті</span>
            </p>
          </>
        )}
      </div>

      <aside className="summary channels-panel">
        <h2>Куди надсилати</h2>
        <Channel icon={setSend} title="Telegram" note="не підключено" on={false} />
        <Channel icon={setMail} title="Email" note={user?.email ?? ''} on={settings.email} onToggle={() => toggle('email')} />
        <Channel icon={summaryBell} title="На сайті" note="завжди увімкнено" on />
        <h3>Коли нагадувати</h3>
        {TIMING.map(([key, label]) => (
          <div key={key} className="timing small">
            <span>{label}</span>
            <button role="switch" aria-checked={settings[key]} aria-label={label} className="toggle" onClick={() => toggle(key)} />
          </div>
        ))}
        <span className="topbar-spacer" />
        <div className="telegram-hint small">
          <strong><img src={hintSend} alt="" />Telegram</strong>
          <p>Підключення бота з’явиться разом із надсиланням нагадувань.</p>
        </div>
      </aside>
    </div>
  )
}

function Channel({ icon, title, note, on, onToggle }: { icon: string; title: string; note: string; on: boolean; onToggle?: () => void }) {
  return (
    <div className="summary-line">
      <span><img src={icon} alt="" /></span>
      <div>
        <strong>{title}</strong>
        <small>{note}</small>
      </div>
      {/* без onToggle канал не перемикається: Telegram не підключено, «на сайті» завжди є */}
      <button role="switch" aria-checked={on} aria-label={title} className="toggle" disabled={!onToggle} onClick={onToggle} />
    </div>
  )
}
