import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import * as api from '../../api/admin'
import { SortHeader, type SortColumn } from '../../components/admin/SortHeader'
import { sortRows, type Sort } from '../../components/admin/sorting'
import '../../styles/admin.css'
import '../../styles/owner.css'
import '../../styles/pages.css'
import { addDays, dayKey, fromKey, number, plural, price } from '../owner/schedule'

const VET_COLUMNS = { '--cols': 'minmax(0,2fr) repeat(3, minmax(0,1fr)) minmax(0,1.2fr)' } as React.CSSProperties
const SERVICE_COLUMNS = { '--cols': 'minmax(0,2fr) repeat(3, minmax(0,1fr))' } as React.CSSProperties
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
const percent = (value: number | null) => (value === null ? '—' : `${value.toLocaleString('uk-UA')}%`)

const PRESETS = (today: string): [string, string, string][] => {
  const monthStart = `${today.slice(0, 8)}01`
  const previousEnd = addDays(monthStart, -1)
  return [
    ['Цей місяць', monthStart, today],
    ['Минулий місяць', `${previousEnd.slice(0, 8)}01`, previousEnd],
    ['Цей рік', `${today.slice(0, 4)}-01-01`, today],
  ]
}

/** «Звіти»: прийоми, дохід, неявки й лікарі за період; експорт у CSV. */
export default function ReportsPage() {
  const today = dayKey(new Date())
  const [params, setParams] = useSearchParams()
  const from = params.get('from') ?? `${today.slice(0, 8)}01`
  const to = params.get('to') ?? today
  const [data, setData] = useState<api.Summary | null>(null)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [vetSort, setVetSort] = useState<Sort<VetKey> | null>(null)
  const [serviceSort, setServiceSort] = useState<Sort<ServiceKey> | null>(null)
  const valid = /^\d{4}-\d{2}-\d{2}$/.test(from) && /^\d{4}-\d{2}-\d{2}$/.test(to) && from <= to

  useEffect(() => {
    if (!valid) return
    let cancelled = false
    api
      .fetchSummary(from, to)
      .then((result) => !cancelled && (setData(result), setError('')))
      .catch((err) => !cancelled && setError(err.message))
    return () => {
      cancelled = true
    }
  }, [from, to, valid])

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

  const totals = data?.totals

  return (
    <div className="page">
      <div className="block-head">
        <h1 className="display page-title">Звіти</h1>
        <div className="a-head-actions">
          <button className="btn btn-primary" disabled={!valid || exporting} onClick={exportCsv}>
            {exporting ? 'Формую файл…' : 'Завантажити CSV'}
          </button>
          {/* rel="opener": нова вкладка отримує копію sessionStorage, тож вхід без «Запам'ятати» теж працює */}
          {valid ? (
            <a className="btn btn-secondary" href={`/admin/reports/print?from=${from}&to=${to}`} target="_blank" rel="opener">
              Завантажити PDF
            </a>
          ) : (
            <button className="btn btn-secondary" disabled>Завантажити PDF</button>
          )}
        </div>
      </div>
      <div className="a-filters">
        <label className="field">
          З
          <input type="date" value={from} max={to} onChange={(e) => e.target.value && set({ from: e.target.value })} />
        </label>
        <label className="field">
          По
          <input type="date" value={to} min={from} onChange={(e) => e.target.value && set({ to: e.target.value })} />
        </label>
        <span className="filters">
          {PRESETS(today).map(([label, start, end]) => (
            <button key={label} className="filter" aria-pressed={from === start && to === end} onClick={() => set({ from: start, to: end })}>
              {label}
            </button>
          ))}
        </span>
      </div>
      {!valid && <p className="small error" role="alert">Оберіть період: початок не пізніше за кінець.</p>}
      {error && <p className="small error" role="alert">{error}</p>}
      {!data || !totals ? (
        !error && <p className="muted">Завантаження…</p>
      ) : (
        <>
          <p className="muted">
            {fromKey(data.date_from).toLocaleDateString('uk-UA')} — {fromKey(data.date_to).toLocaleDateString('uk-UA')}. Прийоми без скасованих, дохід лише із завершених.
          </p>
          <div className="a-kpis">
            <Figure value={String(totals.appointments)} label={plural(totals.appointments, 'прийом', 'прийоми', 'прийомів')} note={`${totals.completed} завершено · ${totals.scheduled} попереду`} />
            <Figure value={price(totals.revenue)} label="дохід" />
            <Figure value={String(totals.no_show)} label={plural(totals.no_show, 'неявка', 'неявки', 'неявок')} note={`${percent(totals.no_show_rate)} від відбулися`} accent />
            <Figure value={String(totals.cancelled)} label="скасовано" />
          </div>
          <section>
            <h2 className="block-title">Лікарі</h2>
            <SortHeader columns={VET_SORT} sort={vetSort} onSort={setVetSort} style={VET_COLUMNS} />
            <ul className="lined">
              {sortRows(data.vets, vetSort, vetValue).map((vet) => (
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
            {data.vets.length === 0 && <p className="muted">Лікарів немає.</p>}
          </section>
          <section>
            <h2 className="block-title">Послуги</h2>
            <SortHeader columns={SERVICE_SORT} sort={serviceSort} onSort={setServiceSort} style={SERVICE_COLUMNS} />
            <ul className="lined">
              {sortRows(data.services, serviceSort, serviceValue).map((service) => (
                <li key={service.service_id ?? 'none'}>
                  <div className="a-row" style={SERVICE_COLUMNS}>
                    <strong>{service.name}</strong>
                    <span data-label="Прийоми">{service.appointments}</span>
                    <span data-label="Частка">{number(String(service.share))}%</span>
                    <span data-label="Дохід">{price(service.revenue)}</span>
                  </div>
                </li>
              ))}
            </ul>
            {data.services.length === 0 && <p className="muted">За цей період прийомів немає.</p>}
          </section>
        </>
      )}
    </div>
  )
}

function Figure({ value, label, note, accent }: { value: string; label: string; note?: string; accent?: boolean }) {
  return (
    <div className="a-kpi">
      <span className={`display a-kpi-value${accent ? ' accent' : ''}`}>{value}</span>
      <strong>{label}</strong>
      {note && <span className="small muted">{note}</span>}
    </div>
  )
}
