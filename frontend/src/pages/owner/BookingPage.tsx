import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import confirmCheck from '../../assets/confirm-check.svg'
import slotsClock from '../../assets/slots-clock.svg?raw'
import stepCheck from '../../assets/step-check.svg'
import summaryBell from '../../assets/summary-bell.svg'
import summaryComplaint from '../../assets/summary-complaint.svg'
import summaryDate from '../../assets/summary-date.svg'
import summaryService from '../../assets/summary-service.svg'
import summaryVet from '../../assets/summary-vet.svg'
import { inServiceOrder } from '../../components/clinicInfo'
import { PetForm } from '../../components/owner/PetForm'
import { SidePanel } from '../../components/SidePanel'
import '../../styles/lift.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { PetPhoto } from './PetPhoto'
import { addDays, dayKey, dayLabel, existingBooking, fromKey, initials, isSunday, joinFilled, longDate, number, orDash, price, timeLabel, weekdayLabel } from './schedule'
import { Icon } from '../../components/Icon'

interface Data {
  pets: api.Pet[]
  services: api.Service[]
  vets: api.Vet[]
  /** заплановані прийоми власника: попередження, якщо тварину вже записано на цю послугу */
  appointments: api.Appointment[]
}

const FOLLOW_UP_SERVICE = 'Профілактичний огляд'

const message = (err: unknown) => (err instanceof Error ? err.message : 'Сталася помилка')

/** Форма запису за макетом «03». */
export default function BookingPage() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      api.fetchPets(),
      api.fetchServices(),
      api.fetchVets(),
      // без цього списку форма працює, лише без попередження
      api.fetchUpcomingAppointments(new Date()).catch(() => []),
    ])
      .then(([pets, services, vets, appointments]) => setData({ pets, services: inServiceOrder(services), vets, appointments }))
      .catch((err) => setError(message(err)))
  }, [])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!data) return <p className="muted">Завантаження…</p>
  if (!data.pets.length) return <FirstPet onAdded={(pet) => setData({ ...data, pets: [pet] })} />
  return <Booking data={data} />
}

/** Модальне вікно браузера: затемнення, Esc і фокус усередині */
const openModal = (dialog: HTMLDialogElement | null) => {
  if (dialog && !dialog.open) dialog.showModal()
}

/** Новий власник без тварин: додає її тут же, а обрані на лендингу послуга й лікар лишаються в адресі */
function FirstPet({ onAdded }: { onAdded: (pet: api.Pet) => void }) {
  const [params] = useSearchParams()
  const [open, setOpen] = useState(false)
  // форма запису відкривається після закриття панелі, щоб встигло завантажитися фото
  const saved = useRef<api.Pet | null>(null)
  // дані збережені, а фото ні: далі це редагування
  const [edited, setEdited] = useState<api.Pet | null>(null)

  function close() {
    setOpen(false)
    if (saved.current) onAdded(saved.current)
  }

  const chosen = params.has('service') ? 'Обрану послугу ми запам’ятали.' : params.has('vet') ? 'Обраного лікаря ми запам’ятали.' : ''
  return (
    <div className="first-pet">
      <h1 className="display page-title">Запис на прийом</h1>
      <p>Спочатку додайте тварину, а потім оберете зручний час. {chosen}</p>
      <button className="btn btn-accent" onClick={() => setOpen(true)}>Додати тварину</button>
      {open && (
        <dialog className="drawer" ref={openModal} onClose={close} aria-label="Форма тварини">
          <PetForm
            pet={edited}
            onSaved={(pet) => {
              saved.current = pet
            }}
            onPhotoFailed={setEdited}
            onClose={close}
          />
        </dialog>
      )}
    </div>
  )
}

