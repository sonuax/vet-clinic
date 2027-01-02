import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AppointmentBars, ServiceMeters, VetMeters, percent, signed } from '../../components/admin/ReportCharts'
import paw from '../../assets/logo-paw.svg'
import { useAuth } from '../../context/AuthContext'
import '../../styles/admin.css'
import '../../styles/report.css'
import { fromKey, fullDate, number, plural, price, timeLabel } from '../owner/schedule'
import { change, daysIn, documentTitle, loadReport, parseSource, periodName, type Report } from './reportData'
import { daysText } from '../../components/hospital'

const NO_DATA = 'Немає даних'

/**
 * Поля сторінки 14 мм дає `@page`: так кожна сторінка має відступи, а колонтитули браузера (якщо їх не вимкнули)
 * стоять у полях. Правило в компоненті, а не в CSS, бо стилі зібрані в один файл і інакше діяли б на всі сторінки.
 */
const PAGE_RULE = '@page { size: A4; margin: 14mm; }'

/**
 * `/admin/reports/print?period=…` або `?from=&to=`: звіт на аркуш A4 без шапки й вкладок кабінету.
 * Коли дані, шрифти й графіки відмальовано, сам відкриває діалог друку («Зберегти як PDF»).
 */
export default function ReportPrintPage() {
  const [params] = useSearchParams()
  const { user } = useAuth()
  const source = useMemo(() => parseSource(params), [params])
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  const [createdAt] = useState(() => new Date())

  useEffect(() => {
    if (!source) return
    let cancelled = false
    loadReport(source)
      .then((result) => !cancelled && setReport(result))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : 'Не вдалося сформувати звіт'))
    return () => {
      cancelled = true
    }
  }, [source])

  useEffect(() => {
    if (!report) return
    const before = document.title
    document.title = documentTitle(report.from, report.to)
    return () => {
      document.title = before
    }
  }, [report])

  // друк лише після шрифтів і двох кадрів — графіки вже мають розміри; повторний ефект StrictMode скасовує перший
  useEffect(() => {
    if (!report) return
    let cancelled = false
    document.fonts.ready.then(() =>
      requestAnimationFrame(() => requestAnimationFrame(() => !cancelled && window.print())),
    )
    return () => {
      cancelled = true
    }
  }, [report])

  if (!source) return <p className="r-message error" role="alert">Неправильний період звіту.</p>
  if (!report) return <p className={`r-message ${error ? 'error' : 'muted'}`} role={error ? 'alert' : undefined}>{error || 'Формуємо звіт…'}</p>

  const { summary, previous } = report
  const totals = summary.totals
  const created = `${fullDate(createdAt)}, ${timeLabel(createdAt)}`
  const range = `${fullDate(fromKey(report.from))} – ${fullDate(fromKey(report.to))}`
  const previousRange = `${fullDate(fromKey(report.previousFrom))} – ${fullDate(fromKey(report.previousTo))}`
  const vetsActive = summary.vets.some((vet) => vet.appointments || vet.completed || vet.no_show)
  const all = totals.appointments + totals.cancelled
  const notes = {
    appointments: trend(change(totals.appointments, previous.appointments)),
    revenue: trend(change(Number(totals.revenue), Number(previous.revenue))),
    noShow: points(totals.no_show_rate, previous.no_show_rate),
  }
  const comparable = Object.values(notes).some(Boolean)

  return (
    <div className="r-page">
      <style>{PAGE_RULE}</style>
      <div className="r-toolbar">
        <span className="small muted">У діалозі друку оберіть «Зберегти як PDF».</span>
        <button className="btn btn-primary" onClick={() => window.print()}>Друкувати / зберегти PDF</button>
      </div>
      <p className="r-screen-hint small muted">
        Щоб прибрати назву й дату браузера вгорі та внизу сторінки, вимкніть у вікні друку «Колонтитули» (Chrome) або «Друкувати колонтитули» (Safari).
      </p>

      {/* стиль блоку «Кабінет» лендингу: той самий фон, підпис-рубрика й заголовок */}
      <header className="r-head">
        <p className="r-label">
          <span className="logo-mark r-mark"><img src={paw} alt="" /></span>
          VetConnect · Ветеринарна клініка у Львові
        </p>
        <h1 className="display r-title">Звіт за {periodName(report.from, report.to)}</h1>
        <dl className="r-meta">
          <div>
            <dt>Період</dt>
            <dd>{range}</dd>
          </div>
          <div>
            <dt>Сформовано</dt>
            <dd>{created}</dd>
          </div>
          <div>
            <dt>Адміністратор</dt>
            <dd>{user?.full_name}</dd>
          </div>
        </dl>
      </header>

      <section className="r-kpis" aria-label="Ключові показники">
        <Card
          label="Прийоми"
          value={String(totals.appointments)}
          note={notes.appointments}
          hint="без скасованих"
        />
        <Card
          label="Нові пацієнти"
          value={report.newPatients === null ? '—' : String(report.newPatients)}
          hint={report.newPatients === null ? 'рахуються лише за тиждень, місяць чи рік' : 'тварини, додані за період'}
        />
        <Card label="Дохід" value={price(totals.revenue)} note={notes.revenue} hint={Number(totals.hospital_revenue) > 0 ? `завершені прийоми й стаціонар (${price(totals.hospital_revenue)})` : "лише завершені"} />
        <Card
          label="Частка неявок"
          value={percent(totals.no_show_rate)}
          note={notes.noShow}
          hint={totals.no_show_rate === null ? 'прийоми ще не відбулися' : `${totals.no_show} з ${totals.completed + totals.no_show}`}
          accent
        />
      </section>
      {/* одне речення замість «немає даних для порівняння» в кожній картці */}
      <p className="r-compare small muted">
        {comparable
          ? `Зміна — відносно попереднього періоду: ${previousRange}.`
          : `Порівняння недоступне: за попередній період (${previousRange}) даних немає.`}
      </p>

      <section className="r-block">
        <div className="r-block-head">
          <h2>Прийоми по {report.granularity === 'month' ? 'місяцях' : 'днях'}</h2>
          <span className="small muted">{totals.appointments} {plural(totals.appointments, 'прийом', 'прийоми', 'прийомів')} без скасованих</span>
        </div>
        <AppointmentBars
          series={report.series}
          granularity={report.granularity}
          weekdays={report.granularity === 'day' && daysIn(report.from, report.to) <= 7}
          empty={NO_DATA}
        />
      </section>

      <div className="r-two">
        <section className="r-block">
          <h2>Популярні послуги</h2>
          <ServiceMeters rows={report.topServices} empty={NO_DATA} />
        </section>
        <section className="r-block">
          <h2>Завантаженість лікарів</h2>
          <VetMeters rows={report.vets} empty={NO_DATA} hideIdle />
        </section>
      </div>

      <section className="r-block r-plain">
        <h2>Лікарі</h2>
        <table className="r-table">
          <thead>
            <tr>
              <th>Лікар</th>
              <th>Прийоми</th>
              <th>Завершено</th>
              <th>Неявки</th>
              <th>Неявки, %</th>
              <th>Дохід, грн</th>
            </tr>
          </thead>
          <tbody>
            {vetsActive ? (
              summary.vets.map((vet) => (
                <tr key={vet.vet_id}>
                  <td>{vet.full_name}</td>
                  <td>{vet.appointments}</td>
                  <td>{vet.completed}</td>
                  <td>{vet.no_show}</td>
                  <td>{percent(vet.no_show_rate)}</td>
                  <td>{number(vet.revenue)}</td>
                </tr>
              ))
            ) : (
              <Empty columns={6} />
            )}
          </tbody>
        </table>
      </section>

      <section className="r-block r-plain">
        <h2>Послуги</h2>
        <table className="r-table">
          <thead>
            <tr>
              <th>Послуга</th>
              <th>Прийоми</th>
              <th>Частка, %</th>
              <th>Дохід, грн</th>
            </tr>
          </thead>
          <tbody>
            {summary.services.length ? (
              summary.services.map((service) => (
                <tr key={service.service_id ?? 'none'}>
                  <td>{service.name}</td>
                  <td>{service.days != null ? daysText(service.days) : service.appointments}</td>
                  <td>{service.days != null ? '—' : percent(service.share)}</td>
                  <td>{number(service.revenue)}</td>
                </tr>
              ))
            ) : (
              <Empty columns={4} />
            )}
          </tbody>
        </table>
      </section>

      <section className="r-block r-plain">
        <h2>Підсумки за статусами</h2>
        <table className="r-table r-statuses">
          <thead>
            <tr>
              <th>Статус</th>
              <th>Прийоми</th>
              <th>Частка, %</th>
            </tr>
          </thead>
          <tbody>
            {all ? (
              <>
                <Status label="Завершено" value={totals.completed} all={all} />
                <Status label="Заплановано" value={totals.scheduled} all={all} />
                <Status label="Неявки" value={totals.no_show} all={all} />
                <Status label="Скасовано (власником або клінікою)" value={totals.cancelled} all={all} />
                <tr className="r-total">
                  <td>Разом без скасованих</td>
                  <td>{totals.appointments}</td>
                  <td>{percent(Math.round((totals.appointments * 1000) / all) / 10)}</td>
                </tr>
              </>
            ) : (
              <Empty columns={3} />
            )}
          </tbody>
        </table>
        <p className="small muted">Дохід за період: {price(totals.revenue)} (лише завершені прийоми).</p>
      </section>

      <footer className="r-foot small muted">Сформовано в системі VetConnect · {created}</footer>
    </div>
  )
}

