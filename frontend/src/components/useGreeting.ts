import { useEffect, useState } from 'react'

/** Імена, у яких бібліотека дає інший з допустимих варіантів, ніж очікує клініка. */
const OVERRIDES: Record<string, string> = { Олег: 'Олеже' }

/**
 * Привітання з іменем у кличному відмінку (бібліотека shevchenko, підвантажується окремо).
 * Поки відмінок обчислюється, повертає null; якщо не вдалося — «Вітаємо, Ім'я!».
 */
export function useGreeting(fullName: string | undefined) {
  const givenName = fullName?.trim().split(/\s+/)[0] ?? ''
  const [result, setResult] = useState<{ name: string; text: string } | null>(null)

  useEffect(() => {
    if (!givenName) return
    let cancelled = false
    const done = (text: string) => !cancelled && setResult({ name: givenName, text })
    const override = OVERRIDES[givenName]
    if (override) {
      done(`Привіт, ${override}!`)
      return
    }
    import('shevchenko')
      .then(async ({ detectGender, inVocative }) => {
        const gender = await detectGender({ givenName })
        if (!gender) throw new Error('gender')
        const declined = await inVocative({ givenName, gender })
        done(`Привіт, ${declined.givenName}!`)
      })
      .catch(() => done(`Вітаємо, ${givenName}!`))
    return () => {
      cancelled = true
    }
  }, [givenName])

  if (!givenName) return 'Привіт!'
  return result?.name === givenName ? result.text : null
}
