import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import add from '../../assets/plan-add.svg'
import alertIcon from '../../assets/plan-alert.svg'
import moon from '../../assets/plan-moon.svg'
import save from '../../assets/plan-save.svg'
import scale from '../../assets/plan-scale.svg'
import { daysText, guessHospital } from '../../components/hospital'
import { notifyAttentionChanged } from '../../components/useAttention'
import { needsCompositionCheck } from '../../components/vet/composition'
import { DrugPicker, matchLine } from '../../components/vet/DrugPicker'
import { PlanTemplatePicker, SavePlanTemplate, toPrescriptions } from '../../components/vet/PlanTemplates'
import { defaultUnmarkedAlert, thresholdLabel, THRESHOLDS, unmarkedRule } from '../../components/vet/unmarkedRule'
import '../../styles/owner.css'
import '../../styles/pages.css'
import '../../styles/vet.css'
import { PetPhoto } from '../owner/PetPhoto'
import { addDays, dayKey, dayLabel, fromClinicInput, fromKey, fullDate, number, plural, price, shortDate, timeLabel, toClinicInput, weekdayLabel, durationLabel, intervalLabel, splitHours, UNIT_HOURS, UNIT_LABEL, type TimeUnit } from '../owner/schedule'

const KINDS = { MEDICATION: 'Препарат', PROCEDURE: 'Процедура', VACCINATION: 'Вакцинація' }
const NAME_LABEL = { MEDICATION: 'Назва препарату', PROCEDURE: 'Назва процедури', VACCINATION: 'Назва вакцини' }

const UNITS = ['мг', 'мл', 'таблетка', 'крапля', 'см пасти', 'капсула']

const PLACES = api.PLACE_LABELS
/** За замовчуванням — вдома для будь-якого типу; «у стаціонарі» лікар обирає сам (для щеплення — ніколи) */
const defaultPlace = (): api.Place => 'HOME'

const empty = () => ({
  name: '',
  // препарат з довідника (лише для типу «Препарат»); null — назва без довідника
  drug: null as api.Drug | null,
  place: 'HOME' as api.Place,
  dosage: '',
  mode: 'weight' as 'weight' | 'fixed',
  qty: '',
  unit: UNITS[0],
  rate: '',
  interval: '',
  intervalUnit: 'hour' as TimeUnit,
  duration: '',
  durationUnit: 'day' as Exclude<TimeUnit, 'hour'>,
  missed: 'NONE' as api.MissedPolicy,
  first: `${addDays(dayKey(new Date()), 1)}T09:00`,
  // «Нагадати власнику, якщо не відмічає» — лише «вдома»; для препарату за замовчуванням увімкнено
  alert: true,
  threshold: 2 as api.UnmarkedThreshold,
})
type Draft = ReturnType<typeof empty>

const message = (err: unknown) => (err instanceof Error ? err.message : 'Сталася помилка')
const every = (item: api.PrescriptionInput) =>
  item.interval_hours && item.duration_days
    ? `${intervalLabel(item.interval_hours)} · ${durationLabel(item.duration_days)}`
    : `одноразово ${shortDate(new Date(item.first_dose_at))}`

/** Призначення → поля форми; режим дози визначає dose_mg_per_kg */
function toDraft(item: api.PrescriptionInput, drug: api.Drug | null): Draft {
  const text = item.dosage ?? ''
  const unit = UNITS.find((value) => text.endsWith(` ${value}`))
  const qty = unit ? text.slice(0, -unit.length - 1) : ''
  // у найбільшій цілій одиниці: 168 год → 1 тиждень
  const interval = item.interval_hours ? splitHours(item.interval_hours) : null
  const duration = item.duration_days ? splitHours(item.duration_days * 24) : null
  const fixed = item.kind === 'MEDICATION' && item.dose_mg_per_kg === null && Boolean(unit) && Number(qty.replace(',', '.')) > 0
  return {
    name: item.name,
    drug,
    place: item.place,
    dosage: fixed ? '' : text,
    mode: item.dose_mg_per_kg !== null || !fixed ? 'weight' : 'fixed',
    qty: fixed ? qty : '',
    unit: fixed ? unit! : UNITS[0],
    rate: item.dose_mg_per_kg !== null ? String(item.dose_mg_per_kg) : '',
    interval: interval ? String(interval.value) : '',
    intervalUnit: interval?.unit ?? 'hour',
    duration: duration ? String(duration.value) : '',
    durationUnit: duration?.unit === 'week' ? 'week' : 'day',
    missed: item.on_missed,
    first: toClinicInput(item.first_dose_at),
    alert: item.unmarked_alert,
    threshold: item.unmarked_threshold,
  }
}

