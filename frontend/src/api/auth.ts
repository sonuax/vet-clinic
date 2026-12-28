import { request, requestVoid } from './client'

export type Role = 'ADMIN' | 'VET' | 'OWNER'

export interface User {
  id: number
  email: string
  full_name: string
  phone: string | null
  role: Role
  is_active: boolean
  /** акаунт закрив сам власник; дані стерто; є відкритий запит на видалення даних */
  deactivated_at: string | null
  anonymized_at: string | null
  deletion_requested_at: string | null
  notify_email: boolean
  notify_telegram: boolean
  telegram_connected: boolean
  telegram_username: string | null
  /** лише для лікарів */
  specialization: string | null
  vet_species: string[]
  service_ids: number[]
}

export const login = (email: string, password: string) =>
  request<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ username: email, password }),
  })

export const fetchMe = () => request<User>('/auth/me')

export const register = (data: { full_name: string; email: string; password: string }) =>
  request<User>('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })

const patch = (body: unknown) => ({
  method: 'PATCH',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

/** Власник вибирає, куди надсилати нагадування (на сайті — завжди). */
export const updateNotifications = (data: { notify_email?: boolean; notify_telegram?: boolean }) =>
  request<User>('/auth/me', patch(data))

/** Посилання t.me/<бот>?start=<одноразовий код> */
export const telegramLink = () =>
  request<{ url: string; expires_at: string }>('/auth/me/telegram/link', { method: 'POST' })

export const telegramDisconnect = () => request<User>('/auth/me/telegram', { method: 'DELETE' })

const post = (body: unknown) => ({ ...patch(body), method: 'POST' })

/** Лист із посиланням для нового пароля; відповідь однакова, є такий акаунт чи ні */
export const requestPasswordReset = (email: string) =>
  request<{ detail: string }>('/auth/password-reset/request', post({ email }))
export const confirmPasswordReset = (token: string, new_password: string) =>
  requestVoid('/auth/password-reset/confirm', post({ token, new_password }))

/** Зміна пароля (усі ролі); повертає новий токен: старі (й інші пристрої) після зміни недійсні */
export const changePassword = (current_password: string, new_password: string) =>
  request<{ access_token: string }>('/auth/me/password', post({ current_password, new_password }))

/** Закриває акаунт власника; усі токени стають недійсними */
export const deactivate = (password: string) => requestVoid('/auth/me/deactivate', post({ password }))
export const requestDeletion = (password: string) => request<User>('/auth/me/deletion-request', post({ password }))
export const withdrawDeletion = () => request<User>('/auth/me/deletion-request', { method: 'DELETE' })
