export const TITLE_LIMIT = 80

/** Перше речення тексту (до «.», «!», «?» або «…» перед пробілом); крапку в кінці прибираємо. */
export function firstSentence(text: string): string {
  const clean = text.trim().replace(/\s+/g, ' ')
  const match = clean.match(/^.*?[.!?…](?=\s|$)/)
  return (match ? match[0] : clean).replace(/\.$/, '')
}

export function clip(text: string, limit = TITLE_LIMIT): string {
  return text.length <= limit ? text : `${text.slice(0, limit - 1).trimEnd()}…`
}

/**
 * Заголовок запису в історії звернень: «{послуга}: {перше речення висновку}», не довший за 80 символів.
 * `full` — увесь висновок, якщо в заголовок він не вмістився (інакше null).
 */
export function recordHeading(service: string, conclusion: string | null): { title: string; full: string | null } {
  const text = conclusion?.trim().replace(/\s+/g, ' ') ?? ''
  if (!text) return { title: service, full: null }
  const title = clip(`${service}: ${firstSentence(text)}`)
  const whole = title === `${service}: ${text.replace(/\.$/, '')}`
  return { title, full: whole ? null : text }
}
