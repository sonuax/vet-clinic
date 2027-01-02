import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import planIcon from '../../assets/course-pill.svg'
import clockIcon from '../../assets/meta-clock.svg?raw'
import check from '../../assets/confirm-check.svg'
import missed from '../../assets/dose-alert.svg'
import alert from '../../assets/health-alert.svg'
import chevron from '../../assets/row-chevron.svg'
import done from '../../assets/slot-done.svg'
import now_ from '../../assets/slot-now.svg'
import * as remindersApi from '../../api/reminders'
import { SidePanel } from '../../components/SidePanel'
import { notifyAttentionChanged, useAttentionItems } from '../../components/useAttention'
import { daysText, stayMoment } from '../../components/hospital'
import { HospitalMarks, layoutMarks, MARK_HEIGHT } from '../../components/vet/HospitalMarks'
import { DischargeDialog } from '../../components/vet/HospitalStay'
import { NoPlanButton } from '../../components/vet/NoPlanButton'
import { CancelByClinic } from '../../components/schedule/CancelByClinic'
import { MyAbsence } from '../../components/vet/MyAbsence'
import { RecordForm } from '../../components/vet/RecordForm'
import { useAuth } from '../../context/AuthContext'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import '../../styles/admin.css'
import '../../styles/schedule.css'
import { PetPhoto } from '../owner/PetPhoto'
import { addDays, age, dayKey, dayLabel, fromKey, isSunday, longDate, monday, number, plural, shortDate, timeLabel, weekdayLabel } from '../owner/schedule'
import { Icon } from '../../components/Icon'

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  appointments: api.Appointment[]
  /** тварини зараз у стаціонарі (пацієнти лікаря) */
  stays: api.HospitalStay[]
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

const CHANNEL: Record<remindersApi.ReminderChannel, string> = { IN_APP: 'на сайті', EMAIL: 'на email', TELEGRAM: 'в Telegram' }

/** Стан одного нагадування власнику: «доставлено в Telegram 21.12 о 09:45», «не доставлено», «заплановано…» */
function reminderState(item: remindersApi.Reminder) {
  const when = (iso: string) => `${shortDate(new Date(iso))} о ${timeLabel(new Date(iso))}`
  const channel = CHANNEL[item.channel]
  if (item.status === 'SENT') return `доставлено ${channel} ${when(item.sent_at ?? item.remind_at)}`
  if (item.status === 'FAILED') return `не доставлено ${channel}${item.error ? `: ${item.error}` : ''}`
  if (item.status === 'CANCELLED') return `скасовано (${{ IN_APP: 'сайт', EMAIL: 'email', TELEGRAM: 'Telegram' }[item.channel]})`
  return `заплановано ${channel} на ${when(item.remind_at)}`
}

/** «Не з'явився» доступно через 15 хв після початку: тварина може запізнитися (так само перевіряє бекенд) */
const NO_SHOW_AFTER = 15 * 60_000

/** Підказка в кнопці, що ще недоступна: «доступно з 13:15», для іншого дня з датою */
function waitHint(from: Date, now: Date) {
  if (from <= now) return null
  const time = timeLabel(from)
  return dayKey(from) === dayKey(now) ? `доступно з ${time}` : `доступно з ${shortDate(from)} ${time}`
}