const trend = (value: number | null) => (value === null ? undefined : { text: signed(value), good: value >= 0 })

/** зміна частки неявок у відсоткових пунктах; менше неявок — краще */
function points(current: number | null, before: number | null) {
  if (current === null || before === null) return undefined
  const diff = Math.round((current - before) * 10) / 10
  return { text: `${diff > 0 ? '+' : diff < 0 ? '−' : ''}${Math.abs(diff).toLocaleString('uk-UA')} в. п.`, good: diff <= 0 }
}

function Card({ label, value, note, hint, accent }: { label: string; value: string; note?: { text: string; good: boolean }; hint: string; accent?: boolean }) {
  return (
    <div className="r-card">
      <span className="small muted">{label}</span>
      <strong className={`display r-card-value${accent ? ' accent' : ''}`}>{value}</strong>
      {note && <span className={`small ${note.good ? 'r-up' : 'r-down'}`}>{note.text}</span>}
      <span className="small muted">{hint}</span>
    </div>
  )
}

function Status({ label, value, all }: { label: string; value: number; all: number }) {
  return (
    <tr>
      <td>{label}</td>
      <td>{value}</td>
      <td>{percent(Math.round((value * 1000) / all) / 10)}</td>
    </tr>
  )
}

function Empty({ columns }: { columns: number }) {
  return (
    <tr>
      <td className="r-empty muted" colSpan={columns}>{NO_DATA}</td>
    </tr>
  )
}

