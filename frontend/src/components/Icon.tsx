/**
 * SVG-іконка прямо в розмітці (файл імпортується з `?raw`). Лінії мають stroke="currentColor",
 * тож іконка бере колір тексту батька — у <img> колір не успадковується.
 */
export function Icon({ svg, className }: { svg: string; className?: string }) {
  return <span className={className ? `icon ${className}` : 'icon'} aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />
}