/** Нагадування власнику про прийом: канал, статус, час. */
function AppointmentReminders({ appointmentId }: { appointmentId: number }) {
  const [items, setItems] = useState<remindersApi.Reminder[] | null>(null)
  useEffect(() => {
    let current = true
    setItems(null)
    remindersApi.fetchAppointmentReminders(appointmentId).then((result) => current && setItems(result)).catch(() => current && setItems([]))
    return () => {
      current = false
    }
  }, [appointmentId])
  if (!items) return null
  const shown = items.filter((item) => item.status !== 'CANCELLED')
  return (
    <section aria-label="Нагадування власнику">
      <h3 className="block-title">Нагадування власнику</h3>
      {shown.length === 0 ? (
        <p className="small muted">Нагадувань немає.</p>
      ) : (
        <ul className="lined small">
          {shown.map((item) => (
            <li key={item.id}>
              <strong>{remindersApi.LEAD[item.kind]}</strong> · <span className={item.status === 'FAILED' ? 'error' : undefined}>{reminderState(item)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** «Розклад» лікаря за макетом «04». */
export default function VetDashboard() {
  const userId = useAuth().user?.id
  const today = dayKey(new Date())
  // дзвіночок веде сюди з днем і прийомом: ?day=YYYY-MM-DD&appointment=id
  const [params] = useSearchParams()
  const linkedDay = /^\d{4}-\d{2}-\d{2}$/.test(params.get('day') ?? '') ? params.get('day')! : null
  const [day, setDay] = useState(linkedDay ?? today)
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [now, setNow] = useState(() => new Date())
  const [selected, setSelected] = useState<number | null>(linkedDay ? Number(params.get('appointment')) || null : null)
  const attention = useAttentionItems(true)
  const needPlan = attention.need_plan
  // процедури, які власник (або лікар) не відмітив вчасно
  const unmarked = attention.missed.filter((item) => item.unmarked > 0)
  const [absence, setAbsence] = useState(false)
  const [cancelling, setCancelling] = useState<number | null>(null)
  const [finishing, setFinishing] = useState<api.Appointment | null>(null)
  const [discharging, setDischarging] = useState<api.HospitalStay | null>(null)
  // стаціонари з минулою орієнтовною випискою
  const overdue = attention.overdue_stays
  // процедури «у стаціонарі» пацієнтів на обраний день: окрема доріжка шкали, слотів не займають
  const [marks, setMarks] = useState<api.Procedure[]>([])

  const load = useCallback(() => {
    Promise.all([
      api.fetchPets(),
      api.fetchServices(),
      api.fetchAppointments(),
      api.fetchProcedures(dayKey(new Date())),
      api.fetchHospitalStays().then((page) => page.items).catch(() => []),
    ])
      .then(([pets, services, appointments, procedures, stays]) => setData({ pets, services, appointments, procedures, stays }))
      .catch((err) => setError(err.message))
  }, [])

  useEffect(() => {
    let cancelled = false
    api
      .fetchProcedures(day)
      .then((list) => !cancelled && setMarks(list.filter(api.inHospital)))
      .catch(() => !cancelled && setMarks([]))
    return () => {
      cancelled = true
    }
  }, [day])

  useEffect(() => {
    load()
    // «зараз на прийомі» має змінюватися без перезавантаження сторінки
    const timer = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(timer)
  }, [load])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const mine = data.appointments.filter((item) => item.vet_id === userId && item.status !== 'CANCELLED' && item.status !== 'CANCELLED_BY_CLINIC')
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
  const markTimes = marks.map((item) => minutes(new Date(item.scheduled_at)))
  const open = Math.min(9, ...shown.map((item) => Math.floor(minutes(new Date(item.starts_at)) / 60)), ...markTimes.map((value) => Math.floor(value / 60)))
  const close = Math.max(18, ...shown.map((item) => Math.ceil(minutes(new Date(item.ends_at)) / 60)), ...markTimes.map((value) => Math.ceil((value + 1) / 60)))
  const hours = Array.from({ length: close - open + 1 }, (_, index) => open + index)
  const markTop = (at: Date) => (minutes(at) - open * 60) * SCALE
  const procedures = data.procedures.filter((item) => item.status === 'PLANNED').length
  // прийом, що закінчився, але лишився SCHEDULED: статус автоматично не змінюється
  const unclosed = mine.filter((item) => item.status === 'SCHEDULED' && new Date(item.ends_at) < now).sort((a, b) => a.starts_at.localeCompare(b.starts_at))
  const finishHint = active && waitHint(new Date(active.starts_at), now)
  const noShowFrom = (item: api.Appointment) => new Date(Date.parse(item.starts_at) + NO_SHOW_AFTER)
  const noShowHint = active && waitHint(noShowFrom(active), now)

  function choose(next_: string) {
    setDay(next_)
    setSelected(null)
    setCancelling(null)
  }

  async function noShow(id: number, undo = false) {
    setSaving(true)
    setError('')
    try {
      await (undo ? api.undoNoShow(id) : api.markNoShow(id))
      load()
      notifyAttentionChanged()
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
            <div className="filter-row" role="group" aria-label="День тижня">
              {days.map((item) => (
                <button key={item} className="filter" aria-pressed={item === day} onClick={() => choose(item)}>
                  {weekdayLabel(fromKey(item))} {dayLabel(fromKey(item))}
                </button>
              ))}
            </div>
            <button className="round" aria-label="Наступний тиждень" onClick={() => choose(addDays(day, 7))}>›</button>
            <button className="btn btn-secondary a-small" onClick={() => setAbsence(true)}>Моя відсутність</button>
          </div>
        </div>
        {unclosed.length + needPlan.length + unmarked.length + overdue.length > 0 && (
          <section className="needs-action" aria-label="Потребують дій">
            <h2>Потребують дій <span className="needs-count">{unclosed.length + needPlan.length + unmarked.length + overdue.length}</span></h2>
            <ul>
              {overdue.map((stay) => (
                <li key={`stay-${stay.id}`} className="needs-row">
                  <img src={planIcon} alt="" />
                  <span className="needs-text small">
                    <strong>{stay.pet_name}</strong>
                    <span className="muted">
                      час виписки минув ({stayMoment(stay.planned_discharge_at)}) · у стаціонарі {daysText(stay.current_days)}
                    </span>
                  </span>
                  <span className="needs-actions">
                    <Link className="text-button small" to={`/vet/plans/${stay.plan_id}`}>Відкрити план</Link>
                    <button className="btn btn-primary a-small" onClick={() => setDischarging(stay)}>Виписати</button>
                  </span>
                </li>
              ))}
              {unclosed.map((item) => (
                <li key={item.id} className="needs-row">
                  <Icon svg={clockIcon} className="needs-clock" />
                  <span className="needs-text small">
                    <strong>{petOf(item)?.name}</strong>
                    <span className="muted">прийом не закрито · {shortDate(new Date(item.starts_at))} {timeLabel(new Date(item.starts_at))} · {serviceOf(item)}</span>
                  </span>
                  <span className="needs-actions">
                    <button
                      className="text-button small"
                      disabled={saving || noShowFrom(item) > now}
                      title={waitHint(noShowFrom(item), now) ?? undefined}
                      onClick={() => noShow(item.id)}
                    >
                      Не з’явився
                    </button>
                    <button className="btn btn-primary a-small" disabled={!petOf(item)} onClick={() => setFinishing(item)}>Завершити</button>
                  </span>
                </li>
              ))}
              {needPlan.map((item) => (
                <li key={`plan-${item.pet_id}`} className="needs-row">
                  <img src={planIcon} alt="" />
                  <span className="needs-text small">
                    <strong>{item.pet_name}</strong>
                    <span className="muted">потрібен план лікування</span>
                  </span>
                  <span className="needs-actions">
                    <NoPlanButton recordId={item.record_id} petName={item.pet_name} />
                    <Link className="btn btn-primary a-small" to={`/vet/plans/new?record=${item.record_id}`}>Призначити лікування</Link>
                  </span>
                </li>
              ))}
              {unmarked.map((item) => (
                <li key={`missed-${item.plan_id}`} className="needs-row">
                  <img src={missed} alt="" />
                  <span className="needs-text small">
                    <strong>{item.pet_name}</strong>
                    <span className="muted">
                      не відмічено: {item.unmarked} {plural(item.unmarked, 'процедура', 'процедури', 'процедур')} · {item.plan_title}
                    </span>
                  </span>
                  <span className="needs-actions">
                    <Link className="btn btn-secondary a-small" to={`/vet/plans/${item.plan_id}`}>Відкрити план</Link>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
        {data.stays.length > 0 && (
          <section className="hospital-now" aria-label="У стаціонарі">
            <h2 className="small">У стаціонарі <span className="needs-count">{data.stays.length}</span></h2>
            <ul>
              {data.stays.map((stay) => (
                <li key={stay.id}>
                  <Link className="hospital-chip small" to={`/vet/plans/${stay.plan_id}`}>
                    <strong>{stay.pet_name}</strong>
                    <span className="muted">з {stayMoment(stay.admitted_at)} · виписка {stayMoment(stay.planned_discharge_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
        <p className="kinds small muted">
          <span>{shown.length} {plural(shown.length, 'прийом', 'прийоми', 'прийомів')}</span>
          <span className="kind exam">огляд</span>
          <span className="kind care">процедура</span>
          <span className="kind vaccine">вакцинація</span>
        </p>
        {shown.length === 0 && <p className="muted">{isSunday(day) ? 'Вихідний.' : 'На цей день записів немає.'}</p>}
        <div
          className={`timeline${marks.length ? ' has-stays' : ''}`}
          style={{ height: Math.max((close - open) * 60 * SCALE + 18, ...layoutMarks(marks, markTop).map(({ top }) => top + MARK_HEIGHT)) }}
        >
          {marks.length > 0 && (
            <HospitalMarks
              procedures={marks}
              petName={(id) => data.pets.find((item) => item.id === id)?.name}
              top={markTop}
              onChange={(changed) => setMarks((list) => list.map((item) => (item.id === changed.id ? changed : item)))}
            />
          )}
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
                    {data.stays.some((stay) => stay.pet_id === item.pet_id) && <span className="status-tag st-SCHEDULED event-stay">У стаціонарі</span>}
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

      <SidePanel className="column">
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
              {active.reason && <p className="small"><strong>{data.services.find((item) => item.id === active.service_id)?.requires_reason ? 'Скарга' : 'Коментар власника'}:</strong> {active.reason}</p>}
              <AppointmentReminders appointmentId={active.id} />
              <div className="form-actions">
                <Link className="btn btn-secondary" to={`/vet/records/${pet.id}`}>Медкартка</Link>
                {active.status === 'SCHEDULED' && (
                  <button className="btn btn-primary" disabled={Boolean(finishHint)} title={finishHint ?? undefined} onClick={() => setFinishing(active)}>
                    <img src={check} alt="" />
                    <span>
                      Завершити
                      {finishHint && <small className="wait-hint">{finishHint}</small>}
                    </span>
                  </button>
                )}
                {active.status === 'SCHEDULED' && (
                  <button className="btn btn-secondary no-show-button" disabled={saving || Boolean(noShowHint)} title={noShowHint ?? undefined} onClick={() => noShow(active.id)}>
                    <span>
                      Не з’явився
                      {noShowHint && <small className="wait-hint">{noShowHint}</small>}
                    </span>
                  </button>
                )}
              </div>
              {active.status === 'SCHEDULED' && new Date(active.starts_at) > now && (
                cancelling === active.id ? (
                  <CancelByClinic
                    key={active.id}
                    appointmentId={active.id}
                    onDone={() => (setCancelling(null), setSelected(null), load())}
                    onClose={() => setCancelling(null)}
                  />
                ) : (
                  <button className="text-button danger" onClick={() => setCancelling(active.id)}>Скасувати прийом</button>
                )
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
      </SidePanel>
      {absence && <MyAbsence onClose={() => setAbsence(false)} onChanged={load} />}
      {discharging && (
        <DischargeDialog
          stay={discharging}
          onClose={() => setDischarging(null)}
          onDone={() => {
            notifyAttentionChanged()
            load()
          }}
        />
      )}
      {finishing && petOf(finishing) && (
        <RecordForm
          pet={petOf(finishing)!}
          appointment={finishing}
          services={data.services}
          onClose={() => setFinishing(null)}
          onSaved={() => (load(), notifyAttentionChanged())}
        />
      )}
    </div>
  )
}
