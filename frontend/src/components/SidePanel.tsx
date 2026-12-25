import { useEffect, useRef, useState, type ReactNode } from 'react'

/** Відступ зверху й знизу, коли панель прилипла (той самий, що `top` у `.side-panel.sticky`) */
const GAP = 24

/**
 * Бокова панель за висотою вмісту. Від 1024px лишається на виду під час прокрутки (стилі `.side-panel`);
 * якщо не вміщується в екран, прокручується разом зі сторінкою, щоб низ не обрізався.
 */
export function SidePanel({ className = '', children }: { className?: string; children: ReactNode }) {
  const panel = useRef<HTMLElement>(null)
  const [fits, setFits] = useState(false)

  useEffect(() => {
    const element = panel.current
    if (!element) return
    const measure = () => setFits(element.offsetHeight + GAP * 2 <= window.innerHeight)
    measure()
    // висота змінюється разом із вмістом: результат тесту, інший прийом, форма скасування
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    window.addEventListener('resize', measure)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [])

  return <aside ref={panel} className={`side-panel ${fits ? 'sticky' : ''} ${className}`}>{children}</aside>
}
