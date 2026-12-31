import type * as api from '../../api/admin'
import { dayKey, dayLabel, fromKey, fullDate, initials, monthLabel, plural, weekdayLabel } from '../../pages/owner/schedule'

/** Графіки звітів адміністратора: однакові в «Аналітиці» й у друкованому звіті (`ReportPrintPage`). */

export const percent = (value: number | null) => (value === null ? '—' : `${value.toLocaleString('uk-UA')}%`)
export const signed = (value: number) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toLocaleString('uk-UA')}%`

interface BarsProps {
  series: api.Dashboard['series']
  granularity: api.Dashboard['granularity']
  /** підписи «пн 21» замість «21» (тиждень) */
  weekdays: boolean
  /** текст замість графіка, коли прийомів немає; без нього показуються порожні стовпчики */
  empty?: string
}

export function AppointmentBars({ series, granularity, weekdays, empty }: BarsProps) {
  const name = `Прийоми по ${granularity === 'month' ? 'місяцях' : 'днях'}`
  if (empty && series.every((point) => point.appointments === 0)) return <p className="muted a-empty">{empty}</p>
  const peak = Math.max(1, ...series.map((point) => point.appointments))
  const current = granularity === 'month' ? dayKey(new Date()).slice(0, 7) : dayKey(new Date())
  const labelEvery = series.length > 12 ? 5 : 1
  return (
    <div className="a-bars" role="img" aria-label={name}>
      {series.map((point, index) => {
        const date = fromKey(point.date)
        const key = granularity === 'month' ? point.date.slice(0, 7) : point.date
        const showValue = series.length <= 12 || point.appointments === peak
        const label = granularity === 'month' ? monthLabel(date) : weekdays ? `${weekdayLabel(date)} ${dayLabel(date)}` : dayLabel(date)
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
  )
}

export function ServiceMeters({ rows, empty = 'За цей період прийомів немає.' }: { rows: api.ServiceRow[]; empty?: string }) {
  if (rows.length === 0) return <p className="muted a-empty">{empty}</p>
  const top = Math.max(1, ...rows.map((row) => row.appointments))
  return (
    <>
      {rows.map((row) => (
        <div key={row.service_id ?? 'none'} className="a-meter">
          <div className="a-meter-line small">
            <strong>{row.name}</strong>
            <span className="muted">{row.appointments} · {percent(row.share)}</span>
          </div>
          <span className="a-track"><span style={{ width: `${(row.appointments / top) * 100}%` }} /></span>
        </div>
      ))}
    </>
  )
}

interface VetProps {
  rows: api.VetRow[]
  empty?: string
  /** показати `empty`, і коли лікарі є, але прийомів у них немає (друкований звіт) */
  hideIdle?: boolean
}

export function VetMeters({ rows, empty = 'Лікарів немає.', hideIdle = false }: VetProps) {
  const all = rows.reduce((sum, row) => sum + row.appointments, 0)
  if (rows.length === 0 || (hideIdle && all === 0)) return <p className="muted a-empty">{empty}</p>
  const top = Math.max(1, ...rows.map((row) => row.appointments))
  return (
    <>
      {rows.map((row) => (
        <div key={row.vet_id} className="a-vet">
          <span className="a-avatar">{initials(row.full_name)}</span>
          <div className="a-meter">
            <div className="a-meter-line small">
              <strong>{row.full_name}</strong>
              <span className="muted">{row.appointments} {plural(row.appointments, 'прийом', 'прийоми', 'прийомів')} · неявки {percent(row.no_show_rate)}</span>
            </div>
            <span className="a-track"><span style={{ width: `${(row.appointments / top) * 100}%` }} /></span>
          </div>
          <strong className="a-share">{all ? percent(Math.round((row.appointments * 100) / all)) : '—'}</strong>
        </div>
      ))}
    </>
  )
}
