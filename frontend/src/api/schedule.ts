import { request, requestVoid } from './client'
import { json, list, type Appointment } from './clinic'

export interface Closure {
  id: number
  date: string
  reason: string
}

export interface VetName {
  id: number
  full_name: string
  specialization: string | null
}

export interface Absence {
  id: number
  vet_id: number
  vet: VetName
  date_from: string
  date_to: string
  reason: string
}

/** Запланований прийом на закриту дату, під час відсутності лікаря або до заблокованого лікаря */
export interface Affected {
  id: number
  starts_at: string
  ends_at: string
  pet_id: number
  pet_name: string
  pet_species: string
  owner_name: string
  owner_phone: string | null
  vet_id: number
  vet_name: string
  service_name: string | null
  cause: 'CLOSURE' | 'ABSENCE' | 'BLOCKED'
  cause_reason: string
  /** лікарі, які надають послугу, приймають вид і вільні в цей час */
  candidates: VetName[]
}

export const fetchClosures = () => list<Closure>('/clinic/closures')
export const createClosure = (data: { date: string; reason: string }) => request<Closure>('/clinic/closures', json('POST', data))
export const deleteClosure = (id: number) => requestVoid(`/clinic/closures/${id}`, { method: 'DELETE' })

export const fetchAbsences = () => list<Absence>('/clinic/absences')
/** Лікар створює лише для себе, vet_id вказує адміністратор */
export const createAbsence = (data: { vet_id?: number; date_from: string; date_to: string; reason: string }) =>
  request<Absence>('/clinic/absences', json('POST', data))
export const deleteAbsence = (id: number) => requestVoid(`/clinic/absences/${id}`, { method: 'DELETE' })

export const fetchAffected = (vetId?: number) => list<Affected>(`/clinic/affected${vetId ? `?vet_id=${vetId}` : ''}`)
export const fetchAffectedCount = () => request<{ total: number }>('/clinic/affected?limit=1').then((page) => page.total)

/** Час той самий, власник одразу отримує повідомлення */
export const transferAppointment = (id: number, vetId: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { vet_id: vetId }))
export const cancelByClinic = (id: number, reason: string) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'CANCELLED_BY_CLINIC', cancel_reason: reason }))
