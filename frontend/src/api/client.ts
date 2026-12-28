const TOKEN_KEY = 'vet_clinic_token'

export const tokenStorage = {
  get: () => sessionStorage.getItem(TOKEN_KEY) ?? localStorage.getItem(TOKEN_KEY),
  // без «Запам'ятати мене» токен живе лише до закриття вкладки
  set: (token: string, remember: boolean) => {
    tokenStorage.clear()
    ;(remember ? localStorage : sessionStorage).setItem(TOKEN_KEY, token)
  },
  /** новий токен (після зміни пароля) — у те саме сховище, де лежав старий */
  replace: (token: string) => tokenStorage.set(token, sessionStorage.getItem(TOKEN_KEY) === null && localStorage.getItem(TOKEN_KEY) !== null),
  clear: () => {
    sessionStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(TOKEN_KEY)
  },
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = tokenStorage.get()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`/api${path}`, { ...init, headers })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    let message = 'Сервер недоступний або повернув помилку'
    if (typeof body?.detail === 'string') message = body.detail
    else if (response.status === 422) message = 'Перевірте правильність введених даних'
    throw new ApiError(response.status, message)
  }
  return response
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await send(path, init)).json() as Promise<T>
}

/** Запит без тіла у відповіді (204) */
export async function requestVoid(path: string, init: RequestInit = {}): Promise<void> {
  await send(path, init)
}

/** Завантажує файл (потрібен токен, тому не просте посилання) і віддає браузеру як збереження */
export async function download(path: string, filename: string): Promise<void> {
  const blob = await (await send(path, {})).blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
