const PATHS = {
  done: 'm3.5 8.5 3 3 6-7',
  skip: 'm4 4 8 8m0-8-8 8',
  undo: 'M5.5 3 3 5.5 5.5 8M3 5.5h6.5a3.5 3.5 0 0 1 0 7H6',
}

interface Props {
  kind: keyof typeof PATHS
  /** підказка й текст для екранних читачів */
  label: string
  disabled?: boolean
  onClick: () => void
}

/** Кругла кнопка-іконка для вузьких карток тижня. */
export function MarkIcon({ kind, label, disabled, onClick }: Props) {
  return (
    <button type="button" className={`mark-icon-button ${kind}`} title={label} disabled={disabled} onClick={onClick}>
      <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d={PATHS[kind]} />
      </svg>
      <span className="sr-only">{label}</span>
    </button>
  )
}
