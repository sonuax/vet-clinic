import { request } from './client'

export interface Page<T> {
  items: T[]
  total: number
}

export interface Pet {
  id: number
  name: string
  species: string
  photo_url: string | null
}

export interface Appointment {
  id: number
  pet_id: number
  vet_id: number
  service_id: number | null
  starts_at: string
  reason: string | null
}

export interface Named {
  id: number
  name: string
}

export interface Vet {
  id: number
  full_name: string
}

export interface Prescription {
  id: number
  kind: 'MEDICATION' | 'PROCEDURE' | 'VACCINATION'
  name: string
  dosage: string | null
  interval_hours: number | null
  duration_days: number | null
  first_dose_at: string
}

export interface TreatmentPlan {
  id: number
  pet_id: number
  end_date: string | null
  prescriptions: Prescription[]
}

export interface Procedure {
  id: number
  pet_id: number
  name: string
  dosage: string | null
  dose_formula: string | null
  scheduled_at: string
  status: 'PLANNED' | 'DONE' | 'SKIPPED'
  rescheduled: boolean
}

const list = <T>(path: string) => request<Page<T>>(path).then((page) => page.items)

export const fetchPets = () => list<Pet>('/pets?limit=100')
export const fetchServices = () => list<Named>('/services?limit=100')
export const fetchVets = () => list<Vet>('/users/vets?limit=100')
export const fetchActivePlans = () => list<TreatmentPlan>('/treatment-plans?status=ACTIVE&limit=100')
export const fetchUpcomingAppointments = (from: Date) =>
  list<Appointment>(`/appointments?status=SCHEDULED&limit=100&date_from=${encodeURIComponent(from.toISOString())}`)
// date — доба за часом клініки, YYYY-MM-DD
export const fetchProcedures = (date: string) =>
  list<Procedure>(`/treatment-procedures?plan_status=ACTIVE&limit=100&date=${date}`)
export const markDone = (id: number) =>
  request<Procedure>(`/treatment-procedures/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status: 'DONE' }),
  })
