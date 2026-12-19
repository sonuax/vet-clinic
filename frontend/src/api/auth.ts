import { request } from './client'

export type Role = 'ADMIN' | 'VET' | 'OWNER'

export interface User {
  id: number
  email: string
  full_name: string
  phone: string | null
  role: Role
  is_active: boolean
}

export const login = (email: string, password: string) =>
  request<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ username: email, password }),
  })

export const fetchMe = () => request<User>('/auth/me')