function Booking({ data }: { data: Data }) {
  const navigate = useNavigate()
  // ?pet=id&service=id — «Обрати інший час» після скасування клінікою; з нагадування про повторний огляд ще &visit=follow-up&vet=id
  const [params] = useSearchParams()
  const requested = Number(params.get('pet'))
  const followUp = params.get('visit') === 'follow-up'
  const wantedVet = Number(params.get('vet')) || undefined
  // з лендингу приходить лише лікар або послуга: беремо тварину, яку він приймає, і послугу, яку надає
  const doctor = data.vets.find((item) => item.id === wantedVet)
  const accepted = doctor && data.pets.find((item) => !doctor.vet_species.length || doctor.vet_species.includes(item.species_group))
  const provided = doctor && data.services.find((item) => doctor.service_ids.includes(item.id))
  const [petId, setPetId] = useState((data.pets.find((item) => item.id === requested) ?? accepted ?? data.pets[0])?.id)
  const [serviceId, setServiceId] = useState(((followUp && data.services.find((item) => item.name === FOLLOW_UP_SERVICE)) || data.services.find((item) => item.id === Number(params.get('service'))) || provided || data.services[0])?.id)
  const [vetId, setVetId] = useState<number | undefined>(wantedVet)
  // лікарі, які надають обрану послугу й приймають вид тварини; null — ще завантажуються
  const [eligible, setEligible] = useState<{ key: string; vets: api.Vet[] } | null>(null)
  const today = dayKey(new Date())
  const [week, setWeek] = useState(0)
  const [day, setDay] = useState(isSunday(today) ? addDays(today, 1) : today)
  const [loaded, setLoaded] = useState<{ key: string; slots: string[]; note: string | null } | null>(null)
  const [time, setTime] = useState('')
  const [version, setVersion] = useState(0)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [reason, setReason] = useState('')
  const [changingPet, setChangingPet] = useState(false)
  // посилання «Обрати інший час» із листа чи Telegram не знає, що власник уже записався повторно
  const fromCancelled = params.has('service') && !followUp
  const already = fromCancelled ? existingBooking(data.appointments, petId, serviceId) : undefined

  const vetsKey = `${petId}-${serviceId}`
  const vets = eligible?.key === vetsKey ? eligible.vets : null

  useEffect(() => {
    if (!petId || !serviceId) return
    let cancelled = false
    api
      .fetchEligibleVets(serviceId, petId)
      .then((items) => {
        if (cancelled) return
        setEligible({ key: vetsKey, vets: items })
        // обраний раніше лікар міг не підходити новій тварині чи послузі
        setVetId((current) => (items.some((item) => item.id === current) ? current : items[0]?.id))
        setTime('')
      })
      .catch((err) => !cancelled && setError(message(err)))
    return () => {
      cancelled = true
    }
  }, [petId, serviceId, vetsKey])

  const key = `${vetId}-${day}-${serviceId}-${version}`
  // відповідь на попередній вибір не показується під новим
  const slots = loaded?.key === key ? loaded.slots : null

  useEffect(() => {
    if (!vetId || !serviceId || !vets?.some((item) => item.id === vetId)) return
    let cancelled = false
    api
      .fetchSlots(vetId, day, serviceId)
      .then(({ slots: items, note }) => !cancelled && setLoaded({ key, slots: items.map((slot) => slot.starts_at), note }))
      .catch((err) => !cancelled && setError(message(err)))
    return () => {
      cancelled = true
    }
  }, [vetId, day, serviceId, key, vets])

  const pet = data.pets.find((item) => item.id === petId)
  const service = data.services.find((item) => item.id === serviceId)
  const vet = data.vets.find((item) => item.id === vetId)
  const selected = slots?.includes(time) ? time : ''
  const needsReason = service?.requires_reason ?? false
  const complaint = reason.trim()
  const described = !needsReason || complaint !== ''

  if (!pet) return null

  function choose(change: () => void) {
    change()
    setTime('')
    setError('')
  }

  async function confirm() {
    setSaving(true)
    setError('')
    try {
      await api.createAppointment({ pet_id: pet!.id, vet_id: vetId!, service_id: serviceId, starts_at: selected, ...(complaint && { reason: complaint }) })
      navigate('/owner/appointments', {
        state: { message: `Запис створено: ${longDate(new Date(selected))} о ${timeLabel(new Date(selected))}.` },
      })
    } catch (err) {
      setError(message(err))
    } finally {
      setVersion((value) => value + 1)
      setSaving(false)
    }
  }

  const days = Array.from({ length: 7 }, (_, index) => addDays(today, week * 7 + index))

  return (
    <div className="split booking">
      <div className="booking-steps">
        <Link className="inline-link small" to="/owner/appointments">← Мої записи</Link>
        <div className="page-head">
          <h1 className="display booking-title">Запис на прийом</h1>
          <ol className="steps">
            <Step number={1} done>Тварина</Step>
            <Step number={2} done={Boolean(service) && described}>Послуга</Step>
            <Step number={3} done={Boolean(selected)}>Час</Step>
          </ol>
        </div>
        {already && (
          <p className="notice small" role="status">
            У тварини вже є запис на цю послугу:{' '}
            {joinFilled([
              data.pets.find((item) => item.id === already.pet_id)?.name,
              `${weekdayLabel(new Date(already.starts_at))}, ${longDate(new Date(already.starts_at))}`,
              timeLabel(new Date(already.starts_at)),
            ])}
            . Якщо прийом не потрібен вдруге, <Link className="inline-link" to="/owner/appointments">перегляньте записи</Link>.
          </p>
        )}

        <h2 className="block-title">Послуга</h2>
        <div className="services">
          {data.services.map((item) => (
            <button key={item.id} className="service lift" aria-pressed={item.id === serviceId} onClick={() => choose(() => setServiceId(item.id))}>
              <strong>{item.name}</strong>
              <span className="small">{item.duration_minutes} хв · {price(item.price)}</span>
            </button>
          ))}
        </div>

        <div className={needsReason ? 'reason' : 'reason optional'}>
          <div className="reason-head">
            <label className="block-title" htmlFor="reason">{needsReason ? 'Що турбує?' : 'Коментар для лікаря'}</label>
            <span className="small">{needsReason ? 'обов’язково для цієї послуги' : 'необов’язково'}</span>
          </div>
          <div className="reason-box">
            <textarea id="reason" required={needsReason} rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
            <span className="small muted">{reason.length} / 500</span>
          </div>
        </div>

        <h2 className="block-title">Лікар, дата і час</h2>
        <div className="chips">
          {vets?.map((item) => (
            <button key={item.id} className="chip chip-vet lift" aria-pressed={item.id === vetId} onClick={() => choose(() => setVetId(item.id))}>
              <span className="initials">{initials(item.full_name)}</span>
              <span className="chip-text">
                {item.full_name}
                {item.specialization && <span className="small muted">{item.specialization}</span>}
              </span>
            </button>
          ))}
        </div>
        {vets && vets.length > 0 && wantedVet && !vets.some((item) => item.id === wantedVet) && (
          <p className="notice small" role="status">
            {data.vets.find((item) => item.id === wantedVet)?.full_name ?? 'Обраний лікар'} не надає цю послугу або не приймає вашу тварину. Оберіть іншого лікаря або послугу.
          </p>
        )}
        {vets === null && <p className="muted">Підбираємо лікарів…</p>}
        {vets?.length === 0 && <p className="notice" role="status">Ця послуга для вашої тварини зараз недоступна.</p>}
        {vets && vets.length > 0 && (
          <>

        <div className="block-head">
          <span className="small muted">
            {longDate(fromKey(days[0]))} — {longDate(fromKey(days[6]))}
          </span>
          <button className="round" aria-label="Попередні дні" disabled={week === 0} onClick={() => setWeek(week - 1)}>
            ‹
          </button>
          <button className="round" aria-label="Наступні дні" onClick={() => setWeek(week + 1)}>
            ›
          </button>
        </div>
        <div className="days">
          {days.map((item) => (
            <button
              key={item}
              // у неділю клініка не працює: кнопка неактивна; інші вихідні задає сервер і не віддає слотів
              className={isSunday(item) ? 'day off' : 'day'}
              aria-pressed={item === day}
              disabled={isSunday(item)}
              aria-disabled={isSunday(item) || undefined}
              title={isSunday(item) ? 'Клініка не працює' : undefined}
              onClick={() => choose(() => setDay(item))}
            >
              <span className="small">{weekdayLabel(fromKey(item))}</span>
              <b>{dayLabel(fromKey(item))}</b>
            </button>
          ))}
        </div>
        {!slots && <p className="muted">Шукаємо вільний час…</p>}
        {slots?.length === 0 && <p className="muted">{loaded?.note ? `${loaded.note}. Оберіть інший день.` : 'На цей день вільного часу немає. Оберіть інший.'}</p>}
        {slots && slots.length > 0 && (
          <div className="slots">
            {slots.map((slot) => (
              <button key={slot} className="slot" aria-pressed={slot === selected}
                onClick={() => {
                  setTime(slot)
                  setError('')
                              }}
              >
                {timeLabel(new Date(slot))}
              </button>
            ))}
          </div>
        )}
        <p className="hint small muted">
          <Icon svg={slotsClock} />
          Слоти рахуються з урахуванням тривалості послуги{service && `: ${service.name} — ${service.duration_minutes} хв`}
        </p>
          </>
        )}
      </div>

      <SidePanel className="summary">
        <h2>Ваш запис</h2>
        <div className="summary-pet">
          <PetPhoto pet={pet} size={60} radius={16} />
          <span className="row-body">
            <strong>{pet.name}</strong>
            <span className="small muted">
              {joinFilled([orDash(pet.breed) === '—' ? pet.species : pet.breed, pet.weight_kg && `${number(pet.weight_kg)} кг`])}
            </span>
          </span>
          {data.pets.length > 1 && (
            <button className="text-button danger" aria-expanded={changingPet} onClick={() => setChangingPet(!changingPet)}>
              Змінити
            </button>
          )}
        </div>
        {changingPet && (
          <div className="chips">
            {data.pets.map((item) => (
              <button key={item.id} className="chip chip-pet lift" aria-pressed={item.id === petId}
                onClick={() => {
                  choose(() => setPetId(item.id))
                  setChangingPet(false)
                }}
              >
                <PetPhoto pet={item} size={30} />
                {item.name}
              </button>
            ))}
          </div>
        )}
        <SummaryLine icon={summaryService} label="Послуга">
          {service ? `${service.name} · ${service.duration_minutes} хв` : '—'}
        </SummaryLine>
        {complaint && <SummaryLine icon={summaryComplaint} label={needsReason ? 'Скарга' : 'Коментар'}>{complaint}</SummaryLine>}
        <SummaryLine icon={summaryVet} label="Лікар">
          {vet ? joinFilled([vet.full_name, vet.specialization], ', ') : '—'}
        </SummaryLine>
        <SummaryLine icon={summaryDate} label="Коли">
          {selected ? `${weekdayLabel(new Date(selected))}, ${longDate(new Date(selected))} · ${timeLabel(new Date(selected))}` : 'Оберіть час'}
        </SummaryLine>
        <div className="summary-total">
          <span>До сплати</span>
          <span className="display">{service ? price(service.price) : '—'}</span>
        </div>
        <p className="summary-note small">
          <img src={summaryBell} alt="" />
          Нагадаємо за 24 год і за 2 год до прийому
        </p>
        {error && <p className="summary-message error" role="alert">{error}</p>}
        <button className="btn btn-accent" disabled={!selected || !described || saving} onClick={confirm}>
          <img src={confirmCheck} alt="" />
          {saving ? 'Зачекайте…' : 'Підтвердити запис'}
        </button>
      </SidePanel>
    </div>
  )
}

function Step({ number, done, children }: { number: number; done: boolean; children: ReactNode }) {
  return (
    <li className={done ? 'done' : ''}>
      <span>{done ? <img src={stepCheck} alt="" /> : number}</span>
      {children}
    </li>
  )
}

function SummaryLine({ icon, label, children }: { icon: string; label: string; children: ReactNode }) {
  return (
    <div className="summary-line">
      <span>
        <img src={icon} alt="" />
      </span>
      <div>
        <small>{label}</small>
        <strong>{children}</strong>
      </div>
    </div>
  )
}
