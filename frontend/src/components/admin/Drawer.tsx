import { useEffect, useRef, type ReactNode } from 'react'
import '../../styles/pages.css'

/** Бічна панель на рідному <dialog>: Esc і ✕ закривають, фокус тримається всередині. */
export function Drawer({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode | ((close: () => void) => ReactNode) }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  const close = () => dialog.current?.close()
  return (
    <dialog className="drawer" ref={dialog} onClose={onClose}>
      <div className="pet-form">
        <div className="drawer-head">
          <h2>{title}</h2>
          <button type="button" className="drawer-close" aria-label="Закрити" onClick={close}>✕</button>
        </div>
        {typeof children === 'function' ? children(close) : children}
      </div>
    </dialog>
  )
}
