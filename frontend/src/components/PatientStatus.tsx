import { PATIENT_STATUSES, type PatientStatus } from '../api/clinic'

/** Однакові іконки статусу: 20×20, лінія 2px, колір береться з `currentColor` (див. `.state-tag`). */
const ICONS: Record<PatientStatus, React.ReactNode> = {
  ATTENTION: (
    <>
      <path d="M10 3.2 18 17H2L10 3.2Z" />
      <path d="M10 8.5v4M10 14.8v.01" />
    </>
  ),
  AWAITING: (
    <>
      <circle cx="10" cy="10" r="7.5" />
      <path d="M10 5.5V10l3 2" />
    </>
  ),
  TREATMENT: (
    <>
      <path d="m8.4 14.6 6.2-6.2a3.3 3.3 0 0 0-4.7-4.7L3.7 9.9a3.3 3.3 0 0 0 4.7 4.7Z" />
      <path d="m7 7 6 6" />
    </>
  ),
  DONE: (
    <>
      <circle cx="10" cy="10" r="7.5" />
      <path d="m6.8 10.2 2.2 2.2 4.2-4.4" />
    </>
  ),
}

/** Статус пацієнта: іконка й текст по центру одного рядка. */
export function PatientStatusLabel({ status }: { status: PatientStatus }) {
  return (
    <span className={`state-tag small state-${status}`}>
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {ICONS[status]}
      </svg>
      <span>{PATIENT_STATUSES[status]}</span>
    </span>
  )
}
