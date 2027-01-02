import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { acknowledgeCancelled } from '../api/clinic'
import bell from '../assets/tab-bell.svg?raw'
import { dayKey, shortDate, timeLabel } from '../pages/owner/schedule'
import { notifyAttentionChanged, useAttention, useAttentionItems } from './useAttention'
import { stayMoment } from './hospital'
import { NoPlanButton } from './vet/NoPlanButton'
import { Icon } from './Icon'

/**
 * Дзвіночок лікаря: рахує незакриті прийоми, пацієнтів без плану, пропущені процедури, стаціонари з минулою випискою
 * й прийоми, скасовані через деактивацію акаунта;
 * по кліку відкриває список цих справ, кожна справа веде туди, де її можна зробити.
 */
export function AttentionBell() {
  const attention = useAttention(true)
  const items = useAttentionItems(true)
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => !box.current?.contains(event.target as Node) && setOpen(false)
    const escape = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  const label = attention.total ? `Потребують дій: ${attention.total}` : 'Усе закрито'
  const close = () => setOpen(false)
  const empty = !items.unclosed.length && !items.need_plan.length && !items.missed.length && !items.cancelled.length && !items.overdue_stays.length

  return (
    <div className="bell-box" ref={box}>
      <button className="icon-button" aria-label={label} aria-expanded={open} aria-haspopup="true" title={label} onClick={() => setOpen(!open)}>
        <Icon svg={bell} />
        {attention.total > 0 && <span className="bell-badge">{attention.total > 99 ? '99+' : attention.total}</span>}
      </button>
      {open && (
        <div className="bell-popup" role="region" aria-label="Потребують дій">
          {empty && <p className="small muted">Усе закрито: незакритих прийомів, пацієнтів без плану й пропущених процедур немає.</p>}
          {items.cancelled.length > 0 && (
            <section>
              <h3 className="small">Скасовано: власник деактивував акаунт</h3>
              <ul>
                {items.cancelled.map((item) => {
                  const at = new Date(item.starts_at)
                  return (
                    <li key={item.appointment_id} className="bell-notice">
                      <span>
                        <strong>{item.pet_name}</strong>
                        <span className="small muted">{shortDate(at)} {timeLabel(at)}{item.service ? ` · ${item.service}` : ''}</span>
                      </span>
                      <button
                        className="text-button small"
                        aria-label={`Зрозуміло: ${item.pet_name}, ${shortDate(at)} ${timeLabel(at)}`}
                        onClick={() => acknowledgeCancelled(item.appointment_id).then(notifyAttentionChanged).catch(() => undefined)}
                      >
                        Зрозуміло
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {items.unclosed.length > 0 && (
            <section>
              <h3 className="small">Незакриті прийоми</h3>
              <ul>
                {items.unclosed.map((item) => {
                  const at = new Date(item.starts_at)
                  return (
                    <li key={item.appointment_id}>
                      <Link to={`/vet?day=${dayKey(at)}&appointment=${item.appointment_id}`} onClick={close}>
                        <strong>{item.pet_name}</strong>
                        <span className="small muted">{shortDate(at)} {timeLabel(at)}{item.service ? ` · ${item.service}` : ''}</span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {items.overdue_stays.length > 0 && (
            <section>
              <h3 className="small">Час виписки минув</h3>
              <ul>
                {items.overdue_stays.map((stay) => (
                  <li key={stay.id}>
                    <Link to={`/vet/plans/${stay.plan_id}`} onClick={close}>
                      <strong>{stay.pet_name}</strong>
                      <span className="small muted">Орієнтовна виписка — {stayMoment(stay.planned_discharge_at)} · Виписати</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {items.need_plan.length > 0 && (
            <section>
              <h3 className="small">Потрібен план лікування</h3>
              <ul>
                {items.need_plan.map((item) => (
                  <li key={item.pet_id} className="bell-plan">
                    <Link to={`/vet/plans/new?record=${item.record_id}`} onClick={close}>
                      <strong>{item.pet_name}</strong>
                      <span className="small muted">Призначити лікування</span>
                    </Link>
                    <NoPlanButton recordId={item.record_id} petName={item.pet_name} />
                  </li>
                ))}
              </ul>
            </section>
          )}
          {items.missed.length > 0 && (
            <section>
              <h3 className="small">Пропущені й не відмічені процедури</h3>
              <ul>
                {items.missed.map((item) => (
                  <li key={item.plan_id}>
                    <Link to={`/vet/plans/${item.plan_id}`} onClick={close}>
                      <strong>{item.pet_name}</strong>
                      <span className="small muted">{[item.plan_title, item.unmarked > 0 && `не відмічено: ${item.unmarked}`, item.count > item.unmarked && `пропущено: ${item.count - item.unmarked}`].filter(Boolean).join(' · ')}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </div>
  )
}
