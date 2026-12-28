import type { MedicalRecord } from '../../api/clinic'
import { fullDate } from '../../pages/owner/schedule'
import { axisLabel, kg, weightChange, weightPoints } from './weight'

/** «Динаміка ваги» в медкартці: уся історія виміряної ваги, незалежно від фільтра історії звернень. */
export function WeightChart({ records }: { records: MedicalRecord[] }) {
  const { points, low, high } = weightPoints(records)
  const last = points[points.length - 1]
  const change = weightChange(points)
  const kgs = points.map((point) => point.kg)
  const summary = last && [
    points.length === 1
      ? `Одне вимірювання: ${kg(last.kg)}, ${fullDate(last.date)}`
      : `Вимірювань: ${points.length}, з ${fullDate(points[0].date)} до ${fullDate(last.date)}; від ${kg(Math.min(...kgs))} до ${kg(Math.max(...kgs))}`,
    points.length > 1 && `остання ${kg(last.kg)}, ${change} від попереднього виміру`,
  ].filter(Boolean).join('; ')

  return (
    <section className="weight">
      <div className="block-head">
        <h2 className="block-title">Динаміка ваги</h2>
        {last && (
          <p className="weight-now">
            <strong>{kg(last.kg)}</strong>
            {change && <span className={`small weight-change${change === 'без змін' ? '' : change.startsWith('+') ? ' up' : ' down'}`}>{change}</span>}
          </p>
        )}
      </div>
      {!last ? (
        <p className="muted">Вагу ще не вносили.</p>
      ) : (
        <>
          <figure className="weight-chart" role="img" aria-label={`Графік ваги. ${summary}.`}>
            <div className="weight-axis">
              <span style={{ top: '10%' }}>{axisLabel(high, low, high)}</span>
              <span style={{ top: '50%' }}>{axisLabel((high + low) / 2, low, high)}</span>
              <span style={{ top: '90%' }}>{axisLabel(low, low, high)}</span>
            </div>
            <div className="weight-plot">
              <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
                {[10, 50, 90].map((y) => <line key={y} className="weight-grid" x1="0" x2="100" y1={y} y2={y} />)}
                {points.length > 1 && <polyline className="weight-line" points={points.map((p) => `${p.x},${p.y}`).join(' ')} />}
              </svg>
              {points.map((point) => (
                <span key={point.id} className="weight-dot" style={{ left: `${point.x}%`, top: `${point.y}%` }} title={`${fullDate(point.date)}: ${kg(point.kg)}`} />
              ))}
            </div>
            <div className="weight-dates">
              <span>{fullDate(points[0].date)}</span>
              {points.length > 1 && <span>{fullDate(last.date)}</span>}
            </div>
          </figure>
          <table className="sr-only">
            <caption>Вага за датами вимірювань</caption>
            <thead><tr><th scope="col">Дата</th><th scope="col">Вага</th></tr></thead>
            <tbody>
              {points.map((point) => <tr key={point.id}><td>{fullDate(point.date)}</td><td>{kg(point.kg)}</td></tr>)}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}
