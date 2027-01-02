import { useState } from 'react'
import { ownerMarks, placeLabel, type Procedure } from '../../api/clinic'
import doseAlert from '../../assets/dose-alert.svg'
import doseCheck from '../../assets/dose-check.svg'
import doseNext from '../../assets/dose-next.svg'
import legendNext from '../../assets/legend-next.svg'
import { addDays, dayKey, dayLabel, fromKey, longDate, markedBy, monday, number, timeLabel, weekdayLabel } from '../../pages/owner/schedule'
import { MarkChange } from '../owner/MarkChange'
import { MarkIcon } from '../owner/MarkIcon'

type Mark = 'DONE' | 'SKIPPED' | 'PLANNED'

interface Props {
  doses: Procedure[]
  /** день, тиждень якого показати першим і до якого прокрутити смугу на телефоні */
  focus: string
  /** «наступна» процедура (акцентна картка) */
  next?: Procedure
  saving?: number[]
  /** без нього календар лише для читання */
  onMark?: (id: number, status: Mark) => void
  /** лише «Змінити» відмітку в межах правила, без «✓ / ✕» для невідмічених */
  changeOnly?: boolean
  legend?: boolean
}

/** Тиждень курсу лікування: сім днів із картками процедур, ‹ › гортають тижні. */
export function CourseWeek({ doses, focus, next, saving = [], onMark, changeOnly, legend }: Props) {
  const today = dayKey(new Date())
  const [start, setStart] = useState(monday(focus))
  const days = Array.from({ length: 7 }, (_, index) => addDays(start, index))
  // на вузькому екрані тиждень прокручується: одразу показуємо потрібний день
  const scrollTo = (column: HTMLDivElement | null) => {
    const box = column?.parentElement?.parentElement
    if (column && box) box.scrollLeft += column.getBoundingClientRect().left - box.getBoundingClientRect().left
  }

  return (
    <>
      <div className="block-head">
        <span className="small muted">
          {longDate(fromKey(days[0]))} — {longDate(fromKey(days[6]))}
        </span>
        <button className="round" aria-label="Попередній тиждень" onClick={() => setStart(addDays(start, -7))}>‹</button>
        <button className="round" aria-label="Наступний тиждень" onClick={() => setStart(addDays(start, 7))}>›</button>
      </div>
      {/* на телефоні смуга прокручується: фокус дає гортати її клавіатурою, навіть коли кнопок у ній немає */}
      <div className="week-scroll" tabIndex={0} role="region" aria-label={`Процедури ${longDate(fromKey(days[0]))} — ${longDate(fromKey(days[6]))}`}>
        <div className="week">
          {days.map((day) => (
            <div key={day} ref={day === focus ? scrollTo : undefined} className={day === today ? 'week-column today' : 'week-column'}>
              <div className="week-head">
                <span className="small">{day === today ? 'сьогодні' : weekdayLabel(fromKey(day))}</span>
                <b>{dayLabel(fromKey(day))}</b>
              </div>
              {doses
                .filter((dose) => dayKey(new Date(dose.scheduled_at)) === day)
                .map((dose) => {
                  const icon = dose.status === 'DONE' ? doseCheck : dose.status === 'SKIPPED' ? doseAlert : dose === next ? doseNext : null
                  const busy = saving.includes(dose.id)
                  return (
                    <div key={dose.id} className={`cell ${dose === next ? 'next' : ''} ${dose.status === 'SKIPPED' ? 'skipped' : ''}`}>
                      <div>
                        <strong>{timeLabel(new Date(dose.scheduled_at))}</strong>
                        {icon && <img src={icon} alt={dose.status === 'DONE' ? 'виконано' : dose.status === 'SKIPPED' ? 'пропущено' : 'наступна'} />}
                      </div>
                      <span className="cell-name" title={dose.name}>{dose.name}</span>
                      {dose.dose_mg && <span>{number(dose.dose_mg)} мг</span>}
                      {dose.replaces_id && <span className="small muted">замість пропущеної</span>}
                      {dose.status === 'CANCELLED' && <span className="small muted">скасовано</span>}
                      {markedBy(dose) && <span className="small muted">{markedBy(dose)}</span>}
                      {dose.status === 'PLANNED' && !ownerMarks(dose) && <span className="small muted cell-place">{placeLabel(dose)}</span>}
                      {/* наперед не відмічаємо, щоб не сплутати день; у стаціонарі відмічає лише лікар */}
                      {onMark && !changeOnly && dose.status === 'PLANNED' && ownerMarks(dose) && day <= today && (
                        <span className="mark-icons">
                          <MarkIcon kind="done" label="Виконано" disabled={busy} onClick={() => onMark(dose.id, 'DONE')} />
                          <MarkIcon kind="skip" label="Пропущено" disabled={busy} onClick={() => onMark(dose.id, 'SKIPPED')} />
                        </span>
                      )}
                      {onMark && <MarkChange compact dose={dose} saving={busy} onDone={onMark} />}
                    </div>
                  )
                })}
            </div>
          ))}
        </div>
      </div>
      {legend && <CourseLegend next={false} />}
    </>
  )
}

/** Легенда іконок; у завершеного курсу «наступної» немає. */
export function CourseLegend({ next = true }: { next?: boolean }) {
  return (
    <p className="legend small muted">
      <span><img src={doseCheck} alt="" /> виконано</span>
      <span><img src={doseAlert} alt="" /> пропущено</span>
      {next && <span><img src={legendNext} alt="" /> наступна</span>}
    </p>
  )
}
