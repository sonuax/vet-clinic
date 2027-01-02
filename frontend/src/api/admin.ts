import type { Role, User } from './auth'
import { download, request } from './client'
import { json, list, type Drug, type DrugInput, type PlanTemplate, type RecordTemplate, type Page, type RecordType, type Service } from './clinic'

export type Status = 'SCHEDULED' | 'COMPLETED' | 'CANCELLED' | 'NO_SHOW' | 'CANCELLED_BY_CLINIC'
export type Period = 'week' | 'month' | 'year'

export interface Totals {
  appointments: number
  scheduled: number
  completed: number
  no_show: number
  cancelled: number
  revenue: string
  /** дохід стаціонару (виписані за датою виписки); уже входить у revenue */
  hospital_revenue: string
  no_show_rate: number | null
}

export interface VetRow {
  vet_id: number
  full_name: string
  appointments: number
  completed: number
  no_show: number
  revenue: string
  no_show_rate: number | null
}

export interface ServiceRow {
  service_id: number | null
  name: string
  appointments: number
  revenue: string
  share: number
  /** рядок «Стаціонар (доба)»: кількість діб; у звичайних послуг — немає */
  days?: number | null
}

export interface Summary {
  date_from: string
  date_to: string
  totals: Totals
  vets: VetRow[]
  services: ServiceRow[]
}

export interface AdminAppointment {
  id: number
  starts_at: string
  ends_at: string
  status: Status
  reason: string | null
  pet_id: number
  pet_name: string
  owner_name: string
  vet_id: number
  vet_name: string
  service_id: number | null
  service_name: string | null
}

export interface Dashboard {
  period: Period
  date_from: string
  date_to: string
  today_appointments: number
  totals: Totals
  appointments_change: number | null
  revenue_change: number | null
  new_patients: number
  reminders_sent: number
  reminders_failed: number
  reminders_change: number | null
  granularity: 'day' | 'month'
  series: { date: string; appointments: number }[]
  services: ServiceRow[]
  vets: VetRow[]
  recent: AdminAppointment[]
  /** тварин зараз у стаціонарі */
  hospital_now: number
}

export interface AppointmentFilters {
  date_from: string
  date_to: string
  vet_id: string
  status: Status | ''
}

export type ServiceInput = { name: string; price: number; duration_minutes: number; requires_reason: boolean; record_type: RecordType }

const query = (params: Record<string, string | number>) =>
  new URLSearchParams(
    Object.entries(params)
      .filter(([, value]) => value !== '')
      .map(([key, value]) => [key, String(value)]),
  ).toString()

export const fetchDashboard = (period: Period) => request<Dashboard>(`/reports/dashboard?period=${period}`)
export const fetchSummary = (from: string, to: string) =>
  request<Summary>(`/reports/summary?${query({ date_from: from, date_to: to })}`)
export const downloadSummary = (from: string, to: string) =>
  download(`/reports/summary.csv?${query({ date_from: from, date_to: to })}`, `report-${from}-${to}.csv`)
export type AppointmentSort = 'date' | 'pet' | 'owner' | 'vet' | 'service' | 'status'
export type UserSort = 'name' | 'phone' | 'role' | 'access'
/** `sort` і `order` — з `sortQuery`; порожні — порядок за замовчуванням */
type SortParams = { sort: string; order: string }

export const fetchAppointments = (filters: AppointmentFilters, limit: number, offset: number, sort: SortParams = { sort: '', order: '' }) =>
  request<Page<AdminAppointment>>(`/reports/appointments?${query({ ...filters, ...sort, limit, offset })}`)

export const fetchUsers = (params: { search: string; role: Role | ''; limit: number; offset: number } & Partial<SortParams>) =>
  request<Page<User>>(`/users?${query(params)}`)
/** Спеціалізація лікаря: послуги, які він надає, і види тварин (порожньо — усі види) */
export type VetProfile = { specialization: string | null; service_ids: number[]; vet_species: string[] }
export const createVet = (data: { full_name: string; email: string; phone?: string; password: string } & VetProfile) =>
  request<User>('/users', json('POST', { ...data, role: 'VET' }))
export const updateVet = (id: number, data: VetProfile & { full_name: string; phone?: string }) =>
  request<User>(`/users/${id}`, json('PATCH', data))
export const setUserActive = (id: number, isActive: boolean) =>
  request<User>(`/users/${id}`, json('PATCH', { is_active: isActive }))

export type AdminService = Service & { is_active: boolean }
export const fetchAllServices = () => list<AdminService>('/services')
export const createService = (data: ServiceInput) => request<AdminService>('/services', json('POST', data))
export const updateService = (id: number, data: Partial<ServiceInput> & { is_active?: boolean }) =>
  request<AdminService>(`/services/${id}`, json('PATCH', data))

/** Запит власника на видалення даних, який ще не виконано */
export interface DeletionRequest {
  id: number
  created_at: string
  user: User
  future_visits: number
}
export const fetchDeletionRequests = () => list<DeletionRequest>('/deletion-requests')
/** Незворотно; email власника — друге підтвердження */
export const anonymize = (id: number, email: string) => request<User>(`/deletion-requests/${id}/anonymize`, json('POST', { email }))

/** Довідник препаратів повністю, з деактивованими */
export const fetchAllDrugs = () => request<Drug[]>('/drugs?include_inactive=true')
export const createDrug = (data: DrugInput) => request<Drug>('/drugs', json('POST', data))
export const updateDrug = (id: number, data: Partial<DrugInput> & { is_active?: boolean; verified?: boolean }) =>
  request<Drug>(`/drugs/${id}`, json('PATCH', data))

/** Усі шаблони, з деактивованими (лише адміністратор) */
export const fetchAllRecordTemplates = () => request<RecordTemplate[]>('/record-templates?include_inactive=true')
export const fetchAllPlanTemplates = () => request<PlanTemplate[]>('/plan-templates?include_inactive=true')
export const updateRecordTemplate = (id: number, data: { name?: string; is_active?: boolean }) =>
  request<RecordTemplate>(`/record-templates/${id}`, json('PATCH', data))
export const updatePlanTemplate = (id: number, data: { name?: string; title?: string; is_active?: boolean }) =>
  request<PlanTemplate>(`/plan-templates/${id}`, json('PATCH', data))
