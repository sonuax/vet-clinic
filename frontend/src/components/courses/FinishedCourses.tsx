import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Procedure, TreatmentPlan } from '../../api/clinic'
import rowChevron from '../../assets/row-chevron.svg'
import { courseProgress, dayKey, fromKey, longDate } from '../../pages/owner/schedule'
import { CourseWeek } from './CourseWeek'
import { stayLine } from '../owner/HospitalNote'

type Mark = 'DONE' | 'SKIPPED' | 'PLANNED'

interface Props {
  plans: TreatmentPlan[]
  procedures: Procedure[]
  vetName: (id: number) => string
  /** коли активного курсу немає, останній завершений одразу розгорнуто */
  openLatest: boolean
  saving?: number[]
  /** власник: «Змінити» відмітку щойно завершеного курсу (до 23:59 наступного дня) */
  onMark?: (id: number, status: Mark) => void
  /** лікар: посилання на сторінку плану */
  planUrl?: (plan: TreatmentPlan) => string
  /** план із посилання `#course-<id>` («Курс лікування» в «Записах»): одразу розгорнутий */
  focus?: number
}

/** Курси лікування, що мають хоч одне призначення, крім щеплень. */
export const isCourse = (plan: TreatmentPlan) => plan.prescriptions.some((item) => item.kind !== 'VACCINATION')

/** Перший і останній день курсу: за процедурами, що відбулися, інакше за призначеннями. */
function span(plan: TreatmentPlan, doses: Procedure[]) {
  const held = doses.filter((dose) => dose.status !== 'CANCELLED').map((dose) => dayKey(new Date(dose.scheduled_at)))
  if (held.length) return { start: held[0], end: held[held.length - 1] }
  const progress = courseProgress(plan.prescriptions.filter((item) => item.kind !== 'VACCINATION'))
  return { start: progress?.start ?? plan.start_date, end: progress?.end ?? plan.end_date ?? plan.start_date }
}

/** «Завершені курси»: усі COMPLETED плани від найновішого; натискання розгортає їхній тиждень. */
export function FinishedCourses({ plans, procedures, vetName, openLatest, saving, onMark, planUrl, focus }: Props) {
  const rows = plans
    .filter((plan) => plan.status === 'COMPLETED' && isCourse(plan))
    .map((plan) => {
      const doses = procedures
        .filter((dose) => dose.plan_id === plan.id)
        .sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
      return { plan, doses, ...span(plan, doses) }
    })
    .sort((a, b) => b.end.localeCompare(a.end) || b.plan.id - a.plan.id)
  const focused = rows.some((row) => row.plan.id === focus) ? focus! : null
  const [open, setOpen] = useState<number | null>(focused ?? (openLatest ? (rows[0]?.plan.id ?? null) : null))

  return (
    <section className="finished-courses">
      <h2 className="block-title">Завершені курси</h2>
      {rows.length === 0 && <p className="muted">Ще немає.</p>}
      <ul>
        {rows.map(({ plan, doses, start, end }) => {
          // достроково завершений: скасовані процедури теж у плані, тож «виконано 3 з 6»
          const counted = plan.close_reason ? doses : doses.filter((dose) => dose.status !== 'CANCELLED')
          const done = counted.filter((dose) => dose.status === 'DONE').length
          const expanded = open === plan.id
          return (
            <li key={plan.id}>
              <button aria-expanded={expanded} aria-controls={`course-${plan.id}`} onClick={() => setOpen(expanded ? null : plan.id)}>
                <span className="small">
                  <strong>{plan.title}</strong>
                  <span className="muted">
                    {vetName(plan.vet_id)} · {start === end ? longDate(fromKey(start)) : `${longDate(fromKey(start))} — ${longDate(fromKey(end))}`} · виконано {done} з {counted.length}
                  </span>
                  {plan.close_reason && <span className="muted">Завершено достроково: {plan.close_reason}</span>}
                  {stayLine(plan.hospital_stay) && <span className="muted">{stayLine(plan.hospital_stay)}</span>}
                </span>
                <img src={rowChevron} alt="" />
              </button>
              {expanded && (
                <div id={`course-${plan.id}`} className="course">
                  {planUrl && <Link className="inline-link small" to={planUrl(plan)}>Відкрити план</Link>}
                  <CourseWeek doses={doses} focus={end} saving={saving} onMark={onMark} changeOnly legend />
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
