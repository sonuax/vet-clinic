/** Ті самі правила, що й у бекенді (`schemas/user.Password`): щонайменше 8 символів, не довше за 72 байти (bcrypt). */
export const MIN_PASSWORD = 8
export const MAX_PASSWORD_BYTES = 72

/** Помилка нового пароля або null */
export function newPasswordError(value: string): string | null {
  if (!value) return 'Вкажіть новий пароль'
  if (value.length < MIN_PASSWORD) return `Пароль має містити щонайменше ${MIN_PASSWORD} символів`
  if (new TextEncoder().encode(value).length > MAX_PASSWORD_BYTES) return 'Пароль задовгий: щонайбільше 72 латинські літери або 36 кириличних'
  return null
}

export interface PasswordFields {
  current: string
  next: string
  repeat: string
}

export type PasswordErrors = Partial<Record<keyof PasswordFields | 'form', string>>

/** Перевірка форми зміни пароля до запиту */
export function checkPasswordChange({ current, next, repeat }: PasswordFields): PasswordErrors {
  const errors: PasswordErrors = {}
  if (!current) errors.current = 'Вкажіть поточний пароль'
  const nextError = newPasswordError(next)
  if (nextError) errors.next = nextError
  else if (next === current) errors.next = 'Новий пароль має відрізнятися від поточного'
  if (!repeat) errors.repeat = 'Повторіть новий пароль'
  else if (!nextError && repeat !== next) errors.repeat = 'Паролі не збігаються'
  return errors
}

/** Відповідь сервера (422) — до відповідного поля */
export function serverPasswordError(message: string): PasswordErrors {
  if (message === 'Неправильний пароль') return { current: 'Неправильний поточний пароль' }
  if (message.startsWith('Новий пароль')) return { next: message }
  return { form: message }
}

/** Токен з посилання в листі (`/reset-password#token=…`): у фрагменті він не йде на сервер і в Referer */
export function tokenFromHash(hash: string): string {
  return new URLSearchParams(hash.replace(/^#/, '')).get('token')?.trim() ?? ''
}
