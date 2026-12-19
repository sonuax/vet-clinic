import { request } from './client'

export interface Page<T> {
  items: T[]
  total: number
}

export interface Pet {
  id: number
  name: string
  species: string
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

const list = <T>(path: string) => request<Page<T>>(path).then((page) => page.items)

export const fetchPets = () => list<Pet>('/pets?limit=100')
export const fetchServices = () => list<Named>('/services?limit=100')
export const fetchVets = () => list<Vet>('/users/vets?limit=100')
export const fetchActivePlans = () => list<TreatmentPlan>('/treatment-plans?status=ACTIVE&limit=100')
export const fetchUpcomingAppointments = (from: Date) =>
  list<Appointment>(`/appointments?status=SCHEDULED&limit=100&date_from=${encodeURIComponent(from.toISOString())}`)
