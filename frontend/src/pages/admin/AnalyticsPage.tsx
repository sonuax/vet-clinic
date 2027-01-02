import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import * as api from '../../api/admin'
import chevron from '../../assets/chevron.svg'
import { AppointmentBars, ServiceMeters, VetMeters, percent, signed } from '../../components/admin/ReportCharts'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortRows, type Sort } from '../../components/admin/sorting'
import { StatusTag } from '../../components/admin/StatusTag'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { addDays, dayKey, fromKey, fullDate, number, plural, price, timeLabel } from '../owner/schedule'
import { change, loadReport, periodName, type Report } from './reportData'
import { daysText } from '../../components/hospital'

const KEY = /^\d{4}-\d{2}-\d{2}$/
const PREVIOUS = { week: 'минулого тижня', month: 'минулого місяця', year: 'минулого року' }
const ONLY_PERIODS = 'рахуються лише за тиждень, місяць чи рік'

const VET_COLUMNS = { '--cols': 'minmax(0,2fr) repeat(3, minmax(0,1fr)) minmax(0,1.2fr)' } as React.CSSProperties
const SERVICE_COLUMNS = { '--cols': 'minmax(0,2fr) repeat(3, minmax(0,1fr))' } as React.CSSProperties
const RECENT_COLUMNS = { '--cols': '150px minmax(0,1fr) minmax(0,1.2fr) minmax(0,1.2fr) minmax(0,1.2fr) 170px' } as React.CSSProperties
type VetKey = 'name' | 'appointments' | 'completed' | 'no_show' | 'revenue'
type ServiceKey = 'name' | 'appointments' | 'share' | 'revenue'
const VET_SORT: SortColumn<VetKey>[] = [
  { key: 'name', label: 'Лікар' },
  { key: 'appointments', label: 'Прийоми' },
  { key: 'completed', label: 'Завершено' },
  { key: 'no_show', label: 'Неявки' },
  { key: 'revenue', label: 'Дохід' },
]
const SERVICE_SORT: SortColumn<ServiceKey>[] = [
  { key: 'name', label: 'Послуга' },
  { key: 'appointments', label: 'Прийоми' },
  { key: 'share', label: 'Частка' },
  { key: 'revenue', label: 'Дохід' },
]
const vetValue = (vet: api.VetRow, key: VetKey) => (key === 'name' ? vet.full_name : key === 'revenue' ? Number(vet.revenue) : vet[key])
const serviceValue = (service: api.ServiceRow, key: ServiceKey) =>
  key === 'name' ? service.name : key === 'revenue' ? Number(service.revenue) : service[key]

interface Preset {
  label: string
  from: string
  to: string
  /** період дашборда, якщо дати збігаються з ним (як `reports._period` на бекенді) */
  period?: api.Period
}

/** Швидкий вибір: поточні тиждень, місяць і рік — повністю, як на дашборді; минулий місяць — як у звітах. */
export function presets(today: string): Preset[] {
  const weekStart = addDays(today, -((fromKey(today).getUTCDay() + 6) % 7))
  const monthStart = `${today.slice(0, 7)}-01`
  const monthEnd = addDays(`${addDays(monthStart, 31).slice(0, 7)}-01`, -1)
  const previousEnd = addDays(monthStart, -1)
  return [
    { label: 'Цей тиждень', from: weekStart, to: addDays(weekStart, 6), period: 'week' },
    { label: 'Цей місяць', from: monthStart, to: monthEnd, period: 'month' },
    { label: 'Минулий місяць', from: `${previousEnd.slice(0, 7)}-01`, to: previousEnd },
    { label: 'Цей рік', from: `${today.slice(0, 4)}-01-01`, to: `${today.slice(0, 4)}-12-31`, period: 'year' },
  ]
}

interface Data {
  report: Report
  /** прийоми сьогодні й останні прийоми від періоду не залежать: для довільних дат — з дашборда за тиждень */
  dashboard: api.Dashboard
}

