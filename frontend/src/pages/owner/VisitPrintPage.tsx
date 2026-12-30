import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import * as api from '../../api/clinic'
import paw from '../../assets/logo-paw.svg'
import { ADDRESS, EMAIL, HOURS, PHONE } from '../../components/clinicInfo'
import '../../styles/report.css'
import { age, fullDate, joinFilled, longDate, number, timeLabel } from './schedule'
import { type Field, prescriptionRows, recordFields } from './visitRecord'

/** Поля 14 мм дає `@page`, як у звіті адміністратора (див. `PAGE_RULE` у ReportPrintPage.tsx): правило діє, лише поки відкрито виписку. */
const PAGE_RULE = '@page { size: A4; margin: 14mm; }'
const PLAN_STATUS: Record<api.TreatmentPlan['status'], string> = { ACTIVE: 'триває', COMPLETED: 'завершено', CANCELLED: 'скасовано' }

interface Statement {
  record: api.MedicalRecord
  pet: api.Pet
  visit: api.Appointment | undefined
  service: string
  vet: string
  plans: api.TreatmentPlan[]
  procedures: api.Procedure[]
}

/** Дані виписки з наявних маршрутів: запис (чужий — 404 від сервера), тварина, прийом, план за записом і його процедури. */
async function loadStatement(recordId: number): Promise<Statement> {
  const [record, pets, appointments, services, vets, plans] = await Promise.all([
    api.fetchRecord(recordId), api.fetchPets(), api.fetchAppointments(), api.fetchServices(), api.fetchVetNames(), api.fetchPlans(),
  ])
  const pet = pets.find((item) => item.id === record.pet_id)
  if (!pet) throw new Error('Медичний запис не знайдено')
  const visit = appointments.find((item) => item.id === record.appointment_id)
  const own = plans.filter((plan) => plan.medical_record_id === record.id)
  const procedures = own.length ? (await api.fetchPetProcedures(pet.id)).filter((dose) => own.some((plan) => plan.id === dose.plan_id)) : []
  const vet = vets.find((item) => item.id === record.vet_id)
  return {
    record,
    pet,
    visit,
    // неактивні послуги власник не отримує, тому назва може бути невідома
    service: services.find((item) => item.id === visit?.service_id)?.name ?? (record.record_type === 'VACCINATION' ? 'Вакцинація' : 'Огляд'),
    vet: vet ? joinFilled([vet.full_name, vet.specialization], ', ') : 'Лікар',
    plans: own,
    procedures,
  }
}

/**
 * `/owner/visits/:recordId/print`: виписка з прийому на аркуш A4 (як звіт адміністратора) і для телефона.
 * Коли дані й шрифти готові, сама відкриває діалог друку («Зберегти як PDF»).
 */