/** «Новий план лікування» за макетом «06»: зберегти можна лише те, що показано в попередньому перегляді. */
export default function NewPlanPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [pet, setPet] = useState<api.Pet | null>(null)
  const [record, setRecord] = useState<api.MedicalRecord | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<api.Prescription['kind']>('MEDICATION')
  const [draft, setDraft] = useState<Draft>(empty)
  const [items, setItems] = useState<api.PrescriptionInput[]>([])
  const [preview, setPreview] = useState<api.Preview | null>(null)
  const [week, setWeek] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // «Я перевірив(ла) склад…»: будь-яка зміна призначень знімає позначку
  const [checked, setChecked] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  // вибрані з довідника препарати: щоб «Змінити» повертало склад у форму
  const drugs = useRef(new Map<number, api.Drug>())
  // дати стаціонару, які лікар змінив; null — типові (з графіка процедур «у стаціонарі»)
  const [stay, setStay] = useState<{ admitted: string; discharge: string } | null>(null)

  // план створюється лише з медичного запису: тварина береться із запису
  const recordId = Number(params.get('record'))
  // «Призначити лікування» після шаблону висновку з шаблоном плану: форма одразу з ним
  const templateId = Number(params.get('template'))
  const [serviceId, setServiceId] = useState<number | null>(null)
  const [templateNotice, setTemplateNotice] = useState('')
  const autoApplied = useRef(false)

  useEffect(() => {
    if (!recordId) {
      setLoaded(true)
      return
    }
    api
      .fetchRecord(recordId)
      .then(async (found) => {
        const pets = await api.fetchPets()
        setRecord(found)
        setPet(pets.find((item) => item.id === found.pet_id) ?? null)
        // послуга прийому: шаблони плану для неї показуються першими
        if (found.appointment_id) {
          api.fetchAppointment(found.appointment_id).then((visit) => setServiceId(visit.service_id)).catch(() => setServiceId(null))
        }
      })
      .catch((err) => setError(message(err)))
      .finally(() => setLoaded(true))
  }, [recordId])

  async function applyTemplate(id: number) {
    if (!pet) return
    setBusy(true)
    setError('')
    try {
      const applied = await api.applyPlanTemplate(id, pet.id)
      const list = toPrescriptions(applied)
      // склад і збіги з алергіями для «Змінити» — з довідника з pet_id
      for (const item of applied.prescriptions) {
        if (!item.drug) continue
        const found = await api.searchDrugs(item.drug.name, pet.id).catch(() => [])
        const drug = found.find((entry) => entry.id === item.drug!.id)
        if (drug) drugs.current.set(drug.id, drug)
      }
      setTitle(applied.title)
      // як change(): перегляд і позначку складу скасовано
      setItems(list)
      setPreview(null)
      setChecked(false)
      setDraft({ ...empty(), place: defaultPlace(), alert: defaultUnmarkedAlert(kind) })
      const shifted = applied.prescriptions.filter((item) => item.shifted).map((item) => item.name)
      setTemplateNotice(
        `Заповнено з шаблону: ${list.length} ${plural(list.length, 'призначення', 'призначення', 'призначень')}. Перевірте й натисніть «Попередній перегляд».` +
          (shifted.length ? ` Час першої дози вже минув — перенесено на наступний день: ${shifted.join(', ')}.` : ''),
      )
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!pet || !templateId || autoApplied.current) return
    autoApplied.current = true
    applyTemplate(templateId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pet, templateId])

  if (!loaded) return <p className="muted">Завантаження…</p>
  if (!record || !pet) {
    return (
      <div className="page">
        <h1 className="display booking-title">Новий план лікування</h1>
        <p className={error ? 'error' : 'muted'} role={error ? 'alert' : undefined}>
          {error || 'План лікування створюється з медичного запису: оберіть запис у медичній картці пацієнта або призначте лікування після «Зберегти й завершити».'}
        </p>
        <Link className="btn btn-secondary" to="/vet/records">До медкарток</Link>
      </div>
    )
  }
  const fixed = kind === 'MEDICATION' && draft.mode === 'fixed'
  const rate = fixed ? 0 : Number(draft.rate.replace(',', '.'))
  // як на бекенді: доза до 1 мг — до 0,01, інакше до 0,1
  const exact = Number(pet.weight_kg ?? 0) * (rate > 0 ? rate : 0)
  const step = exact < 1 ? 100 : 10
  const dose = Math.round(exact * step + 1e-6) / step || null
  const fresh = (): Draft => ({ ...empty(), place: defaultPlace(), alert: defaultUnmarkedAlert(kind) })
  const set = (key: keyof Draft) => (event: { target: { value: string } }) => setDraft({ ...draft, [key]: event.target.value })

  const linked = kind === 'MEDICATION' ? draft.drug : null
  const fromDraft = (): api.PrescriptionInput => ({
    kind,
    name: draft.name.trim(),
    drug_id: linked?.id ?? null,
    dosage: fixed ? `${draft.qty.trim().replace('.', ',')} ${draft.unit}` : kind === 'MEDICATION' ? null : draft.dosage.trim() || null,
    dose_mg_per_kg: kind === 'MEDICATION' && !fixed && rate > 0 ? rate : null,
    // щеплення «у стаціонарі» не буває
    place: kind === 'VACCINATION' ? 'HOME' : draft.place,
    // без інтервалу «кінця курсу» немає
    on_missed: Number(draft.interval) ? draft.missed : 'NONE',
    interval_hours: Number(draft.interval) * UNIT_HOURS[draft.intervalUnit] || null,
    duration_days: (Number(draft.duration) * UNIT_HOURS[draft.durationUnit]) / 24 || null,
    first_dose_at: fromClinicInput(draft.first),
    // правило діє лише для «вдома»: у стаціонарі відмічає лікар
    // щеплення відмічає лікар — нагадування про невідмічені йому не потрібне
    unmarked_alert: draft.place === 'HOME' && kind !== 'VACCINATION' && draft.alert,
    unmarked_threshold: draft.threshold,
  })

  /** Дати стаціонару для бекенду: лише змінені лікарем і лише коли є процедури «у стаціонарі» */
  const hospitalDates = (list: api.PrescriptionInput[]): api.HospitalDates | null =>
    stay && list.some(api.inHospital)
      ? { admitted_at: fromClinicInput(stay.admitted), planned_discharge_at: fromClinicInput(stay.discharge) }
      : null

  /** Будь-яка зміна призначень скасовує перегляд */
  function change(next: api.PrescriptionInput[]) {
    setItems(next)
    setPreview(null)
    setChecked(false)
  }

  function editItem(index: number) {
    const item = items[index]
    setKind(item.kind)
    setDraft(toDraft(item, item.drug_id ? drugs.current.get(item.drug_id) ?? null : null))
    change(items.filter((_, i) => i !== index))
  }

  function addItem(event: FormEvent) {
    event.preventDefault()
    change([...items, fromDraft()])
    setDraft(fresh())
  }

  async function show(list: api.PrescriptionInput[]) {
    if (!pet) return
    setBusy(true)
    setError('')
    try {
      setPreview(await api.previewPlan(pet.id, list, hospitalDates(list)))
      setWeek(0)
    } catch (err) {
      setPreview(null)
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  function showPreview() {
    if (draft.name.trim() && !form.current?.reportValidity()) return
    // заповнене, але ще не додане призначення теж потрапляє в перегляд
    const list = draft.name.trim() ? [...items, fromDraft()] : items
    if (draft.name.trim()) {
      setItems(list)
      setChecked(false)
      setDraft(fresh())
    }
    show(list)
  }

  function shift(index: number, by: number) {
    const list = items.map((item, i) =>
      i === index ? { ...item, first_dose_at: new Date(Date.parse(item.first_dose_at) + by * 60_000).toISOString() } : item,
    )
    change(list)
    show(list)
  }

  async function savePlan() {
    if (!pet || !record) return
    setBusy(true)
    setError('')
    try {
      const plan = await api.createPlan({
        medical_record_id: record.id,
        title: title.trim() || items.map((item) => item.name).join(', ').slice(0, 255),
        start_date: items.map((item) => dayKey(new Date(item.first_dose_at))).sort()[0],
        prescriptions: items,
        hospital: hospitalDates(items),
        ...(mustCheck && { composition_checked: checked }),
      })
      notifyAttentionChanged()
      navigate(`/vet/plans/${plan.id}`)
    } catch (err) {
      setError(message(err))
      setBusy(false)
    }
  }

  const mustCheck = needsCompositionCheck(pet?.allergies, items)
  const saveHint = !preview
    ? 'Щоб зберегти план, спочатку перегляньте графік: натисніть «Попередній перегляд»'
    : mustCheck && !checked ? 'Щоб зберегти план, підтвердьте, що перевірили склад препаратів: у тварини є алергії' : ''
  const allergies = [...new Set(preview?.warnings.filter((text) => text.startsWith('Алергія')))]
  const notes = [...new Set(preview?.warnings.filter((text) => !text.startsWith('Алергія')))]
  // перетини однієї пари призначень показуємо одним рядком
  const conflicts = new Map<string, api.Preview['conflicts']>()
  for (const item of preview?.conflicts ?? []) {
    const key = `${item.first.name}|${item.second.name}|${item.move.prescription_index}`
    conflicts.set(key, [...(conflicts.get(key) ?? []), item])
  }
  const clashing = new Set(preview?.conflicts.flatMap((item) => [item.first, item.second]).map((item) => `${item.prescription_index}|${item.scheduled_at}`))
  const firstDay = preview?.procedures.length ? dayKey(new Date(preview.procedures[0].scheduled_at)) : null
  const lastDay = preview?.procedures.length ? dayKey(new Date(preview.procedures.at(-1)!.scheduled_at)) : null
  // блок «Стаціонар» з'являється, щойно в плані є призначення «у стаціонарі»
  // заповнене, але ще не додане призначення теж враховується
  const planned = draft.name.trim() && draft.first ? [...items, fromDraft()] : items
  const hasHospital = planned.some(api.inHospital)
  const shown =
    stay ??
    (preview?.hospital
      ? { admitted: toClinicInput(preview.hospital.admitted_at), discharge: toClinicInput(preview.hospital.planned_discharge_at) }
      : guessHospital(planned))
  const setStayField = (key: 'admitted' | 'discharge') => (event: { target: { value: string } }) => {
    setStay({ ...shown!, [key]: event.target.value })
    setPreview(null)
  }
  const days = firstDay ? Array.from({ length: 7 }, (_, index) => addDays(firstDay, week * 7 + index)) : []

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display booking-title">Новий план лікування</h1>
        {pet && (
          <span className="pet-chip">
            <PetPhoto pet={pet} size={36} radius={999} />
            {pet.name} · {pet.weight_kg ? `${number(pet.weight_kg)} кг` : 'вага не вказана'}
          </span>
        )}
        <button className="btn btn-secondary" onClick={() => navigate('/vet/plans')}>Скасувати</button>
      </div>

      <div className="plan-grid">
        <div className="column">
          <p className="small muted">За записом: {record.diagnosis ?? record.vaccine_name ?? 'без діагнозу'} · {fullDate(new Date(record.created_at))}</p>
          {pet && pet.allergies.length > 0 && <p className="pet-state urgent">Алергія: {pet.allergies.join(', ')}</p>}
          <label className="field">
            Назва плану
            <input value={title} maxLength={255} placeholder="Наприклад, лікування отиту" onChange={(e) => setTitle(e.target.value)} />
          </label>

          <div className="block-head plan-template-head">
            <h2 className="block-title">Призначення</h2>
            <PlanTemplatePicker serviceId={serviceId} disabled={busy} hasItems={items.length > 0} onPick={applyTemplate} />
          </div>
          {templateNotice && <p className="notice small" role="status">{templateNotice}</p>}
          {items.length > 0 && (
            <ul className="lined">
              {items.map((item, index) => (
                <li key={index} className="drawer-head small">
                  <span className="row-body">
                    <strong>{item.name}</strong>
                    <span className="muted">{[KINDS[item.kind], api.placeLabel(item), every(item), unmarkedRule(item)].filter(Boolean).join(' · ')}</span>
                  </span>
                  <button className="text-button" onClick={() => editItem(index)}>Змінити</button>
                  <button className="text-button danger" onClick={() => change(items.filter((_, i) => i !== index))}>Прибрати</button>
                </li>
              ))}
            </ul>
          )}
          <form className="column" ref={form} onSubmit={addItem}>
            <div className="segmented">
              {(Object.keys(KINDS) as api.Prescription['kind'][]).map((value) => (
                <button type="button" key={value} aria-pressed={kind === value} onClick={() => (setKind(value), setDraft({ ...draft, place: defaultPlace(), alert: defaultUnmarkedAlert(value) }))}>{KINDS[value]}</button>
              ))}
            </div>
            {kind === 'MEDICATION' ? (
              <DrugPicker
                label={NAME_LABEL[kind]}
                name={draft.name}
                drug={draft.drug}
                petId={pet.id}
                onChange={(name, drug) => {
                  if (drug) drugs.current.set(drug.id, drug)
                  setDraft({ ...draft, name, drug })
                }}
              />
            ) : (
              <label className="field">
                {NAME_LABEL[kind]}
                <input required pattern=".*\S.*" maxLength={255} value={draft.name} onChange={set('name')} />
              </label>
            )}
            <div className="field-pair">
              {kind === 'VACCINATION' ? (
                <p className="field wide small muted">
                  Щеплення робить і відмічає лікар у клініці; власник отримає нагадування за 3 дні й за 30 хв.
                </p>
              ) : (
                <div className="field dose-mode">
                  Де виконується
                  <div className="segmented">
                    {(Object.keys(PLACES) as api.Place[]).map((value) => (
                      <button type="button" key={value} aria-pressed={draft.place === value} onClick={() => setDraft({ ...draft, place: value })}>{PLACES[value]}</button>
                    ))}
                  </div>
                </div>
              )}
              {kind === 'MEDICATION' && (
                <div className="field dose-mode">
                  Доза
                  <div className="segmented">
                    <button type="button" aria-pressed={draft.mode === 'weight'} onClick={() => setDraft({ ...draft, mode: 'weight' })}>за вагою</button>
                    <button type="button" aria-pressed={draft.mode === 'fixed'} onClick={() => setDraft({ ...draft, mode: 'fixed' })}>фіксована</button>
                  </div>
                </div>
              )}
              {kind === 'MEDICATION' && !fixed && (
                <label className="field">
                  Норма, мг/кг
                  <input required type="number" min="0.001" max="10000" step="0.001" value={draft.rate} onChange={set('rate')} />
                </label>
              )}
              {fixed && (
                <>
                  <label className="field">
                    Кількість
                    <input required type="number" min="0.01" max="100000" step="any" value={draft.qty} onChange={set('qty')} />
                  </label>
                  <label className="field">
                    Одиниця
                    <select value={draft.unit} onChange={set('unit')}>
                      {UNITS.map((value) => <option key={value}>{value}</option>)}
                    </select>
                  </label>
                </>
              )}
              {kind !== 'MEDICATION' && (
                <label className="field">
                  Дозування (текстом)
                  <input maxLength={100} value={draft.dosage} onChange={set('dosage')} />
                </label>
              )}
              <div className="field">
                <label htmlFor="interval">Інтервал</label>
                <div className="unit-field">
                  <input id="interval" type="number" min="1" max={Math.floor(8760 / UNIT_HOURS[draft.intervalUnit])} step="1" value={draft.interval} onChange={set('interval')} />
                  <select aria-label="Одиниця інтервалу" value={draft.intervalUnit} onChange={set('intervalUnit')}>
                    {(['hour', 'day', 'week'] as const).map((unit) => <option key={unit} value={unit}>{UNIT_LABEL[unit]}</option>)}
                  </select>
                </div>
              </div>
              <div className="field">
                <label htmlFor="duration">Тривалість</label>
                <div className="unit-field">
                  <input id="duration" type="number" min="1" max={Math.floor((3650 * 24) / UNIT_HOURS[draft.durationUnit])} step="1" value={draft.duration} onChange={set('duration')} />
                  <select aria-label="Одиниця тривалості" value={draft.durationUnit} onChange={set('durationUnit')}>
                    {(['day', 'week'] as const).map((unit) => <option key={unit} value={unit}>{UNIT_LABEL[unit]}</option>)}
                  </select>
                </div>
              </div>
              <label className="field">
                Перший раз
                <input type="datetime-local" required min={toClinicInput(new Date().toISOString())} value={draft.first} onChange={set('first')} />
              </label>
              {Number(draft.interval) > 0 && (
                <div className="field dose-mode wide">
                  Якщо пропущено
                  <div className="segmented">
                    {(Object.keys(api.MISSED) as api.MissedPolicy[]).map((value) => (
                      <button type="button" key={value} aria-pressed={draft.missed === value} onClick={() => setDraft({ ...draft, missed: value })}>{api.MISSED[value]}</button>
                    ))}
                  </div>
                </div>
              )}
              {draft.place === 'HOME' && kind !== 'VACCINATION' && (
                <div className="field wide unmarked-field">
                  <span className="unmarked-switch">
                    <button
                      type="button"
                      role="switch"
                      className="toggle"
                      aria-checked={draft.alert}
                      aria-labelledby="unmarked-label"
                      onClick={() => setDraft({ ...draft, alert: !draft.alert })}
                    />
                    <span id="unmarked-label">Нагадати власнику, якщо не відмічає</span>
                  </span>
                  <select
                    aria-label="Коли нагадати власнику"
                    value={draft.threshold}
                    disabled={!draft.alert}
                    onChange={(event) => setDraft({ ...draft, threshold: Number(event.target.value) as api.UnmarkedThreshold })}
                  >
                    {THRESHOLDS.map((value) => <option key={value} value={value}>{thresholdLabel(value)}</option>)}
                  </select>
                </div>
              )}
            </div>
            {kind === 'MEDICATION' && !fixed && (
              <div className="dose-card">
                <strong className="small"><img src={scale} alt="" />Доза = вага тварини × норма препарату</strong>
                {dose !== null ? (
                  <p>
                    {number(pet!.weight_kg!)} кг × {number(String(rate))} мг/кг = <span className="display">{number(String(dose))} мг</span>
                  </p>
                ) : (
                  <p className="small">{pet && !pet.weight_kg ? 'У тварини не вказана вага.' : 'Оберіть тварину та вкажіть норму.'}</p>
                )}
              </div>
            )}
            <button className="btn btn-secondary">
              Додати до плану
            </button>
          </form>
          {hasHospital && shown && (
            <section className="hospital-form" aria-labelledby="hospital-form-title">
              <h2 className="block-title" id="hospital-form-title">Стаціонар</h2>
              <p className="small muted">
                У плані є призначення «у стаціонарі»: тварина перебуває в клініці, оплата за кожну ніч (щонайменше одна доба). Власник отримає сповіщення про госпіталізацію.
              </p>
              <div className="field-pair">
                <label className="field">
                  Госпіталізація
                  <input type="datetime-local" required value={shown.admitted} onChange={setStayField('admitted')} />
                </label>
                <label className="field">
                  Орієнтовна виписка
                  <input type="datetime-local" required min={shown.admitted} value={shown.discharge} onChange={setStayField('discharge')} />
                </label>
              </div>
              {preview?.hospital ? (
                <p className="hospital-estimate" role="status">
                  Орієнтовно <strong>{daysText(preview.hospital.days)} · {price(preview.hospital.total)}</strong>{' '}
                  <span className="small muted">({price(preview.hospital.price_per_day)} за добу)</span>
                </p>
              ) : (
                <p className="small muted">
                  {stay ? '' : 'За замовчуванням: за 30 хв до першої процедури «у стаціонарі», виписка — о 10:00 наступного дня після останньої. '}
                  Кількість діб і вартість — у попередньому перегляді.
                </p>
              )}
              {stay && (
                <button type="button" className="text-button" onClick={() => (setStay(null), setPreview(null))}>Повернути типові дати</button>
              )}
            </section>
          )}
          {mustCheck && pet && (
            <label className="composition-check">
              <input type="checkbox" required checked={checked} onChange={(e) => setChecked(e.target.checked)} />
              <span>Я перевірив(ла) склад призначених препаратів. <strong>Алергії тварини: {pet.allergies.join(', ')}</strong></span>
            </label>
          )}
          <div className="plan-actions">
            <button className="btn btn-accent" disabled={!pet || busy || (!items.length && !draft.name.trim())} onClick={showPreview}>
              <img src={add} alt="" />
              Попередній перегляд
            </button>
            <button className="btn btn-primary" disabled={Boolean(saveHint) || busy} aria-describedby={saveHint ? 'save-hint' : undefined} onClick={savePlan}>
              <img src={save} alt="" />
              Зберегти план
            </button>
            {saveHint && <span id="save-hint" className="save-hint small muted">{saveHint}</span>}
          </div>
          <SavePlanTemplate items={items} title={title} serviceId={serviceId} />
          {error && <p className="error" role="alert">{error}</p>}
        </div>

        <div className="column plan-preview">
          <div className="block-head">
            <h2 className="block-title">Графік на тиждень</h2>
            {preview && (
              <strong className="small muted">
                {preview.procedures.length} {plural(preview.procedures.length, 'процедура', 'процедури', 'процедур')}
              </strong>
            )}
          </div>
          {!preview && <p className="muted">Додайте призначення й натисніть «Попередній перегляд». Зберегти план можна лише після нього.</p>}
          {preview && (
            <>
              {allergies.map((text) => (
                <p key={text} className="warning-banner" role="alert">
                  <img src={alertIcon} alt="" />
                  <strong>{text}</strong>
                </p>
              ))}
              {[...conflicts.values()].map((group) => {
                const { first, second, move, suggested_at: suggested, shift_minutes: by } = group[0]
                return (
                  <div key={`${first.name}${second.name}${move.scheduled_at}`} className="warning-banner">
                    <img src={alertIcon} alt="" />
                    <span className="row-body">
                      <strong>
                        {group.length} {plural(group.length, 'перетин', 'перетини', 'перетинів')} о {timeLabel(new Date(second.scheduled_at))}
                      </strong>
                      <span className="small">
                        {first.name} і {second.name} майже в один час
                        {suggested && ` — зсуньте «${move.name}» на ${timeLabel(new Date(suggested))}`}
                      </span>
                    </span>
                    {by !== null && move.prescription_index !== null && (
                      <button className="btn btn-secondary" disabled={busy} onClick={() => shift(move.prescription_index!, by)}>Зсунути</button>
                    )}
                  </div>
                )
              })}
              {notes.map((text) => <p key={text} className="notice small">{text}</p>)}

              <ul className="legend small">
                {items.map((item, index) => {
                  const formula = preview.procedures.find((entry) => entry.prescription_index === index)?.dose_formula
                  const linkedDrug = preview.drugs.find((entry) => entry.prescription_index === index)
                  return (
                    <li key={index} className={`tone-${index % 3}`}>
                      <strong>{item.name}</strong>
                      <span className="muted">{[api.placeLabel(item), every(item), formula, item.on_missed === 'APPEND' && 'пропущене — в кінець курсу', unmarkedRule(item)].filter(Boolean).join(' · ')}</span>
                      {linkedDrug && (
                        <span className="muted">
                          Склад: {[linkedDrug.drug.active_substance, linkedDrug.drug.excipients].filter(Boolean).join('; ')}
                        </span>
                      )}
                      {linkedDrug?.matches.map((match) => (
                        <span key={`${match.allergy}|${match.reason}`} className="drug-match">{matchLine(match)}</span>
                      ))}
                    </li>
                  )
                })}
              </ul>

              <div className="week-scroll">
                <div className="week">
                  {days.map((day) => (
                    <div key={day} className="week-column">
                      <span className="week-head">
                        {weekdayLabel(fromKey(day))}
                        <b>{dayLabel(fromKey(day))}</b>
                      </span>
                      {preview.procedures
                        .filter((item) => dayKey(new Date(item.scheduled_at)) === day)
                        .map((item) => {
                          const clash = clashing.has(`${item.prescription_index}|${item.scheduled_at}`)
                          return (
                            <span
                              key={`${item.prescription_index}${item.scheduled_at}`}
                              className={`planned tone-${(item.prescription_index ?? 0) % 3}${clash ? ' clash' : ''}`}
                              title={[item.name, item.dose_formula].filter(Boolean).join(' · ')}
                            >
                              <strong>{timeLabel(new Date(item.scheduled_at))}{item.rescheduled && ' ☾'}</strong>
                              <span className="cell-name">{item.name}</span>
                            </span>
                          )
                        })}
                    </div>
                  ))}
                </div>
              </div>
              {lastDay && firstDay && lastDay >= addDays(firstDay, 7) && (
                <div className="pager small muted">
                  <button className="round" aria-label="Попередній тиждень" disabled={week === 0} onClick={() => setWeek(week - 1)}>‹</button>
                  <span>тиждень {week + 1}</span>
                  <button className="round" aria-label="Наступний тиждень" disabled={lastDay < addDays(firstDay, (week + 1) * 7)} onClick={() => setWeek(week + 1)}>›</button>
                </div>
              )}
              <p className="small muted hint"><img src={moon} alt="" />Нічні години 23:00–07:00 виключаються автоматично (☾ — перенесено)</p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
