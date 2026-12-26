import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/admin'
import chevron from '../../assets/chevron.svg'
import { AppointmentBars, ServiceMeters, VetMeters, percent, signed } from '../../components/admin/ReportCharts'
import { StatusTag } from '../../components/admin/StatusTag'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { dayLabel, fromKey, fullDate, plural, price, timeLabel } from '../owner/schedule'

const PERIODS: [api.Period, string][] = [
  ['week', 'Тиждень'],
  ['month', 'Місяць'],
  ['year', 'Рік'],
]
const WORD = { week: 'за тиждень', month: 'за місяць', year: 'за рік' }
const PREVIOUS = { week: 'минулого тижня', month: 'минулого місяця', year: 'минулого року' }
const COLUMNS = { '--cols': '150px minmax(0,1fr) minmax(0,1.2fr) minmax(0,1.2fr) minmax(0,1.2fr) 130px' } as React.CSSProperties
const monthName = new Intl.DateTimeFormat('uk-UA', { month: 'long', timeZone: 'UTC' })


function title(data: api.Dashboard) {
  const start = fromKey(data.date_from)
  if (data.period === 'year') return String(start.getUTCFullYear())
  if (data.period === 'month') return `${monthName.format(start)} ${start.getUTCFullYear()}`
  return `${dayLabel(start)}.${data.date_from.slice(5, 7)} – ${dayLabel(fromKey(data.date_to))}.${data.date_to.slice(5, 7)}`
}

/** «Дашборд» за макетом «07»: ключові числа, графіки й останні прийоми. */
export default function AdminDashboard() {
  const [period, setPeriod] = useState<api.Period>('month')
  const [data, setData] = useState<api.Dashboard | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api
      .fetchDashboard(period)
      .then((result) => !cancelled && (setData(result), setError('')))
      .catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [period])

  if (!data) return <p className={error ? 'error' : 'muted'}>{error || 'Завантаження…'}</p>

  const { totals } = data
  const note = (change: number | null) =>
    change === null ? undefined : { text: `${signed(change)} до ${PREVIOUS[data.period]}`, good: change >= 0 }

  return (
    <div className="page a-dashboard">
      <div className="a-top">
        <h1 className="display page-title a-title">{title(data)}</h1>
        <div className="segmented a-period" role="group" aria-label="Період">
          {PERIODS.map(([value, label]) => (
            <button key={value} aria-pressed={period === value} onClick={() => setPeriod(value)}>{label}</button>
          ))}
        </div>
      </div>
      {error && <p className="small error" role="alert">{error}</p>}

      <div className="a-kpis">
        <Kpi value={String(data.today_appointments)} label="прийомів сьогодні" />
        <Kpi value={String(totals.appointments)} label={`прийомів ${WORD[data.period]}`} note={note(data.appointments_change)} />
        <Kpi value={String(data.new_patients)} label={plural(data.new_patients, 'новий пацієнт', 'нових пацієнти', 'нових пацієнтів')} />
        <Kpi value={price(totals.revenue)} label="дохід" note={note(data.revenue_change)} />
        <Kpi
          value={percent(totals.no_show_rate)}
          label="неявок"
          note={totals.no_show_rate === null ? undefined : { text: `${totals.no_show} з ${totals.completed + totals.no_show}`, good: false }}
          accent
        />
      </div>

      <section className="a-section">
        <div className="a-section-head">
          <h2 className="block-title">Прийоми по {data.granularity === 'month' ? 'місяцях' : 'днях'}</h2>
          <span className="small muted">{totals.appointments} {plural(totals.appointments, 'прийом', 'прийоми', 'прийомів')} без скасованих</span>
        </div>
        <AppointmentBars series={data.series} granularity={data.granularity} weekdays={data.period === 'week'} />
      </section>

      <div className="a-two">
        <section className="a-section">
          <h2 className="block-title">Популярні послуги</h2>
          <ServiceMeters rows={data.services} />
        </section>
        <section className="a-section">
          <h2 className="block-title">Завантаженість лікарів</h2>
          <VetMeters rows={data.vets} />
        </section>
      </div>

      <section className="a-section">
        <h2 className="block-title">Нагадування</h2>
        <div className="a-kpis a-kpis-small">
          <Kpi value={String(data.reminders_sent)} label={plural(data.reminders_sent, 'нагадування надіслано', 'нагадування надіслано', 'нагадувань надіслано')} note={note(data.reminders_change)} />
          <Kpi value={String(data.reminders_failed)} label="помилок доставки" accent={data.reminders_failed > 0} />
        </div>
      </section>

      <section className="a-section">
        <div className="a-section-head">
          <h2 className="block-title">Останні прийоми</h2>
          <Link className="a-more small" to="/admin/appointments">
            Усі прийоми
            <img src={chevron} alt="" width={16} height={16} />
          </Link>
        </div>
        <div className="a-row a-head small muted" style={COLUMNS} aria-hidden="true">
          <span>Дата і час</span>
          <span>Тварина</span>
          <span>Власник</span>
          <span>Лікар</span>
          <span>Послуга</span>
          <span>Статус</span>
        </div>
        <ul className="lined">
          {data.recent.map((item) => {
            const start = new Date(item.starts_at)
            return (
              <li key={item.id}>
                <div className="a-row" style={COLUMNS}>
                  <span className="small">{fullDate(start)} · {timeLabel(start)}</span>
                  <strong className="small">{item.pet_name}</strong>
                  <span className="small" data-label="Власник">{item.owner_name}</span>
                  <span className="small" data-label="Лікар">{item.vet_name}</span>
                  <span className="small" data-label="Послуга">{item.service_name ?? '—'}</span>
                  <span><StatusTag status={item.status} /></span>
                </div>
              </li>
            )
          })}
        </ul>
        {data.recent.length === 0 && <p className="muted">Прийомів ще немає.</p>}
      </section>
    </div>
  )
}

function Kpi({ value, label, note, accent }: { value: string; label: string; note?: { text: string; good: boolean }; accent?: boolean }) {
  return (
    <div className="a-kpi">
      <span className={`display a-kpi-value${accent ? ' accent' : ''}`}>{value}</span>
      <strong>{label}</strong>
      {note && <span className={`small ${note.good ? 'a-good' : 'muted'}`}>{note.text}</span>}
    </div>
  )
}