export default function VisitPrintPage() {
  const recordId = Number(useParams().recordId)
  const [data, setData] = useState<Statement | null>(null)
  const [error, setError] = useState('')
  const [createdAt] = useState(() => new Date())

  useEffect(() => {
    let cancelled = false
    loadStatement(recordId)
      .then((result) => !cancelled && setData(result))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : 'Не вдалося сформувати виписку'))
    return () => {
      cancelled = true
    }
  }, [recordId])

  // назва документа — ім'я PDF-файла під час збереження
  useEffect(() => {
    if (!data) return
    const before = document.title
    document.title = `Виписка — ${data.pet.name} — ${fullDate(visitDate(data))}`
    return () => {
      document.title = before
    }
  }, [data])

  // друк лише після шрифтів і двох кадрів; повторний ефект StrictMode скасовує перший
  useEffect(() => {
    if (!data) return
    let cancelled = false
    document.fonts.ready.then(() => requestAnimationFrame(() => requestAnimationFrame(() => !cancelled && window.print())))
    return () => {
      cancelled = true
    }
  }, [data])

  if (!data) return <p className={`r-message ${error ? 'error' : 'muted'}`} role={error ? 'alert' : undefined}>{error || 'Формуємо виписку…'}</p>

  const { record, pet, visit, service, vet, plans, procedures } = data
  const date = visitDate(data)
  const weight = record.weight_kg ?? null
  const petFields = ([
    ['Кличка', pet.name],
    ['Вид', pet.species],
    ['Порода', joinFilled([pet.breed])],
    ['Вік', pet.birth_date ? age(pet.birth_date, date) : ''],
    ['Вага на прийомі', weight ? `${number(weight)} кг` : ''],
    ['Алергії', pet.allergies.join(', ') || 'не вказані'],
    ['Власник', pet.owner.full_name],
  ] as Field[]).filter(([, value]) => value)
  const visitFields: Field[] = [
    ['Дата', visit ? `${longDate(date)} ${date.getFullYear()}, ${timeLabel(date)}` : `${longDate(date)} ${date.getFullYear()}`],
    ['Послуга', service],
    ['Лікар', vet],
  ]
  const conclusion = recordFields(record, visit?.reason)
  const created = `${fullDate(createdAt)}, ${timeLabel(createdAt)}`

  return (
    <div className="r-page v-page">
      <style>{PAGE_RULE}</style>
      <div className="r-toolbar">
        <span className="small muted">У діалозі друку оберіть «Зберегти як PDF».</span>
        <button className="btn btn-primary" onClick={() => window.print()}>Друкувати / зберегти PDF</button>
      </div>
      <p className="r-screen-hint small muted">
        Щоб прибрати назву й дату браузера вгорі та внизу сторінки, вимкніть у вікні друку «Колонтитули» (Chrome) або «Друкувати колонтитули» (Safari).
      </p>

      <header className="r-head">
        <p className="r-label">
          <span className="logo-mark r-mark"><img src={paw} alt="" /></span>
          VetConnect · Ветеринарна клініка у Львові
        </p>
        <h1 className="display r-title">Виписка з прийому</h1>
        {/* кожен контакт не розривається: «+380 32 000 00 00» цілим рядком */}
        <p className="v-contacts small">
          {[ADDRESS, HOURS, PHONE, EMAIL].map((item, index) => (
            <span key={item}>{index > 0 && ' · '}<span className="v-nowrap">{item}</span></span>
          ))}
        </p>
      </header>

      <div className="r-two v-two">
        <Facts title="Тварина" fields={petFields} />
        <Facts title="Прийом" fields={visitFields} />
      </div>

      <section className="r-block">
        <h2>Висновок лікаря</h2>
        {conclusion.length ? <FactList fields={conclusion} /> : <p className="small muted">Лікар не додав подробиць.</p>}
      </section>

      {plans.map((plan) => {
        const rows = prescriptionRows(plan, procedures, weight ?? pet.weight_kg)
        return (
          <section key={plan.id} className="r-block r-plain">
            <div className="r-block-head">
              <h2>План лікування: {plan.title}</h2>
              <span className="small muted">{PLAN_STATUS[plan.status]}</span>
            </div>
            {plan.description && <p className="small">{plan.description}</p>}
            <table className="r-table v-table">
              <thead>
                <tr>
                  <th>Призначення</th>
                  <th>Де</th>
                  <th>Доза</th>
                  <th>Інтервал</th>
                  <th>Тривалість</th>
                  <th>Початок</th>
                  <th>Кінець</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td data-label="Призначення"><strong>{row.name}</strong></td>
                    <td data-label="Де">{row.place}</td>
                    <td data-label="Доза">{row.dose}</td>
                    <td data-label="Інтервал">{row.interval}</td>
                    <td data-label="Тривалість">{row.duration}</td>
                    <td data-label="Початок">{row.start}</td>
                    <td data-label="Кінець">{row.end}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )
      })}

      <footer className="r-foot small muted">Сформовано в системі VetConnect · {created}</footer>
    </div>
  )
}

/** Дата прийому; висновок без запису на прийом — дата створення запису. */
const visitDate = ({ record, visit }: Pick<Statement, 'record' | 'visit'>) => new Date(visit?.starts_at ?? record.created_at)

function Facts({ title, fields }: { title: string; fields: Field[] }) {
  return (
    <section className="r-block">
      <h2>{title}</h2>
      <FactList fields={fields} />
    </section>
  )
}

function FactList({ fields }: { fields: Field[] }) {
  return (
    <dl className="v-facts">
      {fields.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}
