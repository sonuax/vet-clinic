import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import * as api from '../../api/admin'
import chevron from '../../assets/chevron.svg'
import clipboard from '../../assets/plan-save.svg'
import { StatusTag } from '../../components/admin/StatusTag'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { dayKey, dayLabel, fromKey, fullDate, initials, monthLabel, plural, price, timeLabel, weekdayLabel } from '../owner/schedule'

const PERIODS: [api.Period, string][] = [
  ['week', 'Тиждень'],
  ['month', 'Місяць'],
  ['year', 'Рік'],
]
const WORD = { week: 'за тиждень', month: 'за місяць', year: 'за рік' }
const PREVIOUS = { week: 'минулого тижня', month: 'минулого місяця', year: 'минулого року' }
const COLUMNS = { '--cols': '150px minmax(0,1fr) minmax(0,1.2fr) minmax(0,1.2fr) minmax(0,1.2fr) 130px' } as React.CSSProperties
const monthName = new Intl.DateTimeFormat('uk-UA', { month: 'long', timeZone: 'UTC' })

const percent = (value: number | null) => (value === null ? '—' : `${value.toLocaleString('uk-UA')}%`)
const signed = (value: number) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toLocaleString('uk-UA')}%`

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
  const peak = Math.max(1, ...data.series.map((point) => point.appointments))
  const current = data.granularity === 'month' ? dayKey(new Date()).slice(0, 7) : dayKey(new Date())
  const topService = Math.max(1, ...data.services.map((row) => row.appointments))
  const topVet = Math.max(1, ...data.vets.map((row) => row.appointments))
  const allVets = data.vets.reduce((sum, row) => sum + row.appointments, 0)
  const labelEvery = data.series.length > 12 ? 5 : 1

  return (
    <div className="page a-dashboard">
      <div className="a-top">
        <h1 className="display page-title a-title">{title(data)}</h1>
        <div className="segmented a-period" role="group" aria-label="Період">
          {PERIODS.map(([value, label]) => (
            <button key={value} aria-pressed={period === value} onClick={() => setPeriod(value)}>{label}</button>
          ))}
        </div>
        <Link className="btn btn-primary" to={`/admin/reports?from=${data.date_from}&to=${data.date_to}`}>
          <img src={clipboard} alt="" width={18} height={18} />
          Експорт звіту
        </Link>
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
        <div className="a-bars" role="img" aria-label={`Прийоми по ${data.granularity === 'month' ? 'місяцях' : 'днях'}`}>
          {data.series.map((point, index) => {
            const date = fromKey(point.date)
            const key = data.granularity === 'month' ? point.date.slice(0, 7) : point.date
            const showValue = data.series.length <= 12 || point.appointments === peak
            const label = data.granularity === 'month' ? monthLabel(date) : data.period === 'week' ? `${weekdayLabel(date)} ${dayLabel(date)}` : dayLabel(date)
            return (
              <div key={point.date} className="a-bar-col" title={`${fullDate(date)}: ${point.appointments}`}>
                <b className={showValue && point.appointments ? undefined : 'a-hidden'}>{point.appointments}</b>
                <span className="a-bar-area">
                  <span
                    className={`a-bar${key === current ? ' now' : ''}${point.appointments ? '' : ' empty'}`}
                    style={{ height: `${(point.appointments / peak) * 100}%` }}
                  />
                </span>
                <span className={`a-bar-label small muted${index % labelEvery ? ' a-hidden' : ''}`}>{label}</span>
              </div>
            )
          })}
        </div>
      </section>

      <div className="a-two">
        <section className="a-section">
          <h2 className="block-title">Популярні послуги</h2>
          {data.services.length === 0 && <p className="muted">За цей період прийомів немає.</p>}
          {data.services.map((row) => (
            <div key={row.service_id ?? 'none'} className="a-meter">
              <div className="a-meter-line small">
                <strong>{row.name}</strong>
                <span className="muted">{row.appointments} · {percent(row.share)}</span>
              </div>
              <span className="a-track"><span style={{ width: `${(row.appointments / topService) * 100}%` }} /></span>
            </div>
          ))}
        </section>
        <section className="a-section">
          <h2 className="block-title">Завантаженість лікарів</h2>
          {data.vets.length === 0 && <p className="muted">Лікарів немає.</p>}
          {data.vets.map((row) => (
            <div key={row.vet_id} className="a-vet">
              <span className="a-avatar">{initials(row.full_name)}</span>
              <div className="a-meter">
                <div className="a-meter-line small">
                  <strong>{row.full_name}</strong>
                  <span className="muted">{row.appointments} {plural(row.appointments, 'прийом', 'прийоми', 'прийомів')} · неявки {percent(row.no_show_rate)}</span>
                </div>
                <span className="a-track"><span style={{ width: `${(row.appointments / topVet) * 100}%` }} /></span>
              </div>
              <strong className="a-share">{allVets ? percent(Math.round((row.appointments * 100) / allVets)) : '—'}</strong>
            </div>
          ))}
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