/** «Аналітика»: один період для карток, графіків і таблиць; CSV і PDF за ним же. */
export default function AnalyticsPage() {
  const today = dayKey(new Date())
  const quick = presets(today)
  const [params, setParams] = useSearchParams()
  const from = params.get('from') ?? quick[1].from
  const to = params.get('to') ?? quick[1].to
  const valid = KEY.test(from) && KEY.test(to) && from <= to
  const period = quick.find((item) => item.from === from && item.to === to)?.period
  const [data, setData] = useState<Data | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [vetSort, setVetSort] = useState<Sort<VetKey> | null>(null)
  const [serviceSort, setServiceSort] = useState<Sort<ServiceKey> | null>(null)

  useEffect(() => {
    if (!valid) return
    let cancelled = false
    setLoading(true)
    Promise.all([loadReport(period ? { period } : { from, to }), period ? null : api.fetchDashboard('week')])
      .then(([report, week]) => !cancelled && (setData({ report, dashboard: report.dashboard ?? week! }), setError('')))
      .catch((err) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [from, to, valid, period])

  const set = (patch: { from?: string; to?: string }) =>
    setParams({ from: patch.from ?? from, to: patch.to ?? to }, { replace: true })

  async function exportCsv() {
    setExporting(true)
    setError('')
    try {
      await api.downloadSummary(from, to)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося сформувати файл')
    } finally {
      setExporting(false)
    }
  }

  const printUrl = `/admin/reports/print?${period ? `period=${period}` : `from=${from}&to=${to}`}`

  return (
    <div className="page a-dashboard" aria-busy={loading}>
      <div className="block-head">
        <h1 className="display page-title">Аналітика</h1>
        <div className="a-head-actions">
          <button className="btn btn-primary" disabled={!valid || exporting} onClick={exportCsv}>
            {exporting ? 'Формую файл…' : 'Завантажити CSV'}
          </button>
          {/* rel="opener": нова вкладка отримує копію sessionStorage, тож вхід без «Запам'ятати» теж працює */}
          {valid ? (
            <a className="btn btn-secondary" href={printUrl} target="_blank" rel="opener">
              Завантажити PDF
            </a>
          ) : (
            <button className="btn btn-secondary" disabled>Завантажити PDF</button>
          )}
        </div>
      </div>
      <div className="a-filters" role="group" aria-label="Період">
        <label className="field">
          З
          <input type="date" value={from} max={to} onChange={(e) => e.target.value && set({ from: e.target.value })} />
        </label>
        <label className="field">
          По
          <input type="date" value={to} min={from} onChange={(e) => e.target.value && set({ to: e.target.value })} />
        </label>
        <span className="filters">
          {quick.map((item) => (
            <button key={item.label} className="filter" aria-pressed={from === item.from && to === item.to} onClick={() => set(item)}>
              {item.label}
            </button>
          ))}
        </span>
      </div>
      {!valid && <p className="small error" role="alert">Оберіть період: початок не пізніше за кінець.</p>}
      {error && <p className="small error" role="alert">{error}</p>}
      {!data ? (
        !error && valid && <p className="muted">Завантаження…</p>
      ) : (
        <Content data={data} period={period} sorts={{ vetSort, setVetSort, serviceSort, setServiceSort }} />
      )}
    </div>
  )
}

interface Sorts {
  vetSort: Sort<VetKey> | null
  setVetSort: (sort: Sort<VetKey> | null) => void
  serviceSort: Sort<ServiceKey> | null
  setServiceSort: (sort: Sort<ServiceKey> | null) => void
}

function Content({ data, period, sorts }: { data: Data; period?: api.Period; sorts: Sorts }) {
  const { report, dashboard } = data
  const { summary, previous } = report
  const { totals } = summary
  // дашборд за цей самий період: лише тоді є нагадування й нові пацієнти
  const same = report.dashboard
  const versus = period ? PREVIOUS[period] : 'попереднього періоду'
  const note = (value: number | null) => (value === null ? undefined : { text: `${signed(value)} до ${versus}`, good: value >= 0 })

  return (
    <>
      <p className="muted">
        {periodName(report.from, report.to)}: {fullDate(fromKey(report.from))} — {fullDate(fromKey(report.to))}. Прийоми без скасованих, дохід лише із завершених.
      </p>

      <div className="a-kpis a-six">
        <Kpi value={String(dashboard.today_appointments)} label="прийомів сьогодні" />
        <Kpi
          value={String(totals.appointments)}
          label={`${plural(totals.appointments, 'прийом', 'прийоми', 'прийомів')} за період`}
          notes={[note(change(totals.appointments, previous.appointments)), { text: `${totals.completed} завершено · ${totals.scheduled} попереду` }]}
        />
        <Kpi
          value={report.newPatients === null ? '—' : String(report.newPatients)}
          label={report.newPatients === null ? 'нових пацієнтів' : plural(report.newPatients, 'новий пацієнт', 'нових пацієнти', 'нових пацієнтів')}
          notes={report.newPatients === null ? [{ text: ONLY_PERIODS }] : []}
        />
        <Kpi
          value={price(totals.revenue)}
          label="дохід"
          notes={[
            note(change(Number(totals.revenue), Number(previous.revenue))),
            Number(totals.hospital_revenue) > 0 ? { text: `з них стаціонар ${price(totals.hospital_revenue)}` } : undefined,
          ]}
        />
        <Kpi
          value={percent(totals.no_show_rate)}
          label="неявок"
          notes={[totals.no_show_rate === null ? undefined : { text: `${totals.no_show} з ${totals.completed + totals.no_show}` }]}
          accent
        />
        <Kpi value={String(totals.cancelled)} label="скасовано" />
      </div>

      <section className="a-section">
        <div className="a-section-head">
          <h2 className="block-title">Прийоми по {report.granularity === 'month' ? 'місяцях' : 'днях'}</h2>
          <span className="small muted">{totals.appointments} {plural(totals.appointments, 'прийом', 'прийоми', 'прийомів')} без скасованих</span>
        </div>
        <AppointmentBars series={report.series} granularity={report.granularity} weekdays={period === 'week'} />
      </section>

      <div className="a-two">
        <section className="a-section">
          <h2 className="block-title">Популярні послуги</h2>
          <ServiceMeters rows={report.topServices} />
        </section>
        <section className="a-section">
          <h2 className="block-title">Завантаженість лікарів</h2>
          <VetMeters rows={report.vets} />
        </section>
      </div>

      <section className="a-section">
        <h2 className="block-title">Стаціонар</h2>
        <div className="a-kpis a-kpis-small">
          <Kpi value={String(dashboard.hospital_now)} label="зараз у стаціонарі" />
          <Kpi
            value={price(totals.hospital_revenue)}
            label="дохід стаціонару за період"
            notes={[{ text: 'за датою виписки, уже в загальному доході' }]}
          />
        </div>
      </section>

      <section className="a-section">
        <h2 className="block-title">Нагадування</h2>
        <div className="a-kpis a-kpis-small">
          {same ? (
            <>
              <Kpi
                value={String(same.reminders_sent)}
                label={plural(same.reminders_sent, 'нагадування надіслано', 'нагадування надіслано', 'нагадувань надіслано')}
                notes={[note(same.reminders_change)]}
              />
              <Kpi value={String(same.reminders_failed)} label="помилок доставки" accent={same.reminders_failed > 0} />
            </>
          ) : (
            <>
              <Kpi value="—" label="нагадувань надіслано" notes={[{ text: ONLY_PERIODS }]} />
              <Kpi value="—" label="помилок доставки" notes={[{ text: ONLY_PERIODS }]} />
            </>
          )}
        </div>
      </section>

      <section className="a-section">
        <h2 className="block-title">Лікарі</h2>
        <SortHeader columns={VET_SORT} sort={sorts.vetSort} onSort={sorts.setVetSort} style={VET_COLUMNS} />
        <ul className="lined">
          {sortRows(summary.vets, sorts.vetSort, vetValue).map((vet) => (
            <li key={vet.vet_id}>
              <div className="a-row" style={VET_COLUMNS}>
                <strong>{vet.full_name}</strong>
                <span data-label="Прийоми">{vet.appointments}</span>
                <span data-label="Завершено">{vet.completed}</span>
                <span data-label="Неявки">{vet.no_show} · {percent(vet.no_show_rate)}</span>
                <span data-label="Дохід">{price(vet.revenue)}</span>
              </div>
            </li>
          ))}
        </ul>
        {summary.vets.length === 0 && <p className="muted">Лікарів немає.</p>}
      </section>

      <section className="a-section">
        <h2 className="block-title">Послуги</h2>
        <SortHeader columns={SERVICE_SORT} sort={sorts.serviceSort} onSort={sorts.setServiceSort} style={SERVICE_COLUMNS} />
        <ul className="lined">
          {sortRows(summary.services, sorts.serviceSort, serviceValue).map((service) => (
            <li key={service.service_id ?? 'none'}>
              <div className="a-row" style={SERVICE_COLUMNS}>
                <strong>{service.name}</strong>
                {service.days != null ? (
                  <>
                    <span data-label="Доби">{daysText(service.days)}</span>
                    <span data-label="Частка">—</span>
                  </>
                ) : (
                  <>
                    <span data-label="Прийоми">{service.appointments}</span>
                    <span data-label="Частка">{number(String(service.share))}%</span>
                  </>
                )}
                <span data-label="Дохід">{price(service.revenue)}</span>
              </div>
            </li>
          ))}
        </ul>
        {summary.services.length === 0 && <p className="muted">За цей період прийомів немає.</p>}
      </section>

      <section className="a-section">
        <div className="a-section-head">
          <h2 className="block-title">Останні прийоми</h2>
          <Link className="a-more small" to="/admin/appointments">
            Усі прийоми
            <img src={chevron} alt="" width={16} height={16} />
          </Link>
        </div>
        <div className="a-row a-head small muted" style={RECENT_COLUMNS} aria-hidden="true">
          <span>Дата і час</span>
          <span>Тварина</span>
          <span>Власник</span>
          <span>Лікар</span>
          <span>Послуга</span>
          <span>Статус</span>
        </div>
        <ul className="lined">
          {dashboard.recent.map((item) => {
            const start = new Date(item.starts_at)
            return (
              <li key={item.id}>
                <div className="a-row" style={RECENT_COLUMNS}>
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
        {dashboard.recent.length === 0 && <p className="muted">Прийомів ще немає.</p>}
      </section>
    </>
  )
}

type Note = { text: string; good?: boolean } | undefined

function Kpi({ value, label, notes = [], accent }: { value: string; label: string; notes?: Note[]; accent?: boolean }) {
  return (
    <div className="a-kpi">
      <span className={`display a-kpi-value${accent ? ' accent' : ''}`}>{value}</span>
      <strong>{label}</strong>
      {notes.filter(Boolean).map((note) => (
        <span key={note!.text} className={`small ${note!.good ? 'a-good' : 'muted'}`}>{note!.text}</span>
      ))}
    </div>
  )
}
